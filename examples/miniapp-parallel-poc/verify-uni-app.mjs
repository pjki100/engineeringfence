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
const DEFAULT_ARTIFACT = path.join(UNI_APP_DIR, 'dist', 'build', 'mp-weixin');

const WORKERS = [
  {
    key: 'list',
    id: 'uni-list-worker',
    spec: path.join(ROOT, 'uni-app', 'specs', 'list-filter.spec.mjs'),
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
    forbiddenUrlTokens: ['ITEM-101', '/save']
  },
  {
    key: 'detail',
    id: 'uni-detail-worker',
    spec: path.join(ROOT, 'uni-app', 'specs', 'detail-save.spec.mjs'),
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
    forbiddenUrlTokens: ['ITEM-001', 'ITEM-002', 'filter=all', 'filter=todo']
  }
];

function parseArgs(argv) {
  const out = { negative: false, breakTarget: null, artifact: null, workersDir: null, summary: null };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--negative') out.negative = true;
    else if (a === '--break') out.breakTarget = argv[++i] || null;
    else if (a === '--artifact') out.artifact = argv[++i] || null;
    else if (a === '--workers-dir') out.workersDir = argv[++i] || null;
    else if (a === '--summary') out.summary = argv[++i] || null;
  }
  return out;
}

function workerChecks({ worker, run, checks, prefix }) {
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
  check(checks, `${prefix}_case_ids_distinct`, cases.length === 2 && new Set(cases.map((c) => c.caseId)).size === 2 && cases.every((c) => typeof c.caseId === 'string' && c.caseId.length > 0), {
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

  const storageDetail = cases.map((c, i) => ({
    caseId: c.caseId,
    storageFinal: c.storageFinal,
    expectedSession: worker.expectedSession,
    expectedCache: worker.expectedCaches[i]
  }));
  const storageOk = cases.length === 2 && cases.every((c, i) => {
    const s = c.storageFinal || {};
    const str = JSON.stringify(s);
    return deepEqual(s.demo_session, worker.expectedSession)
      && deepEqual(s.demo_cache, worker.expectedCaches[i])
      && worker.forbiddenTokens.every((t) => !str.includes(t));
  });
  check(checks, `${prefix}_storage_isolated`, storageOk, { cases: storageDetail });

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
  check(checks, `${prefix}_screenshot_names_isolated`, shotsForbiddenAbsent && worker.expectedScreenshots.every((f) => rawShots.some((p) => p.includes(f))), {
    rawShots,
    expectedFragments: worker.expectedScreenshots,
    forbiddenFragments: worker.forbiddenScreenshotTokens
  });

  return { cases, totalAssertions, storageDetail };
}

async function copyWorkerScreenshots(worker, run, prefix) {
  const shots = [];
  const runId = run.manifest?.runId || 'run';
  for (const fragment of worker.expectedScreenshots) {
    const name = `${prefix}-${worker.key}-${runId}-${fragment}.png`;
    const copied = await copyScreenshot(run, fragment, SCREENSHOT_DIR, name);
    shots.push({ name, fragment, scenario: prefix, workerId: worker.id, runId, ...copied });
  }
  return shots;
}

function screenshotChecks(checks, prefix, shots, expectedCount) {
  const ok = shots.length === expectedCount && shots.every((s) => s.copied && s.isPng && s.bytes > 10000);
  check(checks, `${prefix}_screenshots_valid_png`, ok, { shots });
  return ok;
}

async function runPositive(opts) {
  const artifact = opts.artifact ? path.resolve(opts.artifact) : DEFAULT_ARTIFACT;
  const summaryPath = opts.summary ? path.resolve(opts.summary) : path.join(RESULTS_DIR, 'uni-app-summary.json');
  await fsp.mkdir(RESULTS_DIR, { recursive: true });
  if (!fs.existsSync(artifact) || !fs.existsSync(path.join(artifact, 'app.json'))) {
    const summary = {
      scenario: 'uni-app',
      skipped: true,
      reason: 'compiled uni-app artifact not found at ' + artifact,
      buildInstructions: 'Run npm run build:uni from the package root (see uni-app/BUILD.md), then rerun npm run poc:uni'
    };
    await fsp.writeFile(summaryPath, JSON.stringify(summary, null, 2), 'utf8');
    console.log(JSON.stringify(summary, null, 2));
    process.exitCode = 2;
    return;
  }
  const browserPath = findBrowser();
  if (!browserPath) {
    console.error('No local Chrome/Edge executable found. Set PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH.');
    process.exitCode = 2;
    return;
  }
  const workersDir = opts.workersDir ? path.resolve(opts.workersDir) : path.join(ROOT, 'workers', 'uni-app');
  await fsp.rm(workersDir, { recursive: true, force: true });
  await fsp.mkdir(workersDir, { recursive: true });

  const runs = await Promise.all(WORKERS.map((w) => runWorkerTest({
    cliPath: CLI,
    cwd: ROOT,
    artifactSource: artifact,
    spec: w.spec,
    workerDir: path.join(workersDir, w.id),
    browserPath,
    workerId: w.id
  })));
  const [runList, runDetail] = runs;
  const checks = [];

  const winList = timelineWindow(runList.timeline);
  const winDetail = timelineWindow(runDetail.timeline);
  const processOverlapMs = Math.min(runList.endedAt, runDetail.endedAt) - Math.max(runList.startedAt, runDetail.startedAt);
  const testOverlapMs = (winList.start && winList.end && winDetail.start && winDetail.end)
    ? Math.min(winList.end, winDetail.end) - Math.max(winList.start, winDetail.start)
    : -1;

  check(checks, 'distinct_pids', runList.pid !== runDetail.pid && winList.pid === runList.pid && winDetail.pid === runDetail.pid, {
    pidList: runList.pid,
    pidDetail: runDetail.pid
  });
  check(checks, 'process_windows_overlap', processOverlapMs > 0, { processOverlapMs });
  check(checks, 'test_windows_overlap', testOverlapMs > 0, { testOverlapMs, winList, winDetail });

  const listResult = workerChecks({ worker: WORKERS[0], run: runList, checks, prefix: 'list' });
  const detailResult = workerChecks({ worker: WORKERS[1], run: runDetail, checks, prefix: 'detail' });

  const shots = [
    ...(await copyWorkerScreenshots(WORKERS[0], runList, 'uni-positive')),
    ...(await copyWorkerScreenshots(WORKERS[1], runDetail, 'uni-positive'))
  ];
  screenshotChecks(checks, 'merged', shots, 8);

  const summary = {
    scenario: 'uni-app',
    generatedAt: new Date().toISOString(),
    node: process.version,
    platform: process.platform + ' ' + process.arch,
    browserPath,
    artifactSource: artifact,
    artifactSourceHash: await sha256Tree(artifact),
    ok: checks.every((c) => c.pass),
    overlap: { processOverlapMs, testOverlapMs },
    checks,
    cases: {
      list: listResult.cases,
      detail: detailResult.cases
    },
    workers: {
      list: summarizeRun(runList),
      detail: summarizeRun(runDetail)
    },
    screenshots: shots
  };
  await fsp.writeFile(summaryPath, JSON.stringify(summary, null, 2), 'utf8');
  console.log(JSON.stringify({
    scenario: 'uni-app',
    ok: summary.ok,
    failedChecks: checks.filter((c) => !c.pass).map((c) => c.name),
    overlap: summary.overlap,
    caseSummary: {
      list: listResult.cases.map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions, passed: c.passedAssertions, skipped: c.skipped })),
      detail: detailResult.cases.map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions, passed: c.passedAssertions, skipped: c.skipped }))
    },
    summary: summaryPath
  }, null, 2));
  process.exitCode = summary.ok ? 0 : 1;
}

async function runNegative(opts) {
  const target = opts.breakTarget;
  if (target !== 'list' && target !== 'detail') {
    console.error('Usage: node verify-uni-app.mjs --negative --break list|detail');
    process.exitCode = 2;
    return;
  }
  const worker = WORKERS.find((w) => w.key === target);
  const other = WORKERS.find((w) => w.key !== target);
  const browserPath = findBrowser();
  if (!browserPath) {
    console.error('No local Chrome/Edge executable found. Set PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH.');
    process.exitCode = 2;
    return;
  }
  const summaryPath = opts.summary
    ? path.resolve(opts.summary)
    : path.join(RESULTS_DIR, `uni-app-negative-${target}-summary.json`);
  await fsp.mkdir(RESULTS_DIR, { recursive: true });
  const workersDir = opts.workersDir
    ? path.resolve(opts.workersDir)
    : path.join(ROOT, 'workers', `uni-app-negative-${target}`);
  await fsp.rm(workersDir, { recursive: true, force: true });
  await fsp.mkdir(workersDir, { recursive: true });

  const buildRoot = path.join(workersDir, 'build');
  const buildAppDir = path.join(buildRoot, 'uni-app');
  const sharedNodeModules = path.join(UNI_APP_DIR, 'node_modules');
  if (!fs.existsSync(path.join(sharedNodeModules, '@vue', 'cli-service'))) {
    console.error('uni-app/node_modules missing. Run: cd uni-app && npm ci --ignore-scripts --legacy-peer-deps --no-audit --no-fund');
    process.exitCode = 2;
    return;
  }
  await prepareUniAppCopy({
    sourceDir: UNI_APP_DIR,
    destDir: buildAppDir,
    sharedNodeModules
  });

  const originalPageFile = target === 'detail'
    ? path.join(UNI_APP_DIR, 'src', 'pages', 'detail', 'detail.vue')
    : path.join(UNI_APP_DIR, 'src', 'pages', 'list', 'list.vue');
  const buildPageFile = target === 'detail'
    ? path.join(buildAppDir, 'src', 'pages', 'detail', 'detail.vue')
    : path.join(buildAppDir, 'src', 'pages', 'list', 'list.vue');
  const originalSource = await fsp.readFile(buildPageFile, 'utf8');
  let brokenSource = originalSource;
  if (target === 'detail') {
    brokenSource = brokenSource.replace('return this.note.length;', 'return this.note.length + 1;');
  } else {
    brokenSource = brokenSource.replace('筛选结果：{{ items.length }} 条', '筛选结果：{{ items.length + 1 }} 条');
  }
  if (brokenSource === originalSource) {
    throw new Error('negative break replacement did not apply for target=' + target);
  }
  await fsp.writeFile(buildPageFile, brokenSource, 'utf8');
  const breakInfo = {
    target,
    file: target === 'detail' ? 'src/pages/detail/detail.vue' : 'src/pages/list/list.vue',
    description: target === 'detail'
      ? 'computed noteCount changed from this.note.length to this.note.length + 1'
      : 'result count text changed from items.length to items.length + 1',
    sourceHashBefore: sha256File(originalPageFile),
    sourceHashAfter: sha256File(buildPageFile)
  };

  const build = await buildUniApp({ appDir: buildAppDir, logFile: path.join(buildRoot, 'build.log') });
  const distHash = await sha256Tree(build.distDir);
  const checks = [];
  check(checks, 'negative_build_ok', build.exitCode === 0 && distHash.files === 16, {
    exitCode: build.exitCode,
    durationMs: build.durationMs,
    distHash
  });
  check(checks, 'break_applied', breakInfo.sourceHashBefore !== breakInfo.sourceHashAfter, breakInfo);

  const runs = await Promise.all([worker, other].map((w) => runWorkerTest({
    cliPath: CLI,
    cwd: ROOT,
    artifactSource: build.distDir,
    spec: w.spec,
    workerDir: path.join(workersDir, w.id),
    browserPath,
    workerId: w.id
  })));
  const brokenRun = runs[0];
  const healthyRun = runs[1];
  const brokenCases = (brokenRun.results || []).map(summarizeCase);
  const healthyResult = workerChecks({ worker: other, run: healthyRun, checks, prefix: `healthy_${other.key}` });
  check(checks, `healthy_${other.key}_exit_0`, healthyRun.exitCode === 0, { exitCode: healthyRun.exitCode });

  const brokenCase0 = brokenCases[0];
  const brokenCase1 = brokenCases[1];
  const expectedErrorFragment = target === 'detail' ? '字数' : '筛选结果';
  check(checks, 'broken_side_exit_nonzero', brokenRun.exitCode !== 0, { exitCode: brokenRun.exitCode });
  check(checks, 'broken_side_gate_failed', brokenRun.gate?.ok === false && brokenRun.gateRecheck?.exitCode !== 0, {
    gateOk: brokenRun.gate?.ok,
    layerVerdict: brokenRun.gate?.layerVerdict,
    gateRecheckExitCode: brokenRun.gateRecheck?.exitCode
  });
  check(checks, 'broken_side_case_count', brokenCases.length === 2, { caseIds: brokenCases.map((c) => c.caseId) });
  check(checks, 'broken_side_no_skipped', brokenCases.length === 2 && brokenCases.every((c) => !c.skipped && c.status !== 'SKIPPED'), {
    statuses: brokenCases.map((c) => ({ caseId: c.caseId, status: c.status, skipped: c.skipped }))
  });
  check(checks, 'broken_side_original_case_passes', Boolean(brokenCase0)
    && brokenCase0.status === 'PASS'
    && brokenCase0.assertions >= worker.minAssertions[0]
    && brokenCase0.failedAssertions === 0
    && brokenCase0.passedAssertions === brokenCase0.assertions, {
    case0: brokenCase0
  });
  check(checks, 'broken_side_supplementary_case_fails', Boolean(brokenCase1)
    && brokenCase1.status !== 'PASS'
    && brokenCase1.status !== 'SKIPPED'
    && !brokenCase1.skipped
    && brokenCase1.failedAssertions > 0
    && typeof brokenCase1.errorMessage === 'string'
    && brokenCase1.errorMessage.includes(expectedErrorFragment), {
    case1: brokenCase1,
    expectedErrorFragment
  });
  const brokenGateSummary = brokenRun.gate?.summary || {};
  check(checks, 'broken_side_gate_counts', brokenGateSummary.cases === 2
    && brokenGateSummary.passedCases === 1
    && brokenGateSummary.skippedCases === 0
    && brokenGateSummary.assertions > brokenGateSummary.passedAssertions, {
    gateSummary: {
      cases: brokenGateSummary.cases,
      passedCases: brokenGateSummary.passedCases,
      skippedCases: brokenGateSummary.skippedCases,
      assertions: brokenGateSummary.assertions,
      passedAssertions: brokenGateSummary.passedAssertions
    }
  });

  const healthyShots = await copyWorkerScreenshots(other, healthyRun, `uni-negative-${target}`);
  screenshotChecks(checks, `healthy_${other.key}`, healthyShots, other.expectedScreenshots.length);

  const aggregateGate = {
    ok: Boolean(brokenRun.gate?.ok && healthyRun.gate?.ok),
    brokenSideGateOk: brokenRun.gate?.ok ?? null,
    healthySideGateOk: healthyRun.gate?.ok ?? null
  };
  check(checks, 'aggregate_gate_nonzero', aggregateGate.ok === false, aggregateGate);

  const pocExpectationsMet = checks.every((c) => c.pass);
  const summary = {
    scenario: 'uni-app-negative',
    breakTarget: target,
    generatedAt: new Date().toISOString(),
    node: process.version,
    platform: process.platform + ' ' + process.arch,
    browserPath,
    ok: pocExpectationsMet,
    pocExpectationsMet,
    aggregateGate,
    build: {
      pid: build.pid,
      exitCode: build.exitCode,
      durationMs: build.durationMs,
      distDir: build.distDir,
      distHash,
      breakInfo
    },
    checks,
    cases: {
      [worker.key]: brokenCases,
      [other.key]: healthyResult.cases
    },
    workers: {
      [worker.key]: summarizeRun(brokenRun),
      [other.key]: summarizeRun(healthyRun)
    },
    screenshots: healthyShots
  };
  await fsp.writeFile(summaryPath, JSON.stringify(summary, null, 2), 'utf8');
  console.log(JSON.stringify({
    scenario: 'uni-app-negative',
    breakTarget: target,
    pocExpectationsMet,
    aggregateGate,
    failedChecks: checks.filter((c) => !c.pass).map((c) => c.name),
    brokenCase: brokenCase1 ? {
      caseId: brokenCase1.caseId,
      status: brokenCase1.status,
      assertions: brokenCase1.assertions,
      failedAssertions: brokenCase1.failedAssertions,
      errorMessage: brokenCase1.errorMessage
    } : null,
    healthyCases: healthyResult.cases.map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions, skipped: c.skipped })),
    summary: summaryPath
  }, null, 2));
  process.exitCode = pocExpectationsMet ? 1 : 2;
}

const opts = parseArgs(process.argv.slice(2));
const main = opts.negative ? runNegative(opts) : runPositive(opts);
main.catch((err) => {
  console.error(err?.stack || String(err));
  process.exitCode = 2;
});
