#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
lan_ip="${LAN_IP:?Set LAN_IP to this computer private Wi-Fi/Ethernet IPv4 address}"
api_port="${API_PORT:-8000}"
web_port="${WEB_PORT:-4173}"
env_file="${LAN_ENV_FILE:-$root/backend/private/lan.env}"
state_dir="$root/backend/private/lan"

if ! python3 -c 'import ipaddress,sys; a=ipaddress.ip_address(sys.argv[1]); assert a.version == 4 and any(a in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))' "$lan_ip"; then
  echo "LAN_IP must be a private IPv4 address." >&2
  exit 2
fi

if [[ ! -f "$env_file" || -L "$env_file" ]]; then
  echo "Create a private key=value env file at $env_file before starting the LAN server." >&2
  exit 2
fi
if [[ ! -x "$root/backend/.venv/bin/uvicorn" || ! -x "$root/backend/.venv/bin/alembic" || ! -x "$root/frontend/node_modules/.bin/vite" ]]; then
  echo "Prepare backend/.venv and frontend/node_modules before the event." >&2
  exit 2
fi

mkdir -m 700 -p "$state_dir"
chmod 700 "$root/backend/private" "$state_dir"
# The operator-created file contains only KEY=value entries. Its values stay in
# this process environment and are never printed or passed as command arguments.
set -a
# shellcheck disable=SC1090
. "$env_file"
set +a

export APP_ENV=lan
export ENABLE_SYNTHETIC=false
export ENABLE_PARTIAL_REHEARSAL=false
export CORS_ORIGINS="[\"http://${lan_ip}:${web_port}\"]"
export PRIVATE_DATA_DIR="${PRIVATE_DATA_DIR:?Set PRIVATE_DATA_DIR to the approved private pack release}"
export EVENT_SLUG="${EVENT_SLUG:?Set EVENT_SLUG to the provisioned event slug}"
export DATABASE_URL="${DATABASE_URL:?Set DATABASE_URL to the authoritative PostgreSQL database}"
export VITE_API_ORIGIN="http://${lan_ip}:${api_port}"

if [[ "$PRIVATE_DATA_DIR" != /* || ! -d "$PRIVATE_DATA_DIR" ]]; then
  echo "PRIVATE_DATA_DIR must be an existing absolute private pack directory." >&2
  exit 2
fi
if [[ -e "$state_dir/api.pid" || -e "$state_dir/web.pid" ]]; then
  echo "A LAN server PID file exists; run scripts/lan-stop.sh and verify it first." >&2
  exit 2
fi

if [[ "$DATABASE_URL" == *"@127.0.0.1:55432/"* || "$DATABASE_URL" == *"@localhost:55432/"* ]]; then
  (cd "$root" && docker compose up -d db)
fi

(cd "$root/backend" && .venv/bin/alembic upgrade head)
(cd "$root/frontend" && npm run build -- --mode lan)

umask 077
(
  cd "$root/backend"
  nohup .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "$api_port" --workers 1 --no-access-log --log-level info > "$state_dir/api.log" 2>&1 < /dev/null &
  echo "$!" > "$state_dir/api.pid"
)

ready=false
for _ in {1..45}; do
  if curl --silent --fail "http://127.0.0.1:${api_port}/health/ready" -o /dev/null; then
    ready=true
    break
  fi
  sleep 1
done
if [[ "$ready" != true ]]; then
  echo "LAN API did not become ready; run scripts/lan-stop.sh, then inspect the private log at $state_dir/api.log." >&2
  exit 1
fi

(
  cd "$root/frontend"
  nohup node_modules/.bin/vite preview --host 0.0.0.0 --port "$web_port" --strictPort > "$state_dir/web.log" 2>&1 < /dev/null &
  echo "$!" > "$state_dir/web.pid"
)

for _ in {1..20}; do
  if curl --silent --fail "http://127.0.0.1:${web_port}/" -o /dev/null; then
    echo "LAN rehearsal server is ready: http://${lan_ip}:${web_port}"
    echo "Participant: /  Organiser: /admin  Projector: /leaderboard"
    exit 0
  fi
  sleep 1
done

echo "LAN frontend did not start; inspect the private log at $state_dir/web.log." >&2
exit 1
