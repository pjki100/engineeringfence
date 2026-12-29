import fs from 'node:fs';

export function createTimeline(worker) {
  const file = process.env.POC_TIMELINE_FILE || '';
  const pid = process.pid;
  function mark(event, extra = {}) {
    if (!file) return;
    const now = Date.now();
    const rec = { worker, pid, event, t: now, at: new Date(now).toISOString(), ...extra };
    try {
      fs.appendFileSync(file, JSON.stringify(rec) + '\n');
    } catch {
      // timeline is best-effort evidence only
    }
  }
  return { mark, pid, worker };
}
