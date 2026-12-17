const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('path');
const crypto = require('node:crypto');
const { createServer, computeMetrics } = require('./server.js');

test('posts, fetches, filters by corridor/asset, and exports events CSV', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gabriel-'));
  const srv = createServer({ dataFile: path.join(dir, 'events.json') });
  await new Promise(r => srv.listen(0, '127.0.0.1', r));
  const url = `http://127.0.0.1:${srv.address().port}`;
  try {
    const res = await fetch(`${url}/api/events`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ workflowId: 'WF-9', corridorId: 'corridor-jax-1', assetClass: 'autonomous_drone', stage: 'handoff_completed', latencySec: 80 })
    });
    assert.equal(res.status, 201);
    const filtered = await (await fetch(`${url}/api/events?corridor_id=corridor-jax-1&asset_class=autonomous_drone`)).json();
    assert.equal(filtered.events.length, 1);
    assert.equal(filtered.events[0].workflowId, 'WF-9');
    const csvRes = await fetch(`${url}/api/events.csv?corridor_id=corridor-jax-1`);
    assert.equal(csvRes.status, 200);
    const csvText = await csvRes.text();
    assert.ok(csvText.includes('corridor-jax-1'));
    assert.ok(csvText.includes('WF-9'));
  } finally {
    await new Promise(r => srv.close(r));
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('webhook enforces HMAC, replay window, and deduplicates idempotency keys', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gabriel-wh-'));
  const secret = 'test-hmac-secret';
  const srv = createServer({ dataFile: path.join(dir, 'events.json'), slaLimit: 150, webhookSecret: secret, maxSkewSec: 120 });
  await new Promise(r => srv.listen(0, '127.0.0.1', r));
  const url = `http://127.0.0.1:${srv.address().port}`;
  const staleTs = new Date(Date.now() - 10 * 60 * 1000).toISOString();
  const stalePayload = JSON.stringify({ org_id: 'hubvery', corridor_id: 'corridor-west-1', asset_class: 'autonomous_drone', partner: 'oem-corridor-a', workflow_id: 'WF-WH-STALE', timestamp: staleTs, status: 'fallback', reason: 'dock_busy', latency_sec: 195 });
  const freshTs = new Date().toISOString();
  const freshPayload = JSON.stringify({ org_id: 'hubvery', corridor_id: 'corridor-west-1', asset_class: 'autonomous_drone', partner: 'oem-corridor-a', workflow_id: 'WF-WH-1', idempotency_key: 'IDEM-WF-WH-1', timestamp: freshTs, status: 'fallback', reason: 'dock_busy', latency_sec: 195 });
  try {
    const badRes = await fetch(`${url}/api/webhooks/handoff`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Signature-256': 'sha256=deadbeef' },
      body: freshPayload
    });
    assert.equal(badRes.status, 401);

    const staleSig = crypto.createHmac('sha256', secret).update(stalePayload).digest('hex');
    const staleRes = await fetch(`${url}/api/webhooks/handoff`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Signature-256': `sha256=${staleSig}` },
      body: stalePayload
    });
    assert.equal(staleRes.status, 401);
    const staleBody = await staleRes.json();
    assert.equal(staleBody.error, 'stale_or_future_timestamp');

    const sig = crypto.createHmac('sha256', secret).update(freshPayload).digest('hex');
    const res = await fetch(`${url}/api/webhooks/handoff`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Signature-256': `sha256=${sig}` },
      body: freshPayload
    });
    assert.equal(res.status, 201);
    const body = await res.json();
    assert.equal(body.accepted, true);
    assert.equal(body.deduplicated, false);
    assert.equal(body.slaAlert, true);

    const dupRes = await fetch(`${url}/api/webhooks/handoff`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Signature-256': `sha256=${sig}` },
      body: freshPayload
    });
    assert.equal(dupRes.status, 200);
    const dupBody = await dupRes.json();
    assert.equal(dupBody.deduplicated, true);
    assert.equal(dupBody.metrics.totalEvents, 3);
  } finally {
    await new Promise(r => srv.close(r));
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('empty metrics', () => {
  assert.equal(computeMetrics([]).totalEvents, 0);
});
