import csv, io, json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from screener import Order, OrderItem, evaluate_order

PORT = int(os.environ.get("PORT", "8002"))
DEFAULT_RULE_VERSION = os.environ.get("RULE_VERSION", "rules-v1.0.0")
DEFAULT_MAX_PAYLOAD_KG = float(os.environ.get("MAX_PAYLOAD_KG", "5.0"))
DEFAULT_MAX_VOLUME_LITERS = float(os.environ.get("MAX_VOLUME_LITERS", "18.0"))

DEFAULT_CORRIDOR_PROFILES = {
    "default-corridor": {"max_payload_kg": DEFAULT_MAX_PAYLOAD_KG, "max_volume_liters": DEFAULT_MAX_VOLUME_LITERS, "asset_class": "hybrid_cell"},
    "corridor-jax-1": {"max_payload_kg": 5.0, "max_volume_liters": 18.0, "asset_class": "autonomous_drone"},
    "corridor-jax-2": {"max_payload_kg": 4.5, "max_volume_liters": 15.0, "asset_class": "autonomous_drone"},
    "corridor-sav-1": {"max_payload_kg": 8.0, "max_volume_liters": 24.0, "asset_class": "hybrid_cell"},
}

def load_corridor_profiles():
    profiles = {k: dict(v) for k, v in DEFAULT_CORRIDOR_PROFILES.items()}
    raw_json = os.environ.get("CORRIDOR_PROFILES_JSON", "").strip()
    if raw_json:
        custom = json.loads(raw_json)
        if isinstance(custom, dict):
            for cid, cfg in custom.items():
                if isinstance(cfg, dict):
                    base = profiles.get(cid, {"max_payload_kg": DEFAULT_MAX_PAYLOAD_KG, "max_volume_liters": DEFAULT_MAX_VOLUME_LITERS, "asset_class": "hybrid_cell"})
                    profiles[cid] = {
                        "max_payload_kg": float(cfg.get("max_payload_kg", base["max_payload_kg"])),
                        "max_volume_liters": float(cfg.get("max_volume_liters", base["max_volume_liters"])),
                        "asset_class": str(cfg.get("asset_class", base["asset_class"])),
                    }
    return profiles

def resolve_corridor_limits(corridor_id="default-corridor", max_payload_kg=None, max_volume_liters=None, asset_class=None):
    cid = (corridor_id or "default-corridor").strip() or "default-corridor"
    profiles = load_corridor_profiles()
    prof = profiles.get(cid, {"max_payload_kg": DEFAULT_MAX_PAYLOAD_KG, "max_volume_liters": DEFAULT_MAX_VOLUME_LITERS, "asset_class": "hybrid_cell"})
    mw = float(max_payload_kg) if max_payload_kg is not None and max_payload_kg != "" else float(prof["max_payload_kg"])
    mv = float(max_volume_liters) if max_volume_liters is not None and max_volume_liters != "" else float(prof["max_volume_liters"])
    ac = str(asset_class).strip() if asset_class else str(prof["asset_class"])
    return mw, mv, ac

def _flag(val, default=False):
    if val is None or val == "":
        return default
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes")

def parse_order(d, default_id="ORD-UNKNOWN"):
    items = [
        OrderItem(
            str(i.get("sku", "")),
            str(i.get("category", "ambient")),
            float(i.get("weight_kg", 0.0) or 0.0),
            float(i.get("volume_liters", 0.0) or 0.0),
            _flag(i.get("temp_validated", False)),
            _flag(i.get("hazmat_approved", False)),
        )
        for i in d.get("items", [])
    ]
    return Order(str(d.get("order_id", default_id)), items, _flag(d.get("urgent_small_basket", False)))

def enrich_decision(decision_dict, org_id="hubvery", corridor_id="default-corridor", asset_class="hybrid_cell", rule_version=DEFAULT_RULE_VERSION):
    out = dict(decision_dict)
    out["org_id"] = org_id or "hubvery"
    out["corridor_id"] = corridor_id or "default-corridor"
    out["asset_class"] = asset_class or "hybrid_cell"
    out["rule_version"] = rule_version or DEFAULT_RULE_VERSION
    return out

def evaluate_csv_text(csv_text, max_payload_kg=None, max_volume_liters=None, org_id="hubvery", corridor_id="default-corridor", asset_class=None, rule_version=DEFAULT_RULE_VERSION):
    reader = csv.DictReader(io.StringIO(csv_text or ""))
    grouped = {}
    order_seq = []
    for idx, row in enumerate(reader, start=1):
        oid = str(row.get("order_id") or f"ORD-CSV-{idx}").strip()
        if oid not in grouped:
            urgent_raw = _flag(row.get("urgent_small_basket", False))
            row_cid = str(row.get("corridor_id") or corridor_id or "default-corridor").strip() or "default-corridor"
            row_ac = str(row.get("asset_class") or asset_class or "").strip() or None
            grouped[oid] = {
                "order_id": oid,
                "urgent_small_basket": urgent_raw,
                "org_id": str(row.get("org_id") or org_id).strip() or "hubvery",
                "corridor_id": row_cid,
                "asset_class": row_ac,
                "items": [],
            }
            order_seq.append(oid)
        grouped[oid]["items"].append(OrderItem(
            str(row.get("sku", f"SKU-{idx}")).strip(),
            str(row.get("category", "ambient")).strip(),
            float(row.get("weight_kg", 0.0) or 0.0),
            float(row.get("volume_liters", 0.0) or 0.0),
            _flag(row.get("temp_validated", False)),
            _flag(row.get("hazmat_approved", False)),
        ))
    decisions = []
    for oid in order_seq:
        g = grouped[oid]
        mw, mv, ac = resolve_corridor_limits(g["corridor_id"], max_payload_kg, max_volume_liters, g["asset_class"])
        base = evaluate_order(Order(g["order_id"], g["items"], g["urgent_small_basket"]), mw, mv).to_dict()
        decisions.append(enrich_decision(base, g["org_id"], g["corridor_id"], ac, rule_version))
    return decisions

SCREENER_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>G.A.B.R.I.E.L. OS - Eligibility Screener</title><style>*{box-sizing:border-box}body{margin:0;background:#fff;color:#000;font-family:ui-sans-serif,system-ui,sans-serif;padding:28px}.wrap{max-width:1040px;margin:0 auto}.mono{font-family:ui-monospace,monospace}.box{border:1.5px solid #000;background:#f7f7f7;padding:18px;margin:18px 0}.thresholds{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:12px}label{display:block;font-size:12.5px;font-weight:600;margin-bottom:6px}textarea,input[type=file],input[type=number],input[type=text],select{width:100%;border:1.5px solid #000;background:#fff;color:#000;padding:10px;font-family:ui-monospace,monospace;font-size:12.5px}textarea{min-height:140px}.actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:10px}button{background:#000;color:#fff;border:1.5px solid #000;padding:10px 16px;font-weight:600;cursor:pointer}button.sec{background:#fff;color:#000}table{width:100%;border-collapse:collapse;border:1.5px solid #000;margin-top:16px}th,td{padding:10px;border-bottom:1px solid #ccc;text-align:left;font-size:12.5px}th{background:#000;color:#fff;font-family:ui-monospace,monospace;font-size:11px}</style></head><body><div class="wrap"><div class="mono" style="font-size:11.5px">G.A.B.R.I.E.L. OS - ELIGIBILITY SCREENER</div><h1 style="margin:6px 0">Order Lane &amp; CSV Batch Screener</h1><div class="box"><div class="thresholds"><div><label for="corridor-id">Corridor Profile</label><select id="corridor-id"><option value="corridor-jax-1">corridor-jax-1 (5.0kg / 18L)</option><option value="corridor-jax-2">corridor-jax-2 (4.5kg / 15L)</option><option value="corridor-sav-1">corridor-sav-1 (8.0kg / 24L)</option><option value="default-corridor">default-corridor</option></select></div><div><label for="max-kg">Max Payload Override (kg)</label><input id="max-kg" type="number" step="0.5" min="0.5" placeholder="Corridor default"></div><div><label for="max-vol">Max Volume Override (L)</label><input id="max-vol" type="number" step="0.5" min="1.0" placeholder="Corridor default"></div><div><label for="rule-ver">Rule Version Tag</label><input id="rule-ver" type="text" value="rules-v1.0.0"></div></div><label for="csv-file">Upload CSV File (optional)</label><input id="csv-file" type="file" accept=".csv,text/csv"><label for="csv-input" style="margin-top:12px">Order Lines CSV</label><textarea id="csv-input">order_id,urgent_small_basket,sku,category,weight_kg,volume_liters,temp_validated,hazmat_approved
ORD-301,true,AMB-1,ambient,1.6,3.4,true,false
ORD-302,false,CLD-2,refrigerated,2.1,4.8,false,false
ORD-303,true,HAZ-9,hazmat,1.2,2.0,true,false</textarea><div class="actions"><button type="button" id="run-eval">Evaluate CSV Batch</button><button type="button" class="sec" id="download-csv">Download Results CSV</button></div></div><table><thead><tr><th>Order ID</th><th>Route Lane</th><th>Corridor / Rule</th><th>Autonomous</th><th>Weight (kg)</th><th>Volume (L)</th><th>Reasons</th></tr></thead><tbody id="results"></tbody></table></div><script>
const fileInput = document.getElementById('csv-file');
const textInput = document.getElementById('csv-input');
let latestDecisions = [];
fileInput.addEventListener('change', async () => {
  const f = fileInput.files && fileInput.files[0];
  if (f) textInput.value = await f.text();
});
function csvEscape(v) {
  const s = v == null ? '' : String(v);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}
function downloadResultsCsv() {
  const header = ['order_id','org_id','corridor_id','asset_class','rule_version','route_lane','eligible_for_autonomous','total_weight_kg','total_volume_liters','reasons'];
  const lines = [header.join(',')];
  for (const d of latestDecisions) {
    lines.push([
      csvEscape(d.order_id),
      csvEscape(d.org_id || 'hubvery'),
      csvEscape(d.corridor_id || 'default-corridor'),
      csvEscape(d.asset_class || 'hybrid_cell'),
      csvEscape(d.rule_version || 'rules-v1.0.0'),
      csvEscape(d.route_lane),
      csvEscape(d.eligible_for_autonomous),
      csvEscape(d.total_weight_kg),
      csvEscape(d.total_volume_liters),
      csvEscape((d.reasons || []).join('; '))
    ].join(','));
  }
  const blob = new Blob([lines.join('\n') + '\n'], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'gabriel-screener-decisions.csv';
  a.click();
  URL.revokeObjectURL(url);
}
async function runEval() {
  const cid = document.getElementById('corridor-id').value || 'corridor-jax-1';
  const mwRaw = document.getElementById('max-kg').value;
  const mvRaw = document.getElementById('max-vol').value;
  const rv = (document.getElementById('rule-ver').value || 'rules-v1.0.0').trim() || 'rules-v1.0.0';
  const payload = { csv: textInput.value, corridor_id: cid, rule_version: rv };
  if (mwRaw !== '') payload.max_payload_kg = Number(mwRaw);
  if (mvRaw !== '') payload.max_volume_liters = Number(mvRaw);
  const res = await fetch('/api/evaluate/csv', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const data = await res.json();
  latestDecisions = data.decisions || [];
  document.getElementById('results').innerHTML = latestDecisions.map(d => `<tr><td class="mono">${d.order_id}</td><td class="mono">${d.route_lane}</td><td class="mono">${d.corridor_id || 'default-corridor'} · ${d.rule_version || 'rules-v1.0.0'}</td><td class="mono">${d.eligible_for_autonomous}</td><td class="mono">${d.total_weight_kg}</td><td class="mono">${d.total_volume_liters}</td><td class="mono">${(d.reasons || []).join(', ')}</td></tr>`).join('');
}
document.getElementById('run-eval').addEventListener('click', runEval);
document.getElementById('download-csv').addEventListener('click', downloadResultsCsv);
runEval();
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def _json(self, code, obj):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def do_GET(self):
        if self.path == "/api/health":
            return self._json(200, {"status": "ok", "rule_version": DEFAULT_RULE_VERSION, "max_payload_kg": DEFAULT_MAX_PAYLOAD_KG, "max_volume_liters": DEFAULT_MAX_VOLUME_LITERS, "corridor_profiles": load_corridor_profiles()})
        if self.path in ("/", "/index.html"):
            raw = SCREENER_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        self._json(404, {"error": "not_found"})
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length).decode("utf-8")
        try:
            if self.path == "/api/evaluate/csv":
                csv_text = raw_body
                mw_in, mv_in = None, None
                org_id, corridor_id, asset_class, rv = "hubvery", "default-corridor", None, DEFAULT_RULE_VERSION
                if (self.headers.get("Content-Type") or "").startswith("application/json"):
                    obj = json.loads(raw_body or "{}")
                    csv_text = str(obj.get("csv", ""))
                    mw_in = obj.get("max_payload_kg")
                    mv_in = obj.get("max_volume_liters")
                    org_id = str(obj.get("org_id", "hubvery"))
                    corridor_id = str(obj.get("corridor_id", "default-corridor"))
                    asset_class = obj.get("asset_class")
                    rv = str(obj.get("rule_version", DEFAULT_RULE_VERSION))
                decisions = evaluate_csv_text(csv_text, mw_in, mv_in, org_id, corridor_id, asset_class, rv)
                return self._json(200, {"decisions": decisions, "count": len(decisions), "rule_version": rv})
            d = json.loads(raw_body or "{}")
            org_id = str(d.get("org_id", "hubvery")).strip() or "hubvery"
            corridor_id = str(d.get("corridor_id", "default-corridor")).strip() or "default-corridor"
            rv = str(d.get("rule_version", DEFAULT_RULE_VERSION)).strip() or DEFAULT_RULE_VERSION
            mw, mv, ac = resolve_corridor_limits(corridor_id, d.get("max_payload_kg"), d.get("max_volume_liters"), d.get("asset_class"))
            if self.path == "/api/evaluate":
                base = evaluate_order(parse_order(d), mw, mv).to_dict()
                return self._json(200, enrich_decision(base, org_id, corridor_id, ac, rv))
            if self.path == "/api/evaluate/batch":
                orders = d.get("orders", [])
                if not isinstance(orders, list):
                    raise ValueError("orders must be a list")
                decisions = [enrich_decision(evaluate_order(parse_order(o, f"ORD-{i+1}"), mw, mv).to_dict(), org_id, corridor_id, ac, rv) for i, o in enumerate(orders)]
                return self._json(200, {"decisions": decisions, "count": len(decisions), "rule_version": rv})
        except Exception as exc:
            return self._json(400, {"error": str(exc)})
        self._json(404, {"error": "not_found"})
    def log_message(self, *args):
        return

def create_server(port=0):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)

if __name__ == "__main__":
    print(f"Eligibility Screener API on http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
