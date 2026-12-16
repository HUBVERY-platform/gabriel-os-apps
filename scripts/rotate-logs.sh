#!/usr/bin/env zsh
set -euo pipefail

LOG_DIR="${1:-$HOME/gabriel-os-apps/logs}"
MAX_LINES="${2:-2000}"

mkdir -p "$LOG_DIR"
for f in "$LOG_DIR"/*.log "$LOG_DIR"/*.err(N); do
  [[ -f "$f" ]] || continue
  line_count=$(wc -l < "$f" | tr -d ' ')
  if (( line_count > MAX_LINES )); then
    tail -n "$MAX_LINES" "$f" > "${f}.tmp"
    mv "${f}.tmp" "$f"
    echo "Trimmed $f ($line_count -> $MAX_LINES lines)"
  else
    echo "OK $f ($line_count lines)"
  fi
done

launchctl list | grep hubvery.gabriel || true
