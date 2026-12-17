#!/usr/bin/env zsh
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}"

ROOT_DIR="${1:-$HOME/gabriel-os-apps}"
CURL_BIN="/usr/bin/curl"
WC_BIN="/usr/bin/wc"
TR_BIN="/usr/bin/tr"

PY_BIN=""
for candidate in \
  "$(command -v python3 2>/dev/null || true)" \
  "$HOME/miniconda3/bin/python3" \
  "$HOME/anaconda3/bin/python3" \
  "/opt/homebrew/bin/python3" \
  "/usr/local/bin/python3" \
  "/usr/bin/python3"; do
  if [[ -n "$candidate" && -x "$candidate" ]]; then
    PY_BIN="$candidate"
    break
  fi
done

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

if [[ -n "$PY_BIN" ]]; then
  signup_count=$("$CURL_BIN" -s --max-time 2 "http://localhost:8001/api/signups" | "$PY_BIN" -c 'import sys,json; d=json.load(sys.stdin); s=d.get("summary",{}); print(f"signups={s.get(\"total_signups\",0)} ready_now={s.get(\"ready_now_corridors\",0)} leak_usd={s.get(\"annual_leakage_pipeline_usd\",0)}")' 2>/dev/null || echo "n/a")
  events_count=$("$CURL_BIN" -s --max-time 2 "http://localhost:8080/api/events" | "$PY_BIN" -c 'import sys,json; d=json.load(sys.stdin); m=d.get("metrics",{}); print(f"events={m.get(\"totalEvents\",0)} first_attempt_pct={m.get(\"firstAttemptRatePct\",0)} breaches={m.get(\"slaBreaches\",0)}")' 2>/dev/null || echo "n/a")
else
  signup_count="python3_not_found"
  events_count="python3_not_found"
fi

echo "  [pipeline 8001] $signup_count"
echo "  [telemetry 8080] $events_count"

echo ""
echo "=== Log Line Counts ==="
for f in "$ROOT_DIR"/logs/*.log "$ROOT_DIR"/logs/*.err(N); do
  [[ -f "$f" ]] || continue
  lines=$("$WC_BIN" -l < "$f" | "$TR_BIN" -d ' ')
  printf "  %-6s %s\n" "$lines" "$f"
done
