import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { buildChildEnv, readJson } from './lib/common.mjs';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const RESULTS_DIR = path.join(ROOT, 'results');
const LOGS_DIR = path.join(RESULTS_DIR, 'logs');

function runScript({ name, script, args = [], expectedExit, validate }) {
  return new Promise((resolve) => {
    const env = buildChildEnv(
      process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH
        ? { PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH }
        : {}
    );
    const startedAt = Date.now();
    const child = spawn(process.execPath, [path.join(ROOT, script), ...args], {
      cwd: ROOT,
      env,
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true
    });
    let stdout = '';
    let stderr = '';
    child.stdout.on('data', (d) => { stdout += d.toString(); });
    child.stderr.on('data', (d) => { stderr += d.toString(); });
    child.on('error', (err) => { stderr += String(err); });
    child.on('close', async (code) => {
      const endedAt = Date.now();
      const exitCode = code ?? -1;
      const logFile = path.join(LOGS_DIR, `${name}.log`);
      await fsp.mkdir(LOGS_DIR, { recursive: true });
      await fsp.writeFile(
        logFile,
        `# ${name} ${new Date(startedAt).toISOString()} exit=${exitCode} expected=${expectedExit}\n--- stdout ---\n${stdout}\n--- stderr ---\n${stderr}`,
        'utf8'
      );
      let validation;
      try {
        validation = validate();
      } catch (err) {
        validation = { pass: false, detail: 'validation error: ' + (err?.message || String(err)) };
      }
      const pass = exitCode === expectedExit && validation.pass === true;
      resolve({
        name,
        script,
        args,
        expectedExit,
        exitCode,
        pass,
        durationMs: endedAt - startedAt,
        logFile,
        validation
      });
    });
  });
}

const steps = [
  {
    name: 'build-uni',
    script: 'build-uni.mjs',
    expectedExit: 0,
    validate: () => {
      const s = readJson(path.join(RESULTS_DIR, 'build-uni-summary.json'));
      return {
        pass: s.ok === true && s.exitCode === 0 && s.distHash?.files === 16,
        detail: { ok: s.ok, distHash: s.distHash, durationMs: s.durationMs }
      };
    }
  },
  {
    name: 'native-poc',
    script: 'run-poc.mjs',
    expectedExit: 0,
    validate: () => {
      const happy = readJson(path.join(RESULTS_DIR, 'happy-summary.json'));
      const failure = readJson(path.join(RESULTS_DIR, 'failure-summary.json'));
      const pass = happy.ok === true
        && Array.isArray(happy.rounds) && happy.rounds.length === 2
        && failure.pocExpectationsMet === true
        && failure.aggregateGate?.ok === false;
      return {
        pass,
        detail: {
          happyOk: happy.ok,
          happyRounds: happy.rounds?.length,
          failurePocExpectationsMet: failure.pocExpectationsMet,
          failureAggregateGateOk: failure.aggregateGate?.ok
        }
      };
    }
  },
  {
    name: 'uni-app-merged',
    script: 'verify-uni-app.mjs',
    expectedExit: 0,
    validate: () => {
      const s = readJson(path.join(RESULTS_DIR, 'uni-app-summary.json'));
      const allCases = [...(s.cases?.list || []), ...(s.cases?.detail || [])];
      const pass = s.ok === true
        && s.cases?.list?.length === 2
        && s.cases?.detail?.length === 2
        && allCases.every((c) => c.status === 'PASS' && !c.skipped && c.failedAssertions === 0)
        && s.workers?.list?.gate?.summary?.skippedCases === 0
        && s.workers?.detail?.gate?.summary?.skippedCases === 0;
      return {
        pass,
        detail: {
          ok: s.ok,
          listCases: (s.cases?.list || []).map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions })),
          detailCases: (s.cases?.detail || []).map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions })),
          overlap: s.overlap
        }
      };
    }
  },
  {
    name: 'uni-app-negative-detail',
    script: 'verify-uni-app.mjs',
    args: ['--negative', '--break', 'detail'],
    expectedExit: 1,
    validate: () => {
      const s = readJson(path.join(RESULTS_DIR, 'uni-app-negative-detail-summary.json'));
      return {
        pass: s.pocExpectationsMet === true && s.aggregateGate?.ok === false,
        detail: {
          pocExpectationsMet: s.pocExpectationsMet,
          aggregateGate: s.aggregateGate,
          brokenCases: (s.cases?.detail || []).map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions, failedAssertions: c.failedAssertions })),
          healthyCases: (s.cases?.list || []).map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions }))
        }
      };
    }
  },
  {
    name: 'uni-app-negative-list',
    script: 'verify-uni-app.mjs',
    args: ['--negative', '--break', 'list'],
    expectedExit: 1,
    validate: () => {
      const s = readJson(path.join(RESULTS_DIR, 'uni-app-negative-list-summary.json'));
      return {
        pass: s.pocExpectationsMet === true && s.aggregateGate?.ok === false,
        detail: {
          pocExpectationsMet: s.pocExpectationsMet,
          aggregateGate: s.aggregateGate,
          brokenCases: (s.cases?.list || []).map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions, failedAssertions: c.failedAssertions })),
          healthyCases: (s.cases?.detail || []).map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions }))
        }
      };
    }
  },
  {
    name: 'parallel-replay',
    script: 'parallel-replay.mjs',
    expectedExit: 0,
    validate: () => {
      const s = readJson(path.join(RESULTS_DIR, 'parallel-replay-summary.json'));
      const pass = s.ok === true
        && s.workers?.listDev?.cases?.length === 2
        && s.workers?.detailDev?.cases?.length === 2
        && [...s.workers.listDev.cases, ...s.workers.detailDev.cases].every((c) => c.status === 'PASS' && !c.skipped && c.failedAssertions === 0);
      return {
        pass,
        detail: {
          ok: s.ok,
          overlap: s.overlap,
          listDevCases: (s.workers?.listDev?.cases || []).map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions })),
          detailDevCases: (s.workers?.detailDev?.cases || []).map((c) => ({ caseId: c.caseId, status: c.status, assertions: c.assertions }))
        }
      };
    }
  }
];

const results = [];
for (const step of steps) {
  const result = await runScript(step);
  results.push(result);
  console.log(JSON.stringify({
    step: result.name,
    pass: result.pass,
    exitCode: result.exitCode,
    expectedExit: result.expectedExit,
    durationMs: result.durationMs,
    validation: result.validation
  }));
  if (!result.pass) {
    const log = fs.existsSync(result.logFile) ? fs.readFileSync(result.logFile, 'utf8') : '';
    console.error(`--- ${result.name} failed; log tail ---\n${log.slice(-2500)}`);
  }
}

const summary = {
  scenario: 'run-all',
  generatedAt: new Date().toISOString(),
  node: process.version,
  platform: process.platform + ' ' + process.arch,
  ok: results.every((r) => r.pass),
  steps: results
};
await fsp.mkdir(RESULTS_DIR, { recursive: true });
const summaryPath = path.join(RESULTS_DIR, 'run-all-summary.json');
await fsp.writeFile(summaryPath, JSON.stringify(summary, null, 2), 'utf8');
console.log(JSON.stringify({
  scenario: 'run-all',
  ok: summary.ok,
  failedSteps: results.filter((r) => !r.pass).map((r) => r.name),
  steps: results.map((r) => ({ name: r.name, pass: r.pass, exitCode: r.exitCode, expectedExit: r.expectedExit, durationMs: r.durationMs })),
  summary: summaryPath
}, null, 2));
process.exit(summary.ok ? 0 : 1);
