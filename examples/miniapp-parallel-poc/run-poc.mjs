import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const ORCH = path.join(ROOT, 'orchestrator.mjs');

function run(args) {
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [ORCH, ...args], { cwd: ROOT, stdio: 'inherit', windowsHide: true });
    child.on('close', (code) => resolve(code ?? -1));
  });
}

const clean = process.argv.includes('--clean');
if (clean) {
  for (const dir of ['workers', 'results']) {
    fs.rmSync(path.join(ROOT, dir), { recursive: true, force: true });
  }
  console.log('cleaned workers/ and results/');
  process.exit(0);
}

const happyCode = await run(['--scenario', 'happy']);
const failureCode = await run(['--scenario', 'failure']);
let failureSummary = null;
try {
  failureSummary = JSON.parse(fs.readFileSync(path.join(ROOT, 'results', 'failure-summary.json'), 'utf8'));
} catch {
  failureSummary = null;
}
const failureExpected = failureCode === 1 && failureSummary?.pocExpectationsMet === true && failureSummary?.aggregateGate?.ok === false;
const ok = happyCode === 0 && failureExpected;
console.log(JSON.stringify({
  pocOk: ok,
  happyExitCode: happyCode,
  failureExitCode: failureCode,
  failureAggregateGateOk: failureSummary?.aggregateGate?.ok ?? null,
  failureExpectationsMet: failureSummary?.pocExpectationsMet ?? null,
  note: 'failure scenario intentionally exits 1 because the aggregate gate is non-zero; pocOk=true means both scenarios behaved as expected.'
}, null, 2));
process.exit(ok ? 0 : 1);
