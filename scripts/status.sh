#!/usr/bin/env zsh
set -euo pipefail
export PATH="/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"

ROOT_DIR="${1:-$HOME/gabriel-os-apps}"
CURL_BIN="/usr/bin/curl"
WC_BIN="/usr/bin/wc"
TR_BIN="/usr/bin/tr"

echo "=== G.A.B.R.I.E.L. OS Launchd Agents ==="
launchctl list | grep hubvery.gabriel || echo "No hubvery.gabriel agents loaded"

echo ""
echo "=== Service Health & Counts ==="
for pair in "signup:8001:/api/health" "controltower:8080:/api/health" "screener:8002:/api/health"; do
  name="${pair%%:*}"
  rest="${pair#*:}"
  port="${rest%%:*}"
  path="${rest#*:}"
  health=$("$CURL_BIN" -s --max-time 2 "http://localhost:${port}${path}" || echo '{"status":"unreachable"}')
  echo "  [$name :$port] $health"
done

signup_count=$("$CURL_BIN" -s --max-time 2 "http://localhost:8001/api/signups" | python3 -c 'import sys,json; d=json.load(sys.stdin); s=d.get("summary",{}); print(f"signups={s.get(\"total_signups\",0)} ready_now={s.get(\"ready_now_corridors\",0)} leak_usd={s.get(\"annual_leakage_pipeline_usd\",0)}")' 2>/dev/null || echo "n/a")
events_count=$("$CURL_BIN" -s --max-time 2 "http://localhost:8080/api/events" | python3 -c 'import sys,json; d=json.load(sys.stdin); m=d.get("metrics",{}); print(f"events={m.get(\"totalEvents\",0)} first_attempt_pct={m.get(\"firstAttemptRatePct\",0)} breaches={m.get(\"slaBreaches\",0)}")' 2>/dev/null || echo "n/a")
echo "  [pipeline 8001] $signup_count"
echo "  [telemetry 8080] $events_count"

echo ""
echo "=== Log Line Counts ==="
for f in "$ROOT_DIR"/logs/*.log "$ROOT_DIR"/logs/*.err(N); do
  [[ -f "$f" ]] || continue
  lines=$("$WC_BIN" -l < "$f" | "$TR_BIN" -d ' ')
  printf "  %-6s %s\n" "$lines" "$f"
done
