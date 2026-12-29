import fs from 'node:fs';
import fsp from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildUniApp, sha256Tree } from './lib/common.mjs';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const appDir = path.join(ROOT, 'uni-app');
const resultsDir = path.join(ROOT, 'results');
const logFile = path.join(resultsDir, 'build-uni.log');
const summaryPath = path.join(resultsDir, 'build-uni-summary.json');

await fsp.mkdir(resultsDir, { recursive: true });
if (!fs.existsSync(path.join(appDir, 'node_modules', '@vue', 'cli-service'))) {
  console.error('uni-app/node_modules missing. Run: cd uni-app && npm ci --ignore-scripts --legacy-peer-deps --no-audit --no-fund');
  process.exit(2);
}

const build = await buildUniApp({ appDir, logFile });
const distHash = await sha256Tree(build.distDir);
const summary = {
  scenario: 'build-uni',
  generatedAt: new Date().toISOString(),
  node: process.version,
  platform: process.platform + ' ' + process.arch,
  pid: build.pid,
  exitCode: build.exitCode,
  durationMs: build.durationMs,
  distDir: build.distDir,
  distHash,
  ok: build.exitCode === 0 && distHash.files === 16
};
await fsp.writeFile(summaryPath, JSON.stringify(summary, null, 2), 'utf8');
console.log(JSON.stringify({ ...summary, summary: summaryPath }, null, 2));
process.exit(summary.ok ? 0 : 1);
