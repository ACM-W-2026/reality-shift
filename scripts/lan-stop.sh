#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state_dir="$root/backend/private/lan"
failed=0

stop_process() {
  local name="$1" expected="$2" file="$state_dir/$1.pid" pid command
  if [[ ! -f "$file" ]]; then
    return 0
  fi
  pid="$(cat "$file")"
  if [[ ! "$pid" =~ ^[0-9]+$ ]]; then
    echo "Invalid $name PID file; inspect $file manually." >&2
    failed=1
    return 0
  fi
  command="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  if [[ "$command" != *"$expected"* ]]; then
    echo "$name PID is not the expected application; left it running." >&2
    failed=1
    return 0
  fi
  kill -TERM "$pid"
  for _ in {1..20}; do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$file"
      echo "Stopped $name."
      return 0
    fi
    sleep 1
  done
  echo "$name did not exit after SIGTERM; inspect it manually." >&2
  failed=1
}

stop_process web "vite preview"
stop_process api "uvicorn app.main:app"
if [[ "$failed" -eq 0 ]]; then
  echo "LAN frontend and API stopped. PostgreSQL data was left intact."
fi
exit "$failed"
