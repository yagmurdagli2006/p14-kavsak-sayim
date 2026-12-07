#!/usr/bin/env bash
# CD tarafından sunucuda çalıştırılır: ./deploy.sh <etiket>
# Yeni imajları çeker ve servisleri yeni sürümle yeniden başlatır.
set -euo pipefail
cd "$(dirname "$0")"
ETIKET="${1:?Kullanım: ./deploy.sh <etiket>}"
git fetch --quiet origin main && git reset --quiet --hard origin/main   # compose.yaml, nginx, betikler güncel olsun
bash rollback.sh "$ETIKET"   # aynı mekanizma: IMAGE_TAG'ı ayarla, çek, başlat
for i in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${HTTP_PORT:-80}/saglik" >/dev/null 2>&1; then
    echo "Dağıtım başarılı: $(curl -s http://127.0.0.1:${HTTP_PORT:-80}/saglik)"; exit 0
  fi
  sleep 3
done
echo "Uyarı: /saglik 90 sn içinde 200 dönmedi" >&2
docker compose ps
exit 1
