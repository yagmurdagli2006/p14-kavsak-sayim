#!/usr/bin/env bash
# Önceki sürüme döner.  Kullanım: ./rollback.sh <etiket>   (etiket = commit SHA'sı)
# Sunucuda çalıştırılır; imajlar GHCR'den ya da yerel önbellekten alınır.
set -euo pipefail
cd "$(dirname "$0")"
ETIKET="${1:?Kullanım: ./rollback.sh <etiket (commit SHA)>}"
[ -f .env ] || { echo ".env bulunamadı" >&2; exit 1; }
if grep -q '^IMAGE_TAG=' .env; then
  sed -i.bak "s/^IMAGE_TAG=.*/IMAGE_TAG=${ETIKET}/" .env
else
  echo "IMAGE_TAG=${ETIKET}" >> .env
fi
if grep -q '^GIT_SHA=' .env; then
  sed -i.bak "s/^GIT_SHA=.*/GIT_SHA=${ETIKET}/" .env
else
  echo "GIT_SHA=${ETIKET}" >> .env
fi
rm -f .env.bak
docker compose pull web worker vision 2>/dev/null || echo "Uyarı: imaj çekilemedi, yerel imaj kullanılacak"
# İmaj yerelde varsa o kullanılır, yoksa (ör. GHCR erişimi olmayan yerel sunucu) derlenir
docker compose up -d --remove-orphans
echo "Sürüm ${ETIKET} etiketine döndürüldü. Birkaç saniye sonra: curl -s localhost/saglik"
