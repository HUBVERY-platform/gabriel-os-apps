const http = require('http');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const ALLOWED_STAGES = new Set(['handoff_completed', 'exception', 'ground_fallback']);
const DEFAULTS = [
  { id: 'EVT-1', workflowId: 'WF-001', stage: 'handoff_completed', exceptionType: null, latencySec: 142, ts: '2026-12-16T00:00:00.000Z' },
  { id: 'EVT-2', workflowId: 'WF-002', stage: 'ground_fallback', exceptionType: 'payload_or_site_gate', latencySec: 210, ts: '2026-12-16T00:05:00.000Z' }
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

function computeMetrics(list) {
  const total = list.length;
  const completed = list.filter(e => e.stage === 'handoff_completed').length;
  const exceptions = list.filter(e => e.stage === 'exception' || e.stage === 'ground_fallback').length;
  const lat = list.map(e => Number(e.latencySec)).filter(n => Number.isFinite(n) && n > 0).sort((a, b) => a - b);
  return {
    totalEvents: total,
    completedHandoffs: completed,
    exceptionsAndFallbacks: exceptions,
    firstAttemptRatePct: total ? Number(((completed / total) * 100).toFixed(1)) : 0,
    avgLatencySec: lat.length ? Math.round(lat.reduce((a, b) => a + b, 0) / lat.length) : 0,
    p50LatencySec: lat.length ? lat[Math.floor((lat.length - 1) * 0.5)] : 0
  };
}

function createServer({ dataFile, htmlFile } = {}) {
  const file = dataFile || process.env.DATA_FILE || path.join(__dirname, 'events.json');
  const html = htmlFile || path.join(__dirname, 'index.html');
  return http.createServer((req, res) => {
    const url = new URL(req.url, 'http://localhost');
    if (req.method === 'GET' && url.pathname === '/api/health') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({ status: 'ok' }));
    }
    if (req.method === 'GET' && url.pathname === '/api/events') {
      const all = loadEvents(file);
      const st = url.searchParams.get('stage');
      const events = st && ALLOWED_STAGES.has(st) ? all.filter(e => e.stage === st) : all;
      res.writeHead(200, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({ events, metrics: computeMetrics(all) }));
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
          const entry = { id: `EVT-${events.length + 1}`, workflowId: wf, stage: st, exceptionType: p.exceptionType ? String(p.exceptionType).trim() : null, latencySec: Math.round(lat), ts: new Date().toISOString() };
          events.unshift(entry);
          saveEvents(events, file);
          res.writeHead(201, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ event: entry, events, metrics: computeMetrics(events) }));
        } catch (e) {
          res.writeHead(400, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error: e.message }));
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

module.exports = { createServer, computeMetrics };
