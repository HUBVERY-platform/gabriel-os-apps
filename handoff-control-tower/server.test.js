const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const { createServer, computeMetrics } = require('./server.js');

test('posts, fetches, and exports events CSV', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gabriel-'));
  const srv = createServer({ dataFile: path.join(dir, 'events.json') });
  await new Promise(r => srv.listen(0, '127.0.0.1', r));
  const url = `http://127.0.0.1:${srv.address().port}`;
  try {
    const res = await fetch(`${url}/api/events`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ workflowId: 'WF-9', stage: 'handoff_completed', latencySec: 80 })
    });
    assert.equal(res.status, 201);
    const body = await (await fetch(`${url}/api/events`)).json();
    assert.equal(body.events.length, 3);
    assert.ok(body.metrics.firstAttemptRatePct > 0);
    const csvRes = await fetch(`${url}/api/events.csv`);
    assert.equal(csvRes.status, 200);
    const csvText = await csvRes.text();
    assert.ok(csvText.includes('workflowId,stage,exceptionType'));
    assert.ok(csvText.includes('WF-9'));
  } finally {
    await new Promise(r => srv.close(r));
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('webhook normalizes partner payload, flags SLA alert, and enforces HMAC when configured', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gabriel-wh-'));
  const secret = 'test-hmac-secret';
  const srv = createServer({ dataFile: path.join(dir, 'events.json'), slaLimit: 150, webhookSecret: secret });
  await new Promise(r => srv.listen(0, '127.0.0.1', r));
  const url = `http://127.0.0.1:${srv.address().port}`;
  const rawPayload = JSON.stringify({ partner: 'oem-corridor-a', workflow_id: 'WF-WH-1', status: 'fallback', reason: 'dock_busy', latency_sec: 195 });
  try {
    const badRes = await fetch(`${url}/api/webhooks/handoff`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Signature-256': 'sha256=deadbeef' },
      body: rawPayload
    });
    assert.equal(badRes.status, 401);

    const sig = crypto.createHmac('sha256', secret).update(rawPayload).digest('hex');
    const res = await fetch(`${url}/api/webhooks/handoff`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Signature-256': `sha256=${sig}` },
      body: rawPayload
    });
    assert.equal(res.status, 201);
    const body = await res.json();
    assert.equal(body.accepted, true);
    assert.equal(body.slaAlert, true);
    assert.equal(body.event.stage, 'ground_fallback');
    assert.equal(body.event.source, 'oem-corridor-a');
  } finally {
    await new Promise(r => srv.close(r));
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('empty metrics', () => {
  assert.equal(computeMetrics([]).totalEvents, 0);
});
