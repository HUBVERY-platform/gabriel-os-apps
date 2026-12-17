const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const ALLOWED_STAGES = new Set(['handoff_completed', 'exception', 'ground_fallback']);
const SLA_MAX_LATENCY_SEC = Number(process.env.SLA_MAX_LATENCY_SEC || 180);
const WEBHOOK_MAX_SKEW_SEC = Number(process.env.WEBHOOK_MAX_SKEW_SEC || 300);
const DEFAULTS = [
  { id: 'EVT-1', workflowId: 'WF-001', orderId: null, orgId: 'hubvery', corridorId: 'default-corridor', assetClass: 'hybrid_cell', ruleVersion: 'rules-v1.0.0', idempotencyKey: null, stage: 'handoff_completed', exceptionType: null, latencySec: 142, source: 'manual', ts: '2026-12-16T00:00:00.000Z' },
  { id: 'EVT-2', workflowId: 'WF-002', orderId: null, orgId: 'hubvery', corridorId: 'default-corridor', assetClass: 'hybrid_cell', ruleVersion: 'rules-v1.0.0', idempotencyKey: null, stage: 'ground_fallback', exceptionType: 'payload_or_site_gate', latencySec: 210, source: 'manual', ts: '2026-12-16T00:05:00.000Z' }
];

function loadEvents(file) {
  fs.mkdirSync(path.dirname(path.resolve(file)), { recursive: true });
  if (!fs.existsSync(file)) { saveEvents(DEFAULTS, file); return [...DEFAULTS]; }
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch (_) { return [...DEFAULTS]; }
}

function saveEvents(list, file) {
  const resolved = path.resolve(file);
  const tmp = `${resolved}.${process.pid}.${crypto.randomBytes(4).toString('hex')}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(list, null, 2), 'utf8');
  fs.renameSync(tmp, resolved);
}

function verifyHmacSignature(rawBody, signatureHeader, secret) {
  if (!secret) return true;
  if (!signatureHeader || typeof signatureHeader !== 'string') return false;
  const cleaned = signatureHeader.trim().replace(/^sha256=/i, '');
  if (!/^[0-9a-fA-F]{64}$/.test(cleaned)) return false;
  const expected = crypto.createHmac('sha256', secret).update(rawBody).digest('hex');
  const a = Buffer.from(cleaned.toLowerCase(), 'hex');
  const b = Buffer.from(expected, 'hex');
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

function parseTimestampMs(raw) {
  if (raw == null || raw === '') return null;
  if (typeof raw === 'number' && Number.isFinite(raw)) {
    return raw <= 1e11 ? raw * 1000 : raw;
  }
  const str = String(raw).trim();
  if (/^[0-9]+(\.[0-9]+)?$/.test(str)) {
    const num = Number(str);
    return num <= 1e11 ? num * 1000 : num;
  }
  const parsed = Date.parse(str);
  return Number.isNaN(parsed) ? null : parsed;
}

function validateWebhookTimestamp(payload, headerTimestamp, maxSkewSec = WEBHOOK_MAX_SKEW_SEC, nowMs = Date.now()) {
  const candidate = headerTimestamp || (payload && (payload.timestamp ?? payload.ts));
  if (candidate == null || candidate === '') {
    return { ok: true, timestampMs: nowMs };
  }
  const tsMs = parseTimestampMs(candidate);
  if (tsMs === null) {
    return { ok: false, error: 'invalid_timestamp' };
  }
  const skewSec = Math.abs(nowMs - tsMs) / 1000;
  if (skewSec > maxSkewSec) {
    return { ok: false, error: 'stale_or_future_timestamp', skewSec: Math.round(skewSec) };
  }
  return { ok: true, timestampMs: tsMs };
}

function normalizeWebhookPayload(p, headerIdempotencyKey = '') {
  const workflowId = String(p.workflow_id || p.workflowId || '').trim();
  if (!workflowId) throw new Error('workflow_id or workflowId is required');
  const rawStatus = String(p.status || p.stage || 'handoff_completed').trim();
  const stageMap = {
    completed: 'handoff_completed',
    handoff_completed: 'handoff_completed',
    exception: 'exception',
    error: 'exception',
    ground_fallback: 'ground_fallback',
    fallback: 'ground_fallback'
  };
  const stage = stageMap[rawStatus];
  if (!stage) throw new Error(`unsupported status/stage: ${rawStatus}`);
  const latencySec = Number(p.latency_sec ?? p.latencySec ?? 120);
  if (!Number.isFinite(latencySec) || latencySec <= 0 || latencySec > 86400) {
    throw new Error('invalid latency_sec');
  }
  const exceptionType = p.reason || p.exception_type || p.exceptionType || null;
  const source = String(p.partner || p.source || 'partner_webhook').trim() || 'partner_webhook';
  const orgId = String(p.org_id || p.orgId || 'hubvery').trim() || 'hubvery';
  const corridorId = String(p.corridor_id || p.corridorId || 'default-corridor').trim() || 'default-corridor';
  const orderIdRaw = p.order_id || p.orderId || null;
  const assetClass = String(p.asset_class || p.assetClass || 'hybrid_cell').trim() || 'hybrid_cell';
  const ruleVersion = String(p.rule_version || p.ruleVersion || 'rules-v1.0.0').trim() || 'rules-v1.0.0';
  const idemRaw = headerIdempotencyKey || p.idempotency_key || p.idempotencyKey || null;
  const idempotencyKey = idemRaw ? String(idemRaw).trim() : null;
  return {
    workflowId,
    orderId: orderIdRaw ? String(orderIdRaw).trim() : null,
    orgId,
    corridorId,
    assetClass,
    ruleVersion,
    idempotencyKey,
    stage,
    exceptionType: exceptionType ? String(exceptionType).trim() : null,
    latencySec: Math.round(latencySec),
    source
  };
}

function filterEvents(list, searchParams) {
  const st = (searchParams.get('stage') || '').trim();
  const corridor = (searchParams.get('corridor_id') || searchParams.get('corridorId') || '').trim();
  const asset = (searchParams.get('asset_class') || searchParams.get('assetClass') || '').trim();
  return list.filter(e => {
    if (st && ALLOWED_STAGES.has(st) && e.stage !== st) return false;
    if (corridor && corridor !== 'all' && e.corridorId !== corridor) return false;
    if (asset && asset !== 'all' && e.assetClass !== asset) return false;
    return true;
  });
}

function computeMetrics(list, slaLimit = SLA_MAX_LATENCY_SEC) {
  const total = list.length;
  const completed = list.filter(e => e.stage === 'handoff_completed').length;
  const exceptions = list.filter(e => e.stage === 'exception' || e.stage === 'ground_fallback').length;
  const slaBreaches = list.filter(e => e.stage !== 'handoff_completed' || Number(e.latencySec) > slaLimit).length;
  const lat = list.map(e => Number(e.latencySec)).filter(n => Number.isFinite(n) && n > 0).sort((a, b) => a - b);
  return {
    totalEvents: total,
    completedHandoffs: completed,
    exceptionsAndFallbacks: exceptions,
    slaBreaches,
    slaMaxLatencySec: slaLimit,
    firstAttemptRatePct: total ? Number(((completed / total) * 100).toFixed(1)) : 0,
    avgLatencySec: lat.length ? Math.round(lat.reduce((a, b) => a + b, 0) / lat.length) : 0,
    p50LatencySec: lat.length ? lat[Math.floor((lat.length - 1) * 0.5)] : 0
  };
}

function csvCell(val) {
  const s = val == null ? '' : String(val);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function renderEventsCsv(list) {
  const cols = ['id', 'orgId', 'corridorId', 'workflowId', 'orderId', 'assetClass', 'ruleVersion', 'idempotencyKey', 'stage', 'exceptionType', 'latencySec', 'source', 'ts'];
  const lines = [cols.join(',')];
  for (const ev of list) {
    lines.push(cols.map(c => csvCell(ev[c])).join(','));
  }
  return `${lines.join('\n')}\n`;
}

function createServer({ dataFile, htmlFile, slaLimit = SLA_MAX_LATENCY_SEC, webhookSecret = process.env.WEBHOOK_HMAC_SECRET || '', maxSkewSec = WEBHOOK_MAX_SKEW_SEC } = {}) {
  const file = dataFile || process.env.DATA_FILE || path.join(__dirname, 'events.json');
  const html = htmlFile || path.join(__dirname, 'index.html');
  return http.createServer((req, res) => {
    const url = new URL(req.url, 'http://localhost');
    if (req.method === 'GET' && url.pathname === '/api/health') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({ status: 'ok', slaMaxLatencySec: slaLimit, webhookMaxSkewSec: maxSkewSec, hmacEnabled: Boolean(webhookSecret) }));
    }
    if (req.method === 'GET' && url.pathname === '/api/events') {
      const all = loadEvents(file);
      const events = filterEvents(all, url.searchParams);
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({ events, metrics: computeMetrics(all, slaLimit) }));
    }
    if (req.method === 'GET' && url.pathname === '/api/events.csv') {
      const all = loadEvents(file);
      const events = filterEvents(all, url.searchParams);
      const csvBody = renderEventsCsv(events);
      res.writeHead(200, {
        'Content-Type': 'text/csv; charset=utf-8',
        'Content-Disposition': 'attachment; filename="gabriel-handoff-events.csv"'
      });
      return res.end(csvBody);
    }
    if (req.method === 'POST' && url.pathname === '/api/events') {
      let body = '';
      req.on('data', c => { body += c; });
      req.on('end', () => {
        try {
          const p = JSON.parse(body || '{}');
          const wf = String(p.workflowId || '').trim();
          const st = String(p.stage || 'handoff_completed').trim();
          const lat = Number(p.latencySec ?? 120);
          if (!wf) throw new Error('workflowId is required');
          if (!ALLOWED_STAGES.has(st)) throw new Error('invalid stage');
          if (!Number.isFinite(lat) || lat <= 0 || lat > 86400) throw new Error('invalid latencySec');
          const events = loadEvents(file);
          const entry = {
            id: `EVT-${events.length + 1}`,
            workflowId: wf,
            orderId: p.orderId ? String(p.orderId).trim() : null,
            orgId: p.orgId ? String(p.orgId).trim() : 'hubvery',
            corridorId: p.corridorId ? String(p.corridorId).trim() : 'default-corridor',
            assetClass: p.assetClass ? String(p.assetClass).trim() : 'hybrid_cell',
            ruleVersion: p.ruleVersion ? String(p.ruleVersion).trim() : 'rules-v1.0.0',
            idempotencyKey: null,
            stage: st,
            exceptionType: p.exceptionType ? String(p.exceptionType).trim() : null,
            latencySec: Math.round(lat),
            source: p.source ? String(p.source).trim() : 'manual',
            ts: new Date().toISOString()
          };
          events.unshift(entry);
          saveEvents(events, file);
          res.writeHead(201, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ event: entry, events, metrics: computeMetrics(events, slaLimit) }));
        } catch (e) {
          res.writeHead(400, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error: e.message }));
        }
      });
      return;
    }
    if (req.method === 'POST' && url.pathname === '/api/webhooks/handoff') {
      let body = '';
      req.on('data', c => { body += c; });
      req.on('end', () => {
        const sig = req.headers['x-signature-256'] || req.headers['x-hub-signature-256'];
        if (!verifyHmacSignature(body, sig, webhookSecret)) {
          res.writeHead(401, { 'Content-Type': 'application/json' });
          return res.end(JSON.stringify({ accepted: false, error: 'invalid_signature' }));
        }
        let parsedPayload;
        try {
          parsedPayload = JSON.parse(body || '{}');
        } catch (e) {
          res.writeHead(400, { 'Content-Type': 'application/json' });
          return res.end(JSON.stringify({ accepted: false, error: e.message }));
        }
        const hdrTs = String(req.headers['x-timestamp'] || '').trim();
        const tsCheck = validateWebhookTimestamp(parsedPayload, hdrTs, maxSkewSec);
        if (!tsCheck.ok) {
          res.writeHead(401, { 'Content-Type': 'application/json' });
          return res.end(JSON.stringify({ accepted: false, error: tsCheck.error, skewSec: tsCheck.skewSec }));
        }
        try {
          const hdrIdem = String(req.headers['x-idempotency-key'] || '').trim();
          const norm = normalizeWebhookPayload(parsedPayload, hdrIdem);
          const events = loadEvents(file);
          if (norm.idempotencyKey) {
            const existing = events.find(e => e.idempotencyKey === norm.idempotencyKey);
            if (existing) {
              const slaAlert = existing.stage !== 'handoff_completed' || existing.latencySec > slaLimit;
              res.writeHead(200, { 'Content-Type': 'application/json' });
              return res.end(JSON.stringify({ accepted: true, deduplicated: true, slaAlert, event: existing, metrics: computeMetrics(events, slaLimit) }));
            }
          }
          const entry = { id: `EVT-${events.length + 1}`, ...norm, ts: new Date().toISOString() };
          events.unshift(entry);
          saveEvents(events, file);
          const slaAlert = entry.stage !== 'handoff_completed' || entry.latencySec > slaLimit;
          res.writeHead(201, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ accepted: true, deduplicated: false, slaAlert, event: entry, metrics: computeMetrics(events, slaLimit) }));
        } catch (e) {
          res.writeHead(400, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ accepted: false, error: e.message }));
        }
      });
      return;
    }
    if (req.method === 'GET' && (url.pathname === '/' || url.pathname === '/index.html')) {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
      return res.end(fs.readFileSync(html, 'utf8'));
    }
    res.writeHead(404, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ error: 'not_found' }));
  });
}

if (require.main === module) {
  const port = Number(process.env.PORT || 8080);
  createServer().listen(port, () => console.log(`Control Tower on http://localhost:${port}`));
}

module.exports = { createServer, computeMetrics, normalizeWebhookPayload, verifyHmacSignature, validateWebhookTimestamp, renderEventsCsv, filterEvents };
