import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  findBrowser,
  sha256Tree,
  sha256File,
  check,
  summarizeRun,
  summarizeCase,
  timelineWindow,
  copyScreenshot,
  runWorkerTest,
  prepareUniAppCopy,
  buildUniApp,
  deepEqual
} from './lib/common.mjs';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const CLI = path.join(ROOT, 'node_modules', 'mp-headless-runtime', 'src', 'cli.mjs');
const RESULTS_DIR = path.join(ROOT, 'results');
const SCREENSHOT_DIR = path.join(RESULTS_DIR, 'screenshots');
const UNI_APP_DIR = path.join(ROOT, 'uni-app');
const SHARED_NODE_MODULES = path.join(UNI_APP_DIR, 'node_modules');
const BASE_OVERLAY = path.join(ROOT, 'overlays', 'base');
const BASE_SPECS = path.join(ROOT, 'specs');
const WORK_DIR = path.join(ROOT, 'workers', 'parallel-replay');

const DEV_WORKERS = [
  {
    key: 'listDev',
    id: 'list-dev',
    devOverlay: path.join(ROOT, 'overlays', 'list-dev'),
    specRel: 'specs/list-filter.spec.mjs',
    expectedSession: { nickname: '演示用户甲', role: 'list-worker' },
    expectedCaches: [
      { owner: 'list-worker', lastFilter: 'todo', savedCount: 0 },
      { owner: 'list-worker', lastFilter: 'all', savedCount: 0 }
    ],
    forbiddenTokens: ['演示用户乙', 'detail-worker', 'ITEM-101', '乙视角条目一零一'],
    minAssertions: [18, 20],
    minTotalAssertions: 38,
    expectedScreenshots: ['list-filtered', 'list-detail', 'list-count-todo', 'list-count-all'],
    forbiddenScreenshotTokens: ['detail-saved', 'note-count'],
    allowedUrlRegex: /^https:\/\/mock\.demo\.invalid\/api\/items(\?filter=(all|todo|done)|\/ITEM-001)$/,
    forbiddenUrlTokens: ['ITEM-101', '/save'],
    feature: {
      presentFile: 'pages/list/list.wxml',
      presentToken: 'result-count',
      absentFile: 'pages/detail/detail.wxml',
      absentToken: 'note-count'
    },
    outputForbiddenTokens: ['note-count', '字数：', 'detail-note-count'],
    timelineWorker: 'list-worker',
    timelineRequiredEvents: ['test-start', 'count-test-start', 'test-end', 'count-test-end']
  },
  {
    key: 'detailDev',
    id: 'detail-dev',
    devOverlay: path.join(ROOT, 'overlays', 'detail-dev'),
    specRel: 'specs/detail-save.spec.mjs',
    expectedSession: { nickname: '演示用户乙', role: 'detail-worker' },
    expectedCaches: [
      { owner: 'detail-worker', lastFilter: 'done', savedCount: 4, lastSavedId: 'ITEM-101' },
      { owner: 'detail-worker', lastFilter: 'done', savedCount: 4, lastSavedId: 'ITEM-101' }
    ],
    forbiddenTokens: ['演示用户甲', 'list-worker', 'ITEM-001', '甲视角条目一'],
    minAssertions: [17, 15],
    minTotalAssertions: 32,
    expectedScreenshots: ['detail-saved', 'list-after-back', 'detail-note-count-long', 'detail-note-count-saved'],
    forbiddenScreenshotTokens: ['list-filtered', 'list-detail', 'list-count', 'result-count'],
    allowedUrlRegex: /^https:\/\/mock\.demo\.invalid\/api\/items(\?filter=done|\/ITEM-101(\/save)?)$/,
    forbiddenUrlTokens: ['ITEM-001', 'ITEM-002', 'filter=all', 'filter=todo'],
    feature: {
      presentFile: 'pages/detail/detail.wxml',
      presentToken: 'note-count',
      absentFile: 'pages/list/list.wxml',
      absentToken: 'result-count'
    },
    outputForbiddenTokens: ['result-count', '筛选结果：', 'list-count'],
    timelineWorker: 'detail-worker',
    timelineRequiredEvents: ['test-start', 'note-count-test-start', 'test-end', 'note-count-test-end']
  }
];

async function scanDirForTokens(dir, tokens) {
  const hits = [];
  async function walk(cur) {
    const entries = await fsp.readdir(cur, { withFileTypes: true });
    for (const entry of entries) {
      const abs = path.join(cur, entry.name);
      if (entry.isDirectory()) await walk(abs);
      else if (entry.isFile() && !/\.(png|jpg|jpeg|webp|zip)$/i.test(entry.name)) {
        const text = await fsp.readFile(abs, 'utf8');
        for (const token of tokens) {
          if (text.includes(token)) hits.push({ file: path.relative(dir, abs), token });
        }
      }
    }
  }
  await walk(dir);
  return hits;
}

function readWxml(distDir, rel) {
  const file = path.join(distDir, rel);
  return fs.existsSync(file) ? fs.readFileSync(file, 'utf8') : '';
}

function workerChecks({ worker, run, checks }) {
  const prefix = worker.id;
  const cases = (run.results || []).map(summarizeCase);
  const totalAssertions = cases.reduce((sum, c) => sum + c.assertions, 0);

  check(checks, `${prefix}_case_count`, cases.length === 2, { caseIds: cases.map((c) => c.caseId), expected: 2 });
  check(checks, `${prefix}_no_skipped`, cases.length === 2 && cases.every((c) => !c.skipped && c.status !== 'SKIPPED'), {
    statuses: cases.map((c) => ({ caseId: c.caseId, status: c.status, skipped: c.skipped }))
  });
  check(checks, `${prefix}_all_cases_pass`, cases.length === 2 && cases.every((c) => c.status === 'PASS' && c.assertions > 0 && c.failedAssertions === 0 && c.passedAssertions === c.assertions), {
    cases: cases.map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions, passed: c.passedAssertions, failed: c.failedAssertions }))
  });
  check(checks, `${prefix}_assertion_thresholds`, cases.length === 2
    && cases[0].assertions >= worker.minAssertions[0]
    && cases[1].assertions >= worker.minAssertions[1]
    && totalAssertions >= worker.minTotalAssertions, {
    assertions: cases.map((c) => c.assertions),
    totalAssertions,
    minAssertions: worker.minAssertions,
    minTotalAssertions: worker.minTotalAssertions
  });
  check(checks, `${prefix}_case_ids_distinct`, cases.length === 2 && new Set(cases.map((c) => c.caseId)).size === 2, {
    caseIds: cases.map((c) => c.caseId)
  });

  const gate = run.gate || {};
  const gateSummary = gate.summary || {};
  check(checks, `${prefix}_gate_pass`, run.exitCode === 0 && gate.ok === true && run.gateRecheck.exitCode === 0
    && gateSummary.cases === 2 && gateSummary.passedCases === 2 && gateSummary.skippedCases === 0
    && gateSummary.assertions === totalAssertions && gateSummary.passedAssertions === totalAssertions, {
    exitCode: run.exitCode,
    gateOk: gate.ok,
    layerVerdict: gate.layerVerdict,
    recheckExitCode: run.gateRecheck.exitCode,
    gateSummary: {
      cases: gateSummary.cases,
      passedCases: gateSummary.passedCases,
      skippedCases: gateSummary.skippedCases,
      assertions: gateSummary.assertions,
      passedAssertions: gateSummary.passedAssertions
    }
  });

  const storageOk = cases.length === 2 && cases.every((c, i) => {
    const s = c.storageFinal || {};
    const str = JSON.stringify(s);
    return deepEqual(s.demo_session, worker.expectedSession)
      && deepEqual(s.demo_cache, worker.expectedCaches[i])
      && worker.forbiddenTokens.every((t) => !str.includes(t));
  });
  check(checks, `${prefix}_storage_isolated`, storageOk, {
    cases: cases.map((c, i) => ({
      caseId: c.caseId,
      storageFinal: c.storageFinal,
      expectedSession: worker.expectedSession,
      expectedCache: worker.expectedCaches[i]
    }))
  });

  const allLogs = cases.flatMap((c) => c.networkLogs);
  const rawLogsStr = JSON.stringify((run.results || []).map((c) => c.networkLogs || []));
  const logsOk = allLogs.length > 0 && allLogs.every((l) => l.matched === true && l.passthrough !== true
    && worker.allowedUrlRegex.test(l.url)
    && worker.forbiddenUrlTokens.every((t) => !l.url.includes(t)));
  const noRejects = cases.every((c) => c.mockMissRejections.length === 0 && c.unhandledRejections.length === 0);
  const noForbiddenResponse = worker.forbiddenTokens.every((t) => !rawLogsStr.includes(t));
  check(checks, `${prefix}_mock_isolated`, logsOk && noRejects && noForbiddenResponse, {
    logs: allLogs,
    mockMissRejections: cases.map((c) => c.mockMissRejections.length),
    unhandledRejections: cases.map((c) => c.unhandledRejections.length),
    forbiddenResponseTokensAbsent: noForbiddenResponse
  });

  check(checks, `${prefix}_artifact_readonly`, run.artifactBefore.sha256 === run.artifactAfter.sha256
    && run.manifest?.artifactBefore?.sha256 === run.manifest?.artifactAfter?.sha256
    && run.artifactBefore.files === 16, {
    before: run.artifactBefore,
    after: run.artifactAfter,
    manifestBefore: run.manifest?.artifactBefore,
    manifestAfter: run.manifest?.artifactAfter
  });

  const rawShots = (run.results || []).flatMap((c) => (c.screenshots || []).map((s) => String(s.path)));
  const rawShotsStr = rawShots.join('\n');
  const shotsForbiddenAbsent = worker.forbiddenScreenshotTokens.every((t) => !rawShotsStr.includes(t));
  check(checks, `${prefix}_screenshot_names_isolated`, shotsForbiddenAbsent
    && worker.expectedScreenshots.every((f) => rawShots.some((p) => p.includes(f))), {
    rawShots,
    expectedFragments: worker.expectedScreenshots,
    forbiddenFragments: worker.forbiddenScreenshotTokens
  });

  return { cases, totalAssertions };
}

async function main() {
  await fsp.mkdir(RESULTS_DIR, { recursive: true });
  if (!fs.existsSync(path.join(SHARED_NODE_MODULES, '@vue', 'cli-service'))) {
    console.error('uni-app/node_modules missing. Run: cd uni-app && npm ci --ignore-scripts --legacy-peer-deps --no-audit --no-fund');
    process.exitCode = 2;
    return;
  }
  if (!fs.existsSync(CLI)) {
    console.error('node_modules/mp-headless-runtime missing. Run: npm ci --ignore-scripts --no-audit --no-fund');
    process.exitCode = 2;
    return;
  }
  const browserPath = findBrowser();
  if (!browserPath) {
    console.error('No local Chrome/Edge executable found. Set PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH.');
    process.exitCode = 2;
    return;
  }

  await fsp.rm(WORK_DIR, { recursive: true, force: true });
  await fsp.mkdir(WORK_DIR, { recursive: true });
  const sharedCacheDir = path.join(SHARED_NODE_MODULES, '.cache');
  const sharedCacheBefore = await sha256Tree(sharedCacheDir);

  const prepared = [];
  for (const worker of DEV_WORKERS) {
    const workerRoot = path.join(WORK_DIR, worker.id);
    const appDir = path.join(workerRoot, 'uni-app');
    const prep = await prepareUniAppCopy({
      sourceDir: UNI_APP_DIR,
      destDir: appDir,
      sharedNodeModules: SHARED_NODE_MODULES,
      baseOverlayDir: BASE_OVERLAY,
      baseSpecsDir: BASE_SPECS,
      devOverlayDir: worker.devOverlay
    });
    const sourceHash = await sha256Tree(path.join(appDir, 'src'));
    const keyFileHashes = {
      listVue: sha256File(path.join(appDir, 'src', 'pages', 'list', 'list.vue')),
      detailVue: sha256File(path.join(appDir, 'src', 'pages', 'detail', 'detail.vue')),
      listSpec: sha256File(path.join(appDir, 'specs', 'list-filter.spec.mjs')),
      detailSpec: sha256File(path.join(appDir, 'specs', 'detail-save.spec.mjs'))
    };
    prepared.push({ worker, workerRoot, appDir, prep, sourceHash, keyFileHashes });
  }

  const builds = await Promise.all(prepared.map((p) => buildUniApp({
    appDir: p.appDir,
    logFile: path.join(p.workerRoot, 'build.log')
  })));
  const sharedCacheAfter = await sha256Tree(sharedCacheDir);

  const checks = [];
  const [buildA, buildB] = builds;
  const buildOverlapMs = Math.min(buildA.endedAt, buildB.endedAt) - Math.max(buildA.startedAt, buildB.startedAt);
  check(checks, 'build_pids_distinct', buildA.pid !== buildB.pid, { pidA: buildA.pid, pidB: buildB.pid });
  check(checks, 'build_windows_overlap', buildOverlapMs > 0, {
    buildOverlapMs,
    windowA: { start: buildA.startedAt, end: buildA.endedAt, durationMs: buildA.durationMs },
    windowB: { start: buildB.startedAt, end: buildB.endedAt, durationMs: buildB.durationMs }
  });
  check(checks, 'both_builds_exit_0', buildA.exitCode === 0 && buildB.exitCode === 0, {
    exitA: buildA.exitCode,
    exitB: buildB.exitCode
  });
  check(checks, 'dist_dirs_distinct', buildA.distDir !== buildB.distDir, { distA: buildA.distDir, distB: buildB.distDir });

  const buildDetails = [];
  for (let i = 0; i < prepared.length; i += 1) {
    const p = prepared[i];
    const build = builds[i];
    const distHash = await sha256Tree(build.distDir);
    const presentText = readWxml(build.distDir, p.worker.feature.presentFile);
    const absentText = readWxml(build.distDir, p.worker.feature.absentFile);
    const cacheDir = path.join(p.appDir, 'node_modules', '.cache');
    const cacheHash = await sha256Tree(cacheDir);
    const features = {
      presentFile: p.worker.feature.presentFile,
      presentToken: p.worker.feature.presentToken,
      presentFound: presentText.includes(p.worker.feature.presentToken),
      absentFile: p.worker.feature.absentFile,
      absentToken: p.worker.feature.absentToken,
      absentConfirmed: absentText.length > 0 && !absentText.includes(p.worker.feature.absentToken)
    };
    buildDetails.push({
      worker: p.worker,
      appDir: p.appDir,
      sourceHash: p.sourceHash,
      keyFileHashes: p.keyFileHashes,
      build: {
        pid: build.pid,
        startedAt: build.startedAt,
        endedAt: build.endedAt,
        durationMs: build.durationMs,
        exitCode: build.exitCode,
        distDir: build.distDir,
        distHash,
        features,
        cache: cacheHash,
        logFile: build.logFile
      }
    });
    check(checks, `${p.worker.id}_dist_16_files`, distHash.files === 16, { files: distHash.files, sha256: distHash.sha256 });
    check(checks, `${p.worker.id}_feature_present`, features.presentFound, features);
    check(checks, `${p.worker.id}_other_feature_absent`, features.absentConfirmed, features);
    check(checks, `${p.worker.id}_cache_populated`, cacheHash.files > 0, { files: cacheHash.files, sha256: cacheHash.sha256 });
  }
  check(checks, 'source_hashes_differ', buildDetails[0].sourceHash.sha256 !== buildDetails[1].sourceHash.sha256, {
    listDev: buildDetails[0].sourceHash,
    detailDev: buildDetails[1].sourceHash
  });
  check(checks, 'dist_hashes_differ', buildDetails[0].build.distHash.sha256 !== buildDetails[1].build.distHash.sha256, {
    listDev: buildDetails[0].build.distHash,
    detailDev: buildDetails[1].build.distHash
  });
  check(checks, 'worker_caches_distinct', buildDetails[0].build.cache.sha256 !== buildDetails[1].build.cache.sha256, {
    listDev: buildDetails[0].build.cache,
    detailDev: buildDetails[1].build.cache
  });
  const sharedCacheUntouched = sharedCacheBefore.sha256 === sharedCacheAfter.sha256 && sharedCacheBefore.files === sharedCacheAfter.files;
  check(checks, 'shared_node_modules_cache_untouched', sharedCacheUntouched, {
    before: sharedCacheBefore,
    after: sharedCacheAfter
  });

  const runs = await Promise.all(prepared.map((p, i) => runWorkerTest({
    cliPath: CLI,
    cwd: ROOT,
    artifactSource: builds[i].distDir,
    spec: path.join(p.appDir, p.worker.specRel),
    workerDir: path.join(p.workerRoot, 'test'),
    browserPath,
    workerId: p.worker.id
  })));

  const [runA, runB] = runs;
  const winA = timelineWindow(runA.timeline);
  const winB = timelineWindow(runB.timeline);
  const testOverlapMs = (winA.start && winA.end && winB.start && winB.end)
    ? Math.min(winA.end, winB.end) - Math.max(winA.start, winB.start)
    : -1;
  check(checks, 'test_pids_distinct', runA.pid !== runB.pid && winA.pid === runA.pid && winB.pid === runB.pid, {
    pidA: runA.pid,
    pidB: runB.pid
  });
  check(checks, 'test_windows_overlap', testOverlapMs > 0, { testOverlapMs, winA, winB });

  const workerResults = [];
  for (let i = 0; i < prepared.length; i += 1) {
    const p = prepared[i];
    const run = runs[i];
    const result = workerChecks({ worker: p.worker, run, checks });
    const timelineWorkers = [...new Set(run.timeline.map((e) => e.worker))];
    const timelineEvents = run.timeline.map((e) => e.event);
    check(checks, `${p.worker.id}_timeline_isolated`, timelineWorkers.length === 1
      && timelineWorkers[0] === p.worker.timelineWorker
      && run.timeline.every((e) => e.pid === run.pid)
      && p.worker.timelineRequiredEvents.every((ev) => timelineEvents.includes(ev)), {
      timelineWorkers,
      timelinePids: [...new Set(run.timeline.map((e) => e.pid))],
      events: timelineEvents
    });
    const outputHits = await scanDirForTokens(run.outDir, p.worker.outputForbiddenTokens);
    check(checks, `${p.worker.id}_output_isolated`, outputHits.length === 0, {
      forbiddenTokens: p.worker.outputForbiddenTokens,
      hits: outputHits
    });
    const shots = [];
    const runId = run.manifest?.runId || 'run';
    for (const fragment of p.worker.expectedScreenshots) {
      const name = `replay-${p.worker.id}-${runId}-${fragment}.png`;
      const copied = await copyScreenshot(run, fragment, SCREENSHOT_DIR, name);
      shots.push({ name, fragment, scenario: 'parallel-replay', workerId: p.worker.id, runId, ...copied });
    }
    check(checks, `${p.worker.id}_screenshots_valid_png`, shots.length === p.worker.expectedScreenshots.length
      && shots.every((s) => s.copied && s.isPng && s.bytes > 10000), { shots });
    workerResults.push({
      worker: p.worker,
      appDir: p.appDir,
      sourceHash: p.sourceHash,
      keyFileHashes: p.keyFileHashes,
      build: buildDetails[i].build,
      test: summarizeRun(run),
      cases: result.cases,
      totalAssertions: result.totalAssertions,
      screenshots: shots
    });
  }

  const summary = {
    scenario: 'parallel-replay',
    generatedAt: new Date().toISOString(),
    node: process.version,
    platform: process.platform + ' ' + process.arch,
    browserPath,
    note: 'Parallel replay of two real development results (list-dev and detail-dev) in isolated copies. Each worker builds and self-tests its own module concurrently. This proves different development versions can be built and tested in parallel without interference; it does not claim the two original agent sessions overlapped in wall-clock time.',
    ok: checks.every((c) => c.pass),
    overlap: { buildOverlapMs, testOverlapMs },
    sharedCache: { before: sharedCacheBefore, after: sharedCacheAfter, untouched: sharedCacheUntouched },
    checks,
    workers: {
      listDev: {
        id: workerResults[0].worker.id,
        appDir: workerResults[0].appDir,
        sourceHash: workerResults[0].sourceHash,
        keyFileHashes: workerResults[0].keyFileHashes,
        build: workerResults[0].build,
        test: workerResults[0].test,
        cases: workerResults[0].cases,
        totalAssertions: workerResults[0].totalAssertions,
        screenshots: workerResults[0].screenshots
      },
      detailDev: {
        id: workerResults[1].worker.id,
        appDir: workerResults[1].appDir,
        sourceHash: workerResults[1].sourceHash,
        keyFileHashes: workerResults[1].keyFileHashes,
        build: workerResults[1].build,
        test: workerResults[1].test,
        cases: workerResults[1].cases,
        totalAssertions: workerResults[1].totalAssertions,
        screenshots: workerResults[1].screenshots
      }
    }
  };
  const summaryPath = path.join(RESULTS_DIR, 'parallel-replay-summary.json');
  await fsp.writeFile(summaryPath, JSON.stringify(summary, null, 2), 'utf8');
  console.log(JSON.stringify({
    scenario: 'parallel-replay',
    ok: summary.ok,
    failedChecks: checks.filter((c) => !c.pass).map((c) => c.name),
    overlap: summary.overlap,
    builds: {
      listDev: { pid: buildA.pid, durationMs: buildA.durationMs, exitCode: buildA.exitCode, distHash: buildDetails[0].build.distHash.sha256 },
      detailDev: { pid: buildB.pid, durationMs: buildB.durationMs, exitCode: buildB.exitCode, distHash: buildDetails[1].build.distHash.sha256 }
    },
    tests: {
      listDev: { pid: runA.pid, durationMs: runA.durationMs, exitCode: runA.exitCode, cases: workerResults[0].cases.map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions })) },
      detailDev: { pid: runB.pid, durationMs: runB.durationMs, exitCode: runB.exitCode, cases: workerResults[1].cases.map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions })) }
    },
    summary: summaryPath
  }, null, 2));
  process.exitCode = summary.ok ? 0 : 1;
}

main().catch((err) => {
  console.error(err?.stack || String(err));
  process.exitCode = 2;
});
