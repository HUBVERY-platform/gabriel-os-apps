#!/usr/bin/env zsh
set -euo pipefail

ROOT_DIR="${1:-$HOME/gabriel-os-apps}"
CURL_BIN="/usr/bin/curl"
WC_BIN="/usr/bin/wc"
TR_BIN="/usr/bin/tr"
SED_BIN="/usr/bin/sed"

extract_num() {
  local json="$1"
  local key="$2"
  local fallback="${3:-0}"
  local val
  val=$(printf '%s' "$json" | "$SED_BIN" -n "s/.*\"${key}\"[[:space:]]*:[[:space:]]*\([0-9.][0-9.]*\).*/\1/p" | head -n 1)
  printf '%s' "${val:-$fallback}"
}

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

signups_json=$("$CURL_BIN" -s --max-time 2 "http://localhost:8001/api/signups" || echo "")
if [[ -n "$signups_json" ]]; then
  s_total=$(extract_num "$signups_json" "total_signups" "0")
  s_ready=$(extract_num "$signups_json" "ready_now_corridors" "0")
  s_leak=$(extract_num "$signups_json" "annual_leakage_pipeline_usd" "0")
  signup_count="signups=${s_total} ready_now=${s_ready} leak_usd=${s_leak}"
else
  signup_count="n/a"
fi

events_json=$("$CURL_BIN" -s --max-time 2 "http://localhost:8080/api/events" || echo "")
if [[ -n "$events_json" ]]; then
  e_total=$(extract_num "$events_json" "totalEvents" "0")
  e_rate=$(extract_num "$events_json" "firstAttemptRatePct" "0")
  e_breach=$(extract_num "$events_json" "slaBreaches" "0")
  events_count="events=${e_total} first_attempt_pct=${e_rate} breaches=${e_breach}"
else
  events_count="n/a"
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
