import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';

export function buildChildEnv(extra = {}) {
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

export function findBrowser() {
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

export async function sha256Tree(dir) {
  if (!fs.existsSync(dir)) return { files: 0, sha256: null };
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

export function sha256File(file) {
  return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
}

export function readJson(file) {
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

export function readTimeline(file) {
  if (!fs.existsSync(file)) return [];
  return fs.readFileSync(file, 'utf8').split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line));
}

export async function findRunDir(outDir) {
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

export function runCli(cliPath, cwd, args, env) {
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [cliPath, ...args], {
      cwd,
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

export async function copyMerge(src, dest) {
  await fsp.mkdir(dest, { recursive: true });
  const entries = await fsp.readdir(src, { withFileTypes: true });
  for (const entry of entries) {
    const s = path.join(src, entry.name);
    const d = path.join(dest, entry.name);
    if (entry.isDirectory()) await copyMerge(s, d);
    else await fsp.copyFile(s, d);
  }
}

export async function copySourceTree(srcDir, destDir, { exclude = [] } = {}) {
  await fsp.mkdir(destDir, { recursive: true });
  const entries = await fsp.readdir(srcDir, { withFileTypes: true });
  for (const entry of entries) {
    if (exclude.includes(entry.name)) continue;
    if (entry.isFile() && /\.log$/i.test(entry.name)) continue;
    await fsp.cp(path.join(srcDir, entry.name), path.join(destDir, entry.name), { recursive: true });
  }
}

export async function applyOverlay(overlayRoot, destAppDir) {
  const appPart = path.join(overlayRoot, 'uni-app');
  if (fs.existsSync(appPart)) {
    await copyMerge(appPart, destAppDir);
  }
  const specsPart = path.join(overlayRoot, 'specs');
  if (fs.existsSync(specsPart)) {
    await copyMerge(specsPart, path.join(destAppDir, 'specs'));
  }
}

export async function linkNodeModules(sharedDir, targetDir) {
  await fsp.mkdir(targetDir, { recursive: true });
  let junctions = 0;
  let copies = 0;
  const entries = await fsp.readdir(sharedDir, { withFileTypes: true });
  for (const entry of entries) {
    if (entry.name === '.cache') continue;
    const src = path.resolve(sharedDir, entry.name);
    const dst = path.join(targetDir, entry.name);
    if (entry.isDirectory() && entry.name !== '.bin') {
      await fsp.symlink(src, dst, 'junction');
      junctions += 1;
    } else if (entry.isDirectory()) {
      await fsp.cp(src, dst, { recursive: true });
      copies += 1;
    } else {
      await fsp.copyFile(src, dst);
      copies += 1;
    }
  }
  await fsp.mkdir(path.join(targetDir, '.cache'), { recursive: true });
  return { junctions, copies, cacheDir: path.join(targetDir, '.cache') };
}

export async function prepareUniAppCopy({
  sourceDir,
  destDir,
  sharedNodeModules,
  baseOverlayDir,
  baseSpecsDir,
  devOverlayDir
}) {
  await copySourceTree(sourceDir, destDir, { exclude: ['node_modules', 'dist'] });
  if (baseOverlayDir) await applyOverlay(baseOverlayDir, destDir);
  if (baseSpecsDir) {
    await fsp.mkdir(path.join(destDir, 'specs'), { recursive: true });
    await copyMerge(baseSpecsDir, path.join(destDir, 'specs'));
  }
  if (devOverlayDir) await applyOverlay(devOverlayDir, destDir);
  const nodeModules = await linkNodeModules(sharedNodeModules, path.join(destDir, 'node_modules'));
  return { appDir: destDir, nodeModules };
}

export async function buildUniApp({ appDir, logFile, extraEnv = {} }) {
  const env = buildChildEnv({
    UNI_CLI_CONTEXT: appDir,
    NODE_OPTIONS: '--openssl-legacy-provider --require ./uni-build-fix.cjs',
    NODE_ENV: 'production',
    UNI_PLATFORM: 'mp-weixin',
    ...extraEnv
  });
  const startedAt = Date.now();
  const child = spawn(process.execPath, ['node_modules/@vue/cli-service/bin/vue-cli-service.js', 'uni-build'], {
    cwd: appDir,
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
  if (logFile) {
    await fsp.mkdir(path.dirname(logFile), { recursive: true });
    await fsp.writeFile(
      logFile,
      `# build ${new Date(startedAt).toISOString()} pid=${child.pid} exit=${exitCode}\n--- stdout ---\n${stdout}\n--- stderr ---\n${stderr}`,
      'utf8'
    );
  }
  return {
    pid: child.pid,
    startedAt,
    endedAt,
    durationMs: endedAt - startedAt,
    exitCode,
    appDir,
    distDir: path.join(appDir, 'dist', 'build', 'mp-weixin'),
    logFile: logFile || null,
    stdoutTail: stdout.slice(-1500),
    stderrTail: stderr.slice(-1500)
  };
}

export async function runWorkerTest({
  cliPath,
  cwd,
  artifactSource,
  spec,
  workerDir,
  browserPath,
  workerId
}) {
  await fsp.rm(workerDir, { recursive: true, force: true });
  await fsp.mkdir(workerDir, { recursive: true });
  const artifactDir = path.join(workerDir, 'artifact');
  const outDir = path.join(workerDir, 'out');
  const timelineFile = path.join(workerDir, 'timeline.jsonl');
  await fsp.cp(artifactSource, artifactDir, { recursive: true });
  const artifactBefore = await sha256Tree(artifactDir);
  const env = buildChildEnv({
    PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH: browserPath,
    POC_TIMELINE_FILE: timelineFile,
    POC_WORKER_ID: workerId
  });
  const args = [
    'test',
    '--artifact', artifactDir,
    '--spec', spec,
    '--provider', 'browser-visual',
    '--out', outDir
  ];
  const startedAt = Date.now();
  const child = spawn(process.execPath, [cliPath, ...args], {
    cwd,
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
  await fsp.writeFile(path.join(workerDir, 'test.stdout.log'), stdout, 'utf8');
  await fsp.writeFile(path.join(workerDir, 'test.stderr.log'), stderr, 'utf8');
  const runDir = await findRunDir(outDir);
  const manifest = readJson(path.join(runDir, 'manifest.json'));
  const results = readJson(path.join(runDir, 'results.json'));
  const gate = readJson(path.join(runDir, 'gate.json'));
  const timeline = readTimeline(timelineFile);
  const artifactAfter = await sha256Tree(artifactDir);
  const gateRecheck = await runCli(cliPath, cwd, ['gate', '--run', runDir], buildChildEnv());
  return {
    workerId,
    pid: child.pid,
    exitCode,
    startedAt,
    endedAt,
    durationMs: endedAt - startedAt,
    workerDir,
    artifactDir,
    artifactSource,
    outDir,
    runDir,
    timelineFile,
    timeline,
    manifest,
    results,
    gate,
    gateRecheck: {
      exitCode: gateRecheck.exitCode,
      stdout: gateRecheck.stdout.slice(0, 2000),
      stderr: gateRecheck.stderr.slice(0, 1000)
    },
    artifactBefore,
    artifactAfter,
    stdoutTail: stdout.slice(-1500),
    stderrTail: stderr.slice(-1500)
  };
}

export function timelineWindow(timeline) {
  const isStart = (e) => typeof e.event === 'string' && e.event.endsWith('test-start');
  const isEnd = (e) => typeof e.event === 'string' && (e.event.endsWith('test-end') || e.event.endsWith('test-error'));
  const starts = timeline.filter(isStart);
  const ends = timeline.filter(isEnd);
  return {
    start: starts.length ? Math.min(...starts.map((e) => e.t)) : null,
    end: ends.length ? Math.max(...ends.map((e) => e.t)) : null,
    pid: timeline.length ? timeline[0].pid : null,
    marks: timeline.map((e) => ({
      worker: e.worker,
      pid: e.pid,
      event: e.event,
      t: e.t,
      at: e.at
    }))
  };
}

export function pngInfo(file) {
  if (!fs.existsSync(file)) return { exists: false };
  const buf = fs.readFileSync(file);
  const isPng = buf.length > 8 && buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47;
  return {
    exists: true,
    bytes: buf.length,
    isPng,
    sha256: crypto.createHash('sha256').update(buf).digest('hex')
  };
}

export function check(checks, name, pass, detail) {
  checks.push({ name, pass: Boolean(pass), detail });
  return Boolean(pass);
}

export function summarizeCase(c) {
  const assertions = Array.isArray(c.assertions) ? c.assertions : [];
  const passedAssertions = assertions.filter((a) => a && (a.pass === true || a.status === 'PASS')).length;
  return {
    caseId: c.caseId,
    ac: c.ac,
    status: c.status,
    skipped: c.skipped === true || c.status === 'SKIPPED',
    assertions: assertions.length,
    passedAssertions,
    failedAssertions: assertions.length - passedAssertions,
    durationMs: c.durationMs,
    errorMessage: c.errorMessage || null,
    screenshots: (c.screenshots || []).map((s) => ({
      path: s.path,
      bytes: s.bytes,
      sha256: s.sha256
    })),
    storageFinal: c.storageFinal,
    networkLogs: (c.networkLogs || []).map((n) => ({
      url: n.url,
      method: n.method,
      matched: n.matched,
      passthrough: n.passthrough,
      statusCode: n.statusCode,
      durationMs: n.durationMs
    })),
    mockMissRejections: c.mockMissRejections || [],
    unhandledRejections: c.unhandledRejections || []
  };
}

export function summarizeRun(run) {
  return {
    workerId: run.workerId,
    pid: run.pid,
    exitCode: run.exitCode,
    startedAt: run.startedAt,
    endedAt: run.endedAt,
    durationMs: run.durationMs,
    runId: run.manifest?.runId || null,
    gate: run.gate,
    gateRecheckExitCode: run.gateRecheck?.exitCode ?? null,
    artifactBefore: run.artifactBefore,
    artifactAfter: run.artifactAfter,
    timeline: timelineWindow(run.timeline),
    resultsCount: (run.results || []).length,
    cases: (run.results || []).map(summarizeCase),
    stdoutTail: run.stdoutTail,
    stderrTail: run.stderrTail
  };
}

export async function copyScreenshot(run, fragment, destDir, destName) {
  let shot = null;
  for (const c of run.results || []) {
    const found = (c.screenshots || []).find((s) => String(s.path).includes(fragment));
    if (found) {
      shot = found;
      break;
    }
  }
  if (!shot) return { copied: false, reason: 'screenshot not found: ' + fragment };
  const src = path.join(run.runDir, shot.path);
  const dest = path.join(destDir, destName);
  await fsp.mkdir(destDir, { recursive: true });
  await fsp.copyFile(src, dest);
  const info = pngInfo(dest);
  return { copied: true, source: shot.path, dest, ...info };
}

export function resultsText(results) {
  return JSON.stringify(results);
}

export function deepEqual(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}
