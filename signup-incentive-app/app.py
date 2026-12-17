import csv, io, json, os, tempfile
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8001"))
DATA_FILE = os.environ.get("DATA_FILE", os.path.join(os.path.dirname(__file__), "signups.json"))
VALID_STAGES = ["signup_baseline_requested", "qualified_fit", "active_pilot", "paid_conversion"]
INCENTIVES = {
    "baseline-scorecard": {"id": "baseline-scorecard", "name": 'Free "Workflow & Cost Baseline" Scorecard', "hook": "Instant diagnostic benchmark on time, exception, and delivery cost leakage.", "gate": "Bounded workflow baseline data captured; no CapEx or consulting commitment."},
    "founding-alpha-slots": {"id": "founding-alpha-slots", "name": 'Capped "Founding Pilot / Alpha" Slots', "hook": "Bounded evaluation window on a defined workflow with clear readiness and exit gates.", "gate": "Explicit workflow scope, baseline KPIs, and time-boxed exit criteria required."},
    "starter-credits": {"id": "starter-credits", "name": "Starter Workflow / Mission Credits & Volume Rebates", "hook": "Introductory credits or step-down rates tied to real workflow/handoff milestones.", "gate": "Unlocked on completed baseline + verified production/staging handoff events."},
    "partner-launch-kit": {"id": "partner-launch-kit", "name": 'Partner-Backed "First-Site / First-Corridor" Kit', "hook": "Pre-built connector templates and readiness checklists for supported OEM/fleet/site stacks.", "gate": "Supported partner stack + defined first site/corridor boundary."},
    "rate-lock": {"id": "rate-lock", "name": "Design-Partner / Early-Adopter Rate Lock", "hook": "Preferred base/usage terms or priority onboarding for early milestone commitments.", "gate": "Tied to committed workflow volume milestones and mutual readiness checkpoints."},
}

def utc_now():
    return datetime.now(timezone.utc).isoformat()

def compute_readiness(weekly, rate, has_partner, ready_pilot, commit_milestone):
    score = 20
    if ready_pilot:
        score += 25
    if has_partner:
        score += 20
    if commit_milestone:
        score += 15
    if weekly >= 2000:
        score += 10
    if rate <= 12.0:
        score += 10
    elif rate > 20.0:
        score -= 10
    score = max(0, min(100, score))
    if score >= 75 and ready_pilot:
        tier = "ready_now"
    elif score >= 45:
        tier = "gated_prep"
    else:
        tier = "baseline_only"
    return score, tier

def load_signups(path=None):
    path = DATA_FILE if path is None else path
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if not os.path.exists(path):
        score, tier = compute_readiness(2800, 11.0, True, True, False)
        seed = [{"id": "SGN-1", "company": "North Corridor Hub", "corridor_id": "corridor-north-1", "workflow_type": "small_urgent_parcel_handoff", "weekly_workflows": 2800, "exception_rate_pct": 11.0, "cost_per_issue_usd": 6.0, "weekly_issues_est": 308.0, "annual_leak_usd": 96096.0, "readiness_score": score, "readiness_tier": tier, "incentive_id": "starter-credits", "incentive": INCENTIVES["starter-credits"], "funnel_stage": "qualified_fit", "created_at": utc_now()}]
        save_signups(seed, path)
        return seed
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_signups(records, path=None):
    path = DATA_FILE if path is None else path
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".signups-", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise

def evaluate_prospect(payload):
    company = str(payload.get("company", "")).strip()
    if not company:
        raise ValueError("company is required")
    corridor_id = str(payload.get("corridor_id", "default-corridor")).strip() or "default-corridor"
    workflow_type = str(payload.get("workflow_type", "bounded_handoff")).strip() or "bounded_handoff"
    weekly = int(payload.get("weekly_workflows", 2500))
    rate = float(payload.get("exception_rate_pct", 12.0))
    cost = float(payload.get("cost_per_issue_usd", 6.5))
    if not (0 <= weekly <= 10_000_000 and 0.0 <= rate <= 100.0 and 0.0 <= cost <= 100_000.0):
        raise ValueError("numeric inputs out of allowed range")
    has_partner = bool(payload.get("has_partner", False))
    ready_pilot = bool(payload.get("ready_pilot", False))
    commit_milestone = bool(payload.get("commit_milestone", False))
    weekly_issues = round(weekly * (rate / 100.0), 2)
    annual_leak = round(weekly_issues * cost * 52.0, 2)
    readiness_score, readiness_tier = compute_readiness(weekly, rate, has_partner, ready_pilot, commit_milestone)
    requested_inc = payload.get("incentive_id")
    if requested_inc and requested_inc not in INCENTIVES:
        raise ValueError(f"unknown incentive_id: {requested_inc}")
    if requested_inc:
        inc_id = requested_inc
    elif not ready_pilot:
        inc_id = "baseline-scorecard"
    elif commit_milestone and weekly >= 3000:
        inc_id = "rate-lock"
    elif has_partner:
        inc_id = "partner-launch-kit"
    elif weekly >= 2000:
        inc_id = "starter-credits"
    else:
        inc_id = "founding-alpha-slots"
    stage = str(payload.get("funnel_stage", "qualified_fit" if ready_pilot else "signup_baseline_requested")).strip()
    if stage not in VALID_STAGES:
        raise ValueError(f"invalid funnel_stage: {stage}")
    return {"company": company, "corridor_id": corridor_id, "workflow_type": workflow_type, "weekly_workflows": weekly, "exception_rate_pct": rate, "cost_per_issue_usd": cost, "weekly_issues_est": weekly_issues, "annual_leak_usd": annual_leak, "readiness_score": readiness_score, "readiness_tier": readiness_tier, "incentive_id": inc_id, "incentive": INCENTIVES[inc_id], "funnel_stage": stage, "created_at": utc_now()}

def compute_summary(records):
    by_stage = {s: 0 for s in VALID_STAGES}
    for r in records:
        if r.get("funnel_stage") in by_stage:
            by_stage[r["funnel_stage"]] += 1
    ready_now_count = sum(1 for r in records if r.get("readiness_tier") == "ready_now")
    return {"total_signups": len(records), "qualified_fit": by_stage["qualified_fit"], "active_pilot": by_stage["active_pilot"], "paid_conversion": by_stage["paid_conversion"], "ready_now_corridors": ready_now_count, "by_stage": by_stage, "weekly_workflows_pipeline": sum(int(r.get("weekly_workflows", 0)) for r in records), "annual_leakage_pipeline_usd": round(sum(float(r.get("annual_leak_usd", 0.0)) for r in records), 2)}

def render_signups_csv(records):
    buf = io.StringIO()
    cols = ["id", "company", "corridor_id", "workflow_type", "weekly_workflows", "exception_rate_pct", "cost_per_issue_usd", "weekly_issues_est", "annual_leak_usd", "readiness_score", "readiness_tier", "incentive_id", "funnel_stage", "created_at"]
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in records:
        w.writerow(r)
    return buf.getvalue()

HTML_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>G.A.B.R.I.E.L. OS - Signup &amp; Readiness</title><style>*{box-sizing:border-box}body{margin:0;background:#fff;color:#000;font-family:ui-sans-serif,system-ui,sans-serif;padding:28px}.wrap{max-width:1040px;margin:0 auto}.mono{font-family:ui-monospace,monospace}.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:20px 0}.kpi{border:1.5px solid #000;padding:14px}.val{font-size:24px;font-weight:700;margin-top:4px}.layout{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:20px;margin-bottom:24px}form,.preview{border:1.5px solid #000;padding:18px;background:#fff}form{background:#f7f7f7}.field{margin-bottom:12px}label{display:block;font-size:12.5px;font-weight:600;margin-bottom:4px}input,select{width:100%;padding:8px 10px;border:1.5px solid #000;background:#fff;color:#000;font-family:ui-monospace,monospace;font-size:13px}button,.btn-link{display:inline-block;text-decoration:none;background:#000;color:#fff;border:1.5px solid #000;padding:10px 16px;font-weight:600;cursor:pointer;font-size:13px}button.sec,.btn-link.sec{background:#fff;color:#000;margin-top:10px}.toolbar{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px}table{width:100%;border-collapse:collapse;border:1.5px solid #000}th,td{padding:10px;border-bottom:1px solid #ccc;text-align:left;font-size:12.5px}th{background:#000;color:#fff;font-family:ui-monospace,monospace;font-size:11px}</style></head><body><div class="wrap"><div class="mono" style="font-size:11.5px">G.A.B.R.I.E.L. OS - SIGNUP &amp; CORRIDOR READINESS</div><h1 style="margin:6px 0">Customer Signup Incentive &amp; Readiness Scorecard</h1><div class="kpis" id="kpis"></div><div class="layout"><form id="signup-form"><div class="field"><label>Company / Hub</label><input name="company" required placeholder="Metro Hub"></div><div class="field"><label>Corridor ID</label><input name="corridor_id" value="corridor-jax-1" required></div><div class="field"><label>Weekly Workflows</label><input name="weekly_workflows" type="number" min="0" value="2500" required></div><div class="field"><label>Exception Rate (%)</label><input name="exception_rate_pct" type="number" min="0" max="100" step="0.5" value="12" required></div><div class="field"><label>Cost per Issue ($)</label><input name="cost_per_issue_usd" type="number" min="0" step="0.5" value="6.5" required></div><div class="field"><label><input type="checkbox" name="has_partner" style="width:auto"> Supported partner connector</label><label><input type="checkbox" name="ready_pilot" checked style="width:auto"> Ready for bounded pilot/baseline</label><label><input type="checkbox" name="commit_milestone" style="width:auto"> Milestone volume commitment</label></div><button type="submit">Score &amp; Save</button></form><div class="preview"><div class="mono" style="font-size:11px">ESTIMATED ANNUAL LEAKAGE</div><div id="est-leak" class="mono" style="font-size:28px;font-weight:700;margin:8px 0">$0 / yr</div><div id="est-readiness" class="mono" style="font-size:12.5px;font-weight:700;margin-bottom:6px"></div><div id="est-inc" style="font-weight:600"></div><p id="est-hook" style="color:#333;font-size:13px"></p><button type="button" class="sec" id="copy-brief">Copy Baseline Brief</button><span id="copied-msg" class="mono" style="font-size:11.5px;margin-left:8px"></span></div></div><div class="toolbar"><div class="mono" style="font-size:12px">PIPELINE &amp; CORRIDOR LEDGER</div><a class="btn-link" href="/api/signups.csv" download="gabriel-signups.csv">Export CSV</a></div><table><thead><tr><th>ID</th><th>Company</th><th>Corridor</th><th>Readiness</th><th>Annual Leak</th><th>Incentive</th><th>Stage</th></tr></thead><tbody id="rows"></tbody></table></div><script>
const STAGES = ["signup_baseline_requested","qualified_fit","active_pilot","paid_conversion"];
function formObj(){const f=document.getElementById('signup-form');return{company:f.company.value,corridor_id:f.corridor_id.value||'default-corridor',weekly_workflows:Number(f.weekly_workflows.value||0),exception_rate_pct:Number(f.exception_rate_pct.value||0),cost_per_issue_usd:Number(f.cost_per_issue_usd.value||0),has_partner:f.has_partner.checked,ready_pilot:f.ready_pilot.checked,commit_milestone:f.commit_milestone.checked};}
function calcReadiness(p){let score=20;if(p.ready_pilot)score+=25;if(p.has_partner)score+=20;if(p.commit_milestone)score+=15;if(p.weekly_workflows>=2000)score+=10;if(p.exception_rate_pct<=12)score+=10;else if(p.exception_rate_pct>20)score-=10;score=Math.max(0,Math.min(100,score));const tier=(score>=75&&p.ready_pilot)?'ready_now':(score>=45?'gated_prep':'baseline_only');return{score,tier};}
function matchData(p){const leak=Math.round((p.weekly_workflows*(p.exception_rate_pct/100))*p.cost_per_issue_usd*52);const r=calcReadiness(p);let inc='Free "Workflow & Cost Baseline" Scorecard',hook='Instant diagnostic benchmark on time, exception, and delivery cost leakage.';if(p.ready_pilot&&p.commit_milestone&&p.weekly_workflows>=3000){inc='Design-Partner / Early-Adopter Rate Lock';hook='Preferred base/usage terms or priority onboarding for early milestone commitments.';}else if(p.ready_pilot&&p.has_partner){inc='Partner-Backed "First-Site / First-Corridor" Kit';hook='Pre-built connector templates and readiness checklists for supported stacks.';}else if(p.ready_pilot&&p.weekly_workflows>=2000){inc='Starter Workflow / Mission Credits & Volume Rebates';hook='Introductory credits or step-down rates tied to real workflow/handoff milestones.';}else if(p.ready_pilot){inc='Capped "Founding Pilot / Alpha" Slots';hook='Bounded evaluation window on a defined workflow with clear readiness and exit gates.';}return{leak,inc,hook,readiness:r};}
function preview(){const p=formObj();const m=matchData(p);document.getElementById('est-leak').textContent='$'+m.leak.toLocaleString()+' / yr';document.getElementById('est-readiness').textContent=`READINESS: ${m.readiness.score}/100 (${m.readiness.tier})`;document.getElementById('est-inc').textContent=m.inc;document.getElementById('est-hook').textContent=m.hook;}
async function setStage(id,funnel_stage){await fetch('/api/signups/'+encodeURIComponent(id),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({funnel_stage})});refresh();}
async function refresh(){const r=await fetch('/api/signups');const d=await r.json();const s=d.summary||{};document.getElementById('kpis').innerHTML=`<div class="kpi"><div class="mono" style="font-size:11px">SIGNUPS</div><div class="val mono">${s.total_signups||0}</div></div><div class="kpi"><div class="mono" style="font-size:11px">READY CORRIDORS</div><div class="val mono">${s.ready_now_corridors||0}</div></div><div class="kpi"><div class="mono" style="font-size:11px">ACTIVE PILOT</div><div class="val mono">${s.active_pilot||0}</div></div><div class="kpi"><div class="mono" style="font-size:11px">PAID CONVERSION</div><div class="val mono">${s.paid_conversion||0}</div></div>`;document.getElementById('rows').innerHTML=(d.signups||[]).map(x=>`<tr><td class="mono">${x.id}</td><td>${x.company}</td><td class="mono">${x.corridor_id||'default-corridor'}</td><td class="mono">${x.readiness_score??'-'}/100 (${x.readiness_tier||'baseline_only'})</td><td class="mono">$${Number(x.annual_leak_usd).toLocaleString()}</td><td class="mono">${x.incentive_id}</td><td><select onchange="setStage('${x.id}',this.value)">${STAGES.map(st=>`<option value="${st}" ${st===x.funnel_stage?'selected':''}>${st}</option>`).join('')}</select></td></tr>`).join('');}
document.getElementById('copy-brief').addEventListener('click',async()=>{const p=formObj();const m=matchData(p);const brief=`G.A.B.R.I.E.L. OS Baseline Brief - ${p.company||'Prospect'} (${p.corridor_id})\nReadiness: ${m.readiness.score}/100 (${m.readiness.tier})\nWeekly Workflows: ${p.weekly_workflows}\nException Rate: ${p.exception_rate_pct}% @ $${p.cost_per_issue_usd}/issue\nEst. Annual Leakage: $${m.leak.toLocaleString()}/yr\nRecommended Incentive: ${m.inc}`;try{await navigator.clipboard.writeText(brief);document.getElementById('copied-msg').textContent='COPIED';}catch(_){document.getElementById('copied-msg').textContent='READY';}});
document.getElementById('signup-form').addEventListener('input',preview);document.getElementById('signup-form').addEventListener('change',preview);
document.getElementById('signup-form').addEventListener('submit',async e=>{e.preventDefault();await fetch('/api/signups',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(formObj())});e.target.reset();preview();refresh();});
preview();refresh();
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
            return self._json(200, {"status": "ok"})
        if self.path == "/api/signups":
            recs = load_signups()
            return self._json(200, {"signups": recs, "summary": compute_summary(recs)})
        if self.path == "/api/signups.csv":
            raw = render_signups_csv(load_signups()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="gabriel-signups.csv"')
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path in ("/", "/index.html"):
            raw = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        self._json(404, {"error": "not_found"})
    def do_POST(self):
        if self.path != "/api/signups":
            return self._json(404, {"error": "not_found"})
        length = int(self.headers.get("Content-Length", "0"))
        try:
            scored = evaluate_prospect(json.loads(self.rfile.read(length).decode("utf-8") or "{}"))
        except Exception as exc:
            return self._json(400, {"error": str(exc)})
        recs = load_signups()
        entry = {"id": f"SGN-{len(recs)+1}", **scored}
        recs.insert(0, entry)
        save_signups(recs)
        self._json(201, {"signup": entry, "signups": recs, "summary": compute_summary(recs)})
    def do_PATCH(self):
        if not self.path.startswith("/api/signups/"):
            return self._json(404, {"error": "not_found"})
        target = self.path.split("/api/signups/", 1)[1].strip()
        length = int(self.headers.get("Content-Length", "0"))
        try:
            stage = json.loads(self.rfile.read(length).decode("utf-8") or "{}").get("funnel_stage")
            if stage not in VALID_STAGES:
                raise ValueError("invalid funnel_stage")
        except Exception as exc:
            return self._json(400, {"error": str(exc)})
        recs = load_signups()
        for r in recs:
            if r.get("id") == target:
                r["funnel_stage"] = stage
                save_signups(recs)
                return self._json(200, {"signup": r, "summary": compute_summary(recs)})
        self._json(404, {"error": "not_found"})
    def log_message(self, *args):
        return

def create_server(port=0):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)

if __name__ == "__main__":
    load_signups()
    print(f"Signup Incentive App on http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
