const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { createServer, computeMetrics } = require('./server.js');

test('posts and fetches events', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gabriel-'));
  const srv = createServer({ dataFile: path.join(dir, 'events.json') });
  await new Promise(r => srv.listen(0, '127.0.0.1', r));
  const url = `http://127.0.0.1:${srv.address().port}`;
  try {
    const res = await fetch(`${url}/api/events`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ workflowId: 'WF-9', stage: 'handoff_completed', latencySec: 80 }) });
    assert.equal(res.status, 201);
    const body = await (await fetch(`${url}/api/events`)).json();
    assert.equal(body.events.length, 3);
    assert.ok(body.metrics.firstAttemptRatePct > 0);
  } finally {
    await new Promise(r => srv.close(r));
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('empty metrics', () => {
  assert.equal(computeMetrics([]).totalEvents, 0);
});
