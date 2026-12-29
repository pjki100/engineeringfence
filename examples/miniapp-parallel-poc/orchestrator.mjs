import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const CLI = path.join(ROOT, 'node_modules', 'mp-headless-runtime', 'src', 'cli.mjs');
const FIXTURE = path.join(ROOT, 'fixtures', 'synthetic-mp');
const WORKERS_DIR = path.join(ROOT, 'workers');
const RESULTS_DIR = path.join(ROOT, 'results');

const WORKERS = {
  list: {
    id: 'list-worker',
    spec: path.join(ROOT, 'specs', 'list-filter.spec.mjs'),
    expectedSession: { nickname: '演示用户甲', role: 'list-worker' },
    expectedCache: { owner: 'list-worker', lastFilter: 'todo', savedCount: 0 },
    forbiddenTokens: ['演示用户乙', 'detail-worker', 'ITEM-101', '乙视角条目一零一']
  },
  detail: {
    id: 'detail-worker',
    spec: path.join(ROOT, 'specs', 'detail-save.spec.mjs'),
    expectedSession: { nickname: '演示用户乙', role: 'detail-worker' },
    expectedCache: { owner: 'detail-worker', lastFilter: 'done', savedCount: 4, lastSavedId: 'ITEM-101' },
    forbiddenTokens: ['演示用户甲', 'list-worker', 'ITEM-001', '甲视角条目一']
  },
  detailFail: {
    id: 'detail-worker-fail',
    spec: path.join(ROOT, 'specs', 'detail-save-fail.spec.mjs'),
    expectedSession: { nickname: '演示用户乙', role: 'detail-worker' },
    expectedCache: { owner: 'detail-worker', lastFilter: 'done', savedCount: 4, lastSavedId: 'ITEM-101' },
    forbiddenTokens: ['演示用户甲', 'list-worker', 'ITEM-001', '甲视角条目一']
  }
};

function parseArgs(argv) {
  const out = { scenario: 'all' };
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === '--scenario') out.scenario = argv[i + 1];
  }
  return out;
}

function findBrowser() {
  const candidates = [
    process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
    process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Google', 'Chrome', 'Bin', 'chrome.exe'),
    process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Google', 'Chrome', 'Application', 'chrome.exe'),
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\Microsoft Edge.exe',
    'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser'
  ].filter(Boolean);
  for (const candidate of candidates) {
    try {
      if (fs.existsSync(candidate)) return candidate;
    } catch {
      // try next candidate
    }
  }
  return null;
}

function buildChildEnv(extra = {}) {
  const allow = [
    'PATH', 'Path', 'SystemRoot', 'SYSTEMROOT', 'windir', 'ComSpec', 'PATHEXT',
    'TEMP', 'TMP', 'USERPROFILE', 'HOMEDRIVE', 'HOMEPATH', 'LOCALAPPDATA', 'APPDATA',
    'ProgramFiles', 'ProgramFiles(x86)', 'ProgramData', 'NUMBER_OF_PROCESSORS',
    'PROCESSOR_ARCHITECTURE', 'OS', 'COMPUTERNAME', 'USERNAME'
  ];
  const env = {};
  for (const key of allow) {
    if (process.env[key] !== undefined) env[key] = process.env[key];
  }
  return { ...env, ...extra };
}

async function sha256Tree(dir) {
  const files = [];
  async function walk(cur, relBase) {
    const entries = await fsp.readdir(cur, { withFileTypes: true });
    entries.sort((a, b) => a.name.localeCompare(b.name));
    for (const entry of entries) {
      const abs = path.join(cur, entry.name);
      const rel = relBase ? relBase + '/' + entry.name : entry.name;
      if (entry.isDirectory()) await walk(abs, rel);
      else if (entry.isFile()) files.push({ abs, rel });
    }
  }
  await walk(dir, '');
  const hash = crypto.createHash('sha256');
  for (const f of files) {
    hash.update(f.rel);
    hash.update('\0');
    hash.update(await fsp.readFile(f.abs));
    hash.update('\0');
  }
  return { files: files.length, sha256: hash.digest('hex') };
}

function readJson(file) {
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

function readTimeline(file) {
  if (!fs.existsSync(file)) return [];
  return fs.readFileSync(file, 'utf8').split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line));
}

async function findRunDir(outDir) {
  const entries = await fsp.readdir(outDir, { withFileTypes: true });
  const dirs = entries.filter((e) => e.isDirectory()).map((e) => path.join(outDir, e.name));
  const withManifest = [];
  for (const d of dirs) {
    if (fs.existsSync(path.join(d, 'manifest.json'))) withManifest.push(d);
  }
  if (withManifest.length !== 1) {
    throw new Error('expected exactly 1 run dir under ' + outDir + ', found ' + withManifest.length);
  }
  return withManifest[0];
}

function runCli(args, env) {
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [CLI, ...args], {
      cwd: ROOT,
      env,
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true
    });
    let stdout = '';
    let stderr = '';
    child.stdout.on('data', (d) => { stdout += d.toString(); });
    child.stderr.on('data', (d) => { stderr += d.toString(); });
    child.on('error', (err) => resolve({ exitCode: -1, stdout, stderr: stderr + String(err) }));
    child.on('close', (code) => resolve({ exitCode: code ?? -1, stdout, stderr }));
  });
}

async function runWorker({ worker, roundDir, browserPath, extraEnv = {} }) {
  const workerDir = path.join(roundDir, worker.id);
  const artifactDir = path.join(workerDir, 'artifact');
  const outDir = path.join(workerDir, 'out');
  const timelineFile = path.join(workerDir, 'timeline.jsonl');
  await fsp.rm(workerDir, { recursive: true, force: true });
  await fsp.mkdir(workerDir, { recursive: true });
  await fsp.cp(FIXTURE, artifactDir, { recursive: true });
  const artifactBefore = await sha256Tree(artifactDir);

  const env = buildChildEnv({
    PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH: browserPath,
    POC_TIMELINE_FILE: timelineFile,
    POC_WORKER_ID: worker.id,
    ...extraEnv
  });
  const args = [
    'test',
    '--artifact', artifactDir,
    '--spec', worker.spec,
    '--provider', 'browser-visual',
    '--out', outDir
  ];
  const startedAt = Date.now();
  const child = spawn(process.execPath, [CLI, ...args], {
    cwd: ROOT,
    env,
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true
  });
  let stdout = '';
  let stderr = '';
  child.stdout.on('data', (d) => { stdout += d.toString(); });
  child.stderr.on('data', (d) => { stderr += d.toString(); });
  const exitCode = await new Promise((resolve) => {
    child.on('error', (err) => { stderr += String(err); resolve(-1); });
    child.on('close', (code) => resolve(code ?? -1));
  });
  const endedAt = Date.now();
  await fsp.writeFile(path.join(workerDir, 'worker.stdout.log'), stdout, 'utf8');
  await fsp.writeFile(path.join(workerDir, 'worker.stderr.log'), stderr, 'utf8');

  const runDir = await findRunDir(outDir);
  const manifest = readJson(path.join(runDir, 'manifest.json'));
  const results = readJson(path.join(runDir, 'results.json'));
  const gate = readJson(path.join(runDir, 'gate.json'));
  const timeline = readTimeline(timelineFile);
  const artifactAfter = await sha256Tree(artifactDir);
  const gateRecheck = await runCli(['gate', '--run', runDir], buildChildEnv());

  return {
    workerId: worker.id,
    pid: child.pid,
    exitCode,
    startedAt,
    endedAt,
    durationMs: endedAt - startedAt,
    workerDir,
    artifactDir,
    outDir,
    runDir,
    timelineFile,
    timeline,
    manifest,
    results,
    gate,
    gateRecheck: { exitCode: gateRecheck.exitCode, stdout: gateRecheck.stdout.slice(0, 4000) },
    artifactBefore,
    artifactAfter,
    stdoutTail: stdout.slice(-2000),
    stderrTail: stderr.slice(-2000)
  };
}

function timelineWindow(timeline) {
  const start = timeline.find((e) => e.event === 'test-start');
  const end = [...timeline].reverse().find((e) => e.event === 'test-end' || e.event === 'test-error');
  return {
    start: start ? start.t : null,
    end: end ? end.t : null,
    pid: timeline.length ? timeline[0].pid : null,
    events: timeline.map((e) => ({ event: e.event, t: e.t, pid: e.pid }))
  };
}

function pngInfo(file) {
  if (!fs.existsSync(file)) return { exists: false };
  const buf = fs.readFileSync(file);
  const isPng = buf.length > 8 && buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47;
  return { exists: true, bytes: buf.length, isPng, sha256: crypto.createHash('sha256').update(buf).digest('hex') };
}

function check(checks, name, pass, detail) {
  checks.push({ name, pass: Boolean(pass), detail });
  return Boolean(pass);
}

async function copyScreenshot(run, shotNameFragment, destName) {
  const shot = (run.results[0].screenshots || []).find((s) => String(s.path).includes(shotNameFragment));
  if (!shot) return { copied: false, reason: 'screenshot not found: ' + shotNameFragment };
  const src = path.join(run.runDir, shot.path);
  const dest = path.join(RESULTS_DIR, 'screenshots', destName);
  await fsp.mkdir(path.dirname(dest), { recursive: true });
  await fsp.copyFile(src, dest);
  return { copied: true, src, dest, ...pngInfo(dest) };
}

function summarizeRun(run) {
  const r = run.results[0];
  return {
    workerId: run.workerId,
    pid: run.pid,
    exitCode: run.exitCode,
    startedAt: run.startedAt,
    endedAt: run.endedAt,
    durationMs: run.durationMs,
    runDir: run.runDir,
    artifactDir: run.artifactDir,
    artifactBefore: run.artifactBefore,
    artifactAfter: run.artifactAfter,
    gate: { ok: run.gate.ok, layerVerdict: run.gate.layerVerdict, reasons: run.gate.reasons },
    gateRecheckExitCode: run.gateRecheck.exitCode,
    status: r.status,
    errorMessage: r.errorMessage,
    storageFinal: r.storageFinal,
    networkLogs: (r.networkLogs || []).map((n) => ({
      method: n.method,
      url: n.url,
      matched: n.matched,
      statusCode: n.statusCode,
      durationMs: n.durationMs,
      data: n.data,
      responseData: n.responseData
    })),
    routeAssertions: (r.assertions || []).filter((a) => a.op === 'routeAssert').map((a) => ({ status: a.status, expected: a.expected, actual: a.actual })),
    storageAssertions: (r.assertions || []).filter((a) => a.op === 'storageAssert').map((a) => ({ status: a.status, expected: a.expected, actual: a.actual })),
    assertionCount: (r.assertions || []).length,
    passedAssertions: (r.assertions || []).filter((a) => a.status === 'PASS').length,
    screenshots: (r.screenshots || []).map((s) => ({ path: s.path, bytes: s.bytes, sha256: s.sha256 })),
    timeline: timelineWindow(run.timeline)
  };
}

async function runHappyRound(round, browserPath) {
  const roundDir = path.join(WORKERS_DIR, 'happy-round-' + round);
  await fsp.rm(roundDir, { recursive: true, force: true });
  await fsp.mkdir(roundDir, { recursive: true });
  const [runA, runB] = await Promise.all([
    runWorker({ worker: WORKERS.list, roundDir, browserPath }),
    runWorker({ worker: WORKERS.detail, roundDir, browserPath })
  ]);
  const checks = [];
  const winA = timelineWindow(runA.timeline);
  const winB = timelineWindow(runB.timeline);
  const processOverlapMs = Math.min(runA.endedAt, runB.endedAt) - Math.max(runA.startedAt, runB.startedAt);
  const testOverlapMs = (winA.start && winA.end && winB.start && winB.end)
    ? Math.min(winA.end, winB.end) - Math.max(winA.start, winB.start)
    : -1;
  const totalWallMs = Math.max(runA.endedAt, runB.endedAt) - Math.min(runA.startedAt, runB.startedAt);
  const sumDurations = runA.durationMs + runB.durationMs;

  check(checks, 'both_workers_exit_0', runA.exitCode === 0 && runB.exitCode === 0, { exitA: runA.exitCode, exitB: runB.exitCode });
  check(checks, 'both_gates_pass', runA.gate.ok === true && runB.gate.ok === true && runA.gateRecheck.exitCode === 0 && runB.gateRecheck.exitCode === 0, { gateA: runA.gate, gateB: runB.gate, recheckA: runA.gateRecheck.exitCode, recheckB: runB.gateRecheck.exitCode });
  check(checks, 'distinct_pids', runA.pid !== runB.pid && winA.pid === runA.pid && winB.pid === runB.pid, { pidA: runA.pid, pidB: runB.pid, timelinePidA: winA.pid, timelinePidB: winB.pid });
  check(checks, 'process_windows_overlap', processOverlapMs > 0, { processOverlapMs, startedA: runA.startedAt, endedA: runA.endedAt, startedB: runB.startedAt, endedB: runB.endedAt });
  check(checks, 'test_windows_overlap', testOverlapMs > 0, { testOverlapMs, winA, winB });
  check(checks, 'wall_time_less_than_serial_sum', totalWallMs < sumDurations, { totalWallMs, sumDurations, savedMs: sumDurations - totalWallMs });

  const storageA = runA.results[0].storageFinal;
  const storageB = runB.results[0].storageFinal;
  const storageAStr = JSON.stringify(storageA);
  const storageBStr = JSON.stringify(storageB);
  check(checks, 'worker_A_storage_isolated', JSON.stringify(storageA.demo_session) === JSON.stringify(WORKERS.list.expectedSession) && JSON.stringify(storageA.demo_cache) === JSON.stringify(WORKERS.list.expectedCache) && WORKERS.list.forbiddenTokens.every((t) => !storageAStr.includes(t)), { storageA });
  check(checks, 'worker_B_storage_isolated', JSON.stringify(storageB.demo_session) === JSON.stringify(WORKERS.detail.expectedSession) && JSON.stringify(storageB.demo_cache) === JSON.stringify(WORKERS.detail.expectedCache) && WORKERS.detail.forbiddenTokens.every((t) => !storageBStr.includes(t)), { storageB });

  const logsA = runA.results[0].networkLogs || [];
  const logsB = runB.results[0].networkLogs || [];
  const aFilterTodo = logsA.find((l) => l.url.includes('/api/items?filter=todo'));
  const aFilterAll = logsA.find((l) => l.url.includes('/api/items?filter=all'));
  const bSave = logsB.find((l) => l.url.includes('/api/items/ITEM-101/save'));
  const bFilterDone = logsB.find((l) => l.url.includes('/api/items?filter=done'));
  check(checks, 'worker_A_mocks_isolated', logsA.length > 0 && logsA.every((l) => l.matched === true) && Boolean(aFilterTodo) && aFilterTodo.durationMs >= 1000 && JSON.stringify(aFilterAll?.responseData || {}).includes('甲视角条目一') && !JSON.stringify(aFilterAll?.responseData || {}).includes('乙视角条目一零一'), { logsA: logsA.map((l) => ({ method: l.method, url: l.url, matched: l.matched, durationMs: l.durationMs })) });
  check(checks, 'worker_B_mocks_isolated', logsB.length > 0 && logsB.every((l) => l.matched === true) && Boolean(bSave) && bSave.method === 'POST' && bSave.durationMs >= 1300 && bSave.data?.note === '已核验备注' && JSON.stringify(bFilterDone?.responseData || {}).includes('乙视角条目一零一') && !JSON.stringify(bFilterDone?.responseData || {}).includes('甲视角条目一'), { logsB: logsB.map((l) => ({ method: l.method, url: l.url, matched: l.matched, durationMs: l.durationMs, data: l.data })) });

  const routeA = runA.results[0].assertions.filter((a) => a.op === 'routeAssert');
  const routeB = runB.results[0].assertions.filter((a) => a.op === 'routeAssert');
  const hasRoute = (list, route, depth, query) => list.some((a) => a.status === 'PASS' && a.actual && a.actual.route === route && a.actual.depth === depth && (!query || JSON.stringify(a.actual.query) === JSON.stringify(query)));
  check(checks, 'worker_A_route_stack', hasRoute(routeA, '/pages/list/list', 1) && hasRoute(routeA, '/pages/detail/detail', 2, { id: 'ITEM-001' }), { routeA });
  check(checks, 'worker_B_route_stack', hasRoute(routeB, '/pages/list/list', 1) && hasRoute(routeB, '/pages/detail/detail', 2, { id: 'ITEM-101' }), { routeB });

  check(checks, 'artifact_dirs_distinct', runA.artifactDir !== runB.artifactDir, { artifactA: runA.artifactDir, artifactB: runB.artifactDir });
  check(checks, 'artifact_A_readonly', runA.artifactBefore.sha256 === runA.artifactAfter.sha256 && runA.manifest.artifactBefore.sha256 === runA.manifest.artifactAfter.sha256 && runA.artifactBefore.files === runA.artifactAfter.files, { before: runA.artifactBefore, after: runA.artifactAfter, manifestBefore: runA.manifest.artifactBefore, manifestAfter: runA.manifest.artifactAfter });
  check(checks, 'artifact_B_readonly', runB.artifactBefore.sha256 === runB.artifactAfter.sha256 && runB.manifest.artifactBefore.sha256 === runB.manifest.artifactAfter.sha256 && runB.artifactBefore.files === runB.artifactAfter.files, { before: runB.artifactBefore, after: runB.artifactAfter, manifestBefore: runB.manifest.artifactBefore, manifestAfter: runB.manifest.artifactAfter });

  const shots = [];
  for (const [run, frag, name] of [
    [runA, 'list-filtered', 'round' + round + '-list-filtered.png'],
    [runA, 'list-detail', 'round' + round + '-list-detail.png'],
    [runB, 'detail-saved', 'round' + round + '-detail-saved.png'],
    [runB, 'list-after-back', 'round' + round + '-list-after-back.png']
  ]) {
    const copied = await copyScreenshot(run, frag, name);
    shots.push({ name, ...copied });
  }
  check(checks, 'screenshots_valid_png', shots.length === 4 && shots.every((s) => s.copied && s.isPng && s.bytes > 10000), { shots });

  const outDirEntriesA = await fsp.readdir(runA.outDir, { withFileTypes: true });
  const outDirEntriesB = await fsp.readdir(runB.outDir, { withFileTypes: true });
  check(checks, 'isolated_out_dirs_single_run', runA.outDir !== runB.outDir && outDirEntriesA.filter((e) => e.isDirectory()).length === 1 && outDirEntriesB.filter((e) => e.isDirectory()).length === 1, { outA: runA.outDir, outB: runB.outDir, entriesA: outDirEntriesA.map((e) => e.name), entriesB: outDirEntriesB.map((e) => e.name) });

  return {
    round,
    checks,
    ok: checks.every((c) => c.pass),
    overlap: { processOverlapMs, testOverlapMs, totalWallMs, sumDurations },
    workers: { list: summarizeRun(runA), detail: summarizeRun(runB) },
    screenshots: shots
  };
}

async function runHappy(browserPath) {
  const rounds = [];
  for (const round of [1, 2]) {
    rounds.push(await runHappyRound(round, browserPath));
  }
  const checks = [];
  check(checks, 'round1_ok', rounds[0].ok, { failed: rounds[0].checks.filter((c) => !c.pass) });
  check(checks, 'round2_ok', rounds[1].ok, { failed: rounds[1].checks.filter((c) => !c.pass) });
  const runId1A = path.basename(rounds[0].workers.list.runDir);
  const runId2A = path.basename(rounds[1].workers.list.runDir);
  const runId1B = path.basename(rounds[0].workers.detail.runDir);
  const runId2B = path.basename(rounds[1].workers.detail.runDir);
  check(checks, 'rerun_fresh_run_ids', runId1A !== runId2A && runId1B !== runId2B, { runId1A, runId2A, runId1B, runId2B });
  const seedAssertA = rounds[1].workers.list.storageAssertions.find((a) => a.status === 'PASS' && a.actual && a.actual.owner === 'list-worker' && a.actual.lastFilter === 'all' && a.actual.savedCount === 0);
  const seedAssertB = rounds[1].workers.detail.storageAssertions.find((a) => a.status === 'PASS' && a.actual && a.actual.owner === 'detail-worker' && a.actual.lastFilter === 'done' && a.actual.savedCount === 3);
  check(checks, 'rerun_storage_reseeded', Boolean(seedAssertA) && Boolean(seedAssertB), { round2InitialSeedA: seedAssertA?.actual ?? null, round2InitialSeedB: seedAssertB?.actual ?? null, round2FinalA: rounds[1].workers.list.storageFinal.demo_cache, round2FinalB: rounds[1].workers.detail.storageFinal.demo_cache });
  const summary = {
    scenario: 'happy',
    generatedAt: new Date().toISOString(),
    node: process.version,
    platform: process.platform + ' ' + process.arch,
    browserPath,
    ok: checks.every((c) => c.pass),
    checks,
    rounds
  };
  await fsp.mkdir(RESULTS_DIR, { recursive: true });
  await fsp.writeFile(path.join(RESULTS_DIR, 'happy-summary.json'), JSON.stringify(summary, null, 2), 'utf8');
  return summary;
}

async function runFailure(browserPath) {
  const roundDir = path.join(WORKERS_DIR, 'failure');
  await fsp.rm(roundDir, { recursive: true, force: true });
  await fsp.mkdir(roundDir, { recursive: true });
  const [runA, runB] = await Promise.all([
    runWorker({ worker: WORKERS.list, roundDir, browserPath }),
    runWorker({ worker: WORKERS.detailFail, roundDir, browserPath })
  ]);
  const checks = [];
  check(checks, 'worker_A_passes', runA.exitCode === 0 && runA.gate.ok === true && runA.gateRecheck.exitCode === 0, { exitA: runA.exitCode, gateA: runA.gate, recheckA: runA.gateRecheck.exitCode });
  check(checks, 'worker_B_fails_nonzero', runB.exitCode !== 0 && runB.gate.ok === false && runB.gateRecheck.exitCode !== 0, { exitB: runB.exitCode, gateB: runB.gate, recheckB: runB.gateRecheck.exitCode });
  const failResult = runB.results[0];
  check(checks, 'worker_B_failure_recorded', failResult.status === 'FAIL' && String(failResult.errorMessage || '').includes('故意失败-该文本不应存在'), { status: failResult.status, errorMessage: failResult.errorMessage, failedAssertions: (failResult.assertions || []).filter((a) => a.status !== 'PASS') });
  const storageA = runA.results[0].storageFinal;
  const storageAStr = JSON.stringify(storageA);
  check(checks, 'worker_A_not_polluted', JSON.stringify(storageA.demo_session) === JSON.stringify(WORKERS.list.expectedSession) && JSON.stringify(storageA.demo_cache) === JSON.stringify(WORKERS.list.expectedCache) && WORKERS.list.forbiddenTokens.every((t) => !storageAStr.includes(t)), { storageA });
  check(checks, 'worker_A_artifact_readonly', runA.artifactBefore.sha256 === runA.artifactAfter.sha256 && runA.manifest.artifactBefore.sha256 === runA.manifest.artifactAfter.sha256, { before: runA.artifactBefore, after: runA.artifactAfter });
  check(checks, 'worker_B_artifact_readonly', runB.artifactBefore.sha256 === runB.artifactAfter.sha256 && runB.manifest.artifactBefore.sha256 === runB.manifest.artifactAfter.sha256, { before: runB.artifactBefore, after: runB.artifactAfter });
  const shots = [];
  for (const [run, frag, name] of [
    [runA, 'list-filtered', 'failure-list-filtered.png'],
    [runB, 'detail-before-fail', 'failure-detail-before-fail.png']
  ]) {
    const copied = await copyScreenshot(run, frag, name);
    shots.push({ name, ...copied });
  }
  check(checks, 'screenshots_valid_png', shots.every((s) => s.copied && s.isPng && s.bytes > 10000), { shots });

  const aggregateGate = {
    ok: runA.exitCode === 0 && runB.exitCode === 0 && runA.gate.ok === true && runB.gate.ok === true,
    workers: {
      list: { exitCode: runA.exitCode, gateOk: runA.gate.ok },
      detailFail: { exitCode: runB.exitCode, gateOk: runB.gate.ok }
    }
  };
  check(checks, 'aggregate_gate_nonzero', aggregateGate.ok === false, aggregateGate);
  const summary = {
    scenario: 'failure',
    generatedAt: new Date().toISOString(),
    node: process.version,
    platform: process.platform + ' ' + process.arch,
    browserPath,
    aggregateGate,
    pocExpectationsMet: checks.every((c) => c.pass),
    checks,
    workers: { list: summarizeRun(runA), detailFail: summarizeRun(runB) },
    screenshots: shots
  };
  await fsp.mkdir(RESULTS_DIR, { recursive: true });
  await fsp.writeFile(path.join(RESULTS_DIR, 'failure-summary.json'), JSON.stringify(summary, null, 2), 'utf8');
  return summary;
}

async function main() {
  const { scenario } = parseArgs(process.argv.slice(2));
  const browserPath = findBrowser();
  if (!browserPath) {
    console.error('No local Chrome/Edge executable found. Set PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH.');
    process.exitCode = 2;
    return;
  }
  if (!fs.existsSync(CLI)) {
    console.error('mp-headless-runtime is not installed. Run: npm ci --ignore-scripts');
    process.exitCode = 2;
    return;
  }
  if (scenario === 'happy') {
    const s = await runHappy(browserPath);
    console.log(JSON.stringify({ scenario: 'happy', ok: s.ok, failedChecks: s.checks.filter((c) => !c.pass).map((c) => c.name), overlap: s.rounds.map((r) => r.overlap), summary: path.join(RESULTS_DIR, 'happy-summary.json') }, null, 2));
    process.exitCode = s.ok ? 0 : 1;
    return;
  }
  if (scenario === 'failure') {
    const s = await runFailure(browserPath);
    console.log(JSON.stringify({ scenario: 'failure', aggregateGate: s.aggregateGate, pocExpectationsMet: s.pocExpectationsMet, failedChecks: s.checks.filter((c) => !c.pass).map((c) => c.name), summary: path.join(RESULTS_DIR, 'failure-summary.json') }, null, 2));
    process.exitCode = s.aggregateGate.ok ? 0 : 1;
    return;
  }
  if (scenario === 'all') {
    const happy = await runHappy(browserPath);
    const failure = await runFailure(browserPath);
    const ok = happy.ok === true && failure.pocExpectationsMet === true && failure.aggregateGate.ok === false;
    console.log(JSON.stringify({ scenario: 'all', ok, happyOk: happy.ok, failureExpectationsMet: failure.pocExpectationsMet, failureAggregateGate: failure.aggregateGate, failedHappyChecks: happy.checks.filter((c) => !c.pass).map((c) => c.name), failedFailureChecks: failure.checks.filter((c) => !c.pass).map((c) => c.name), summaries: [path.join(RESULTS_DIR, 'happy-summary.json'), path.join(RESULTS_DIR, 'failure-summary.json')] }, null, 2));
    process.exitCode = ok ? 0 : 1;
    return;
  }
  console.error('unknown scenario: ' + scenario);
  process.exitCode = 2;
}

main().catch((err) => {
  console.error(err?.stack || String(err));
  process.exitCode = 2;
});
