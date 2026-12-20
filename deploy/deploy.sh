#!/usr/bin/env bash
# Update DPR Studio on the VPS: pull, rebuild, restart only the dpragent containers.
# Run as appuser from /opt/dpragent:   bash deploy/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] || { echo ".env missing: copy .env.example and fill it in"; exit 1; }
[ -d private_assets ] || echo "warning: private_assets/ missing; reports will use a blank Word layout and no staff list"

echo "== backup database first"
mkdir -p backups
if sudo docker ps --format '{{.Names}}' | grep -q '^dpragent-db$'; then
  sudo docker exec dpragent-db pg_dump -U dpragent dpragent | gzip > "backups/dpragent_$(date +%Y%m%d_%H%M).sql.gz"
  ls -1t backups/*.sql.gz | tail -n +15 | xargs -r rm --   # keep the last 14
fi

echo "== pull"
git pull --ff-only

echo "== build and restart (dpragent containers only)"
sudo docker compose build dpragent-api
sudo docker compose up -d
sudo docker compose ps

echo "== health"
for i in $(seq 1 30); do
  if curl -fs "http://127.0.0.1:${API_PORT:-4700}/api/health" >/dev/null; then echo "healthy"; exit 0; fi
  sleep 2
done
echo "API did not become healthy: sudo docker logs --tail 100 dpragent-api"; exit 1
