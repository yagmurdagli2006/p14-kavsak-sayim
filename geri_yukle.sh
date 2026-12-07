#!/usr/bin/env bash
# Yedeği geri yükler.  Kullanım: ./geri_yukle.sh [yedek_dosyası]   (verilmezse en son yedek)
set -euo pipefail
cd "$(dirname "$0")"
set -a; [ -f .env ] && . ./.env; set +a
DOSYA="${1:-$(ls -1t yedekler/*.dump 2>/dev/null | head -n1 || true)}"
if [ -z "$DOSYA" ] || [ ! -f "$DOSYA" ]; then
  echo "Yedek dosyası bulunamadı. Önce ./yedekle.sh çalıştırın." >&2
  exit 1
fi
echo "Geri yükleniyor: $DOSYA"
docker compose exec -T postgres pg_restore -U "${POSTGRES_USER:-kavsak}" -d "${POSTGRES_DB:-kavsak}" \
  --clean --if-exists --no-owner --single-transaction < "$DOSYA"
# Rapor önbelleği eski veriyi göstermesin
docker compose exec -T redis redis-cli --scan --pattern 'rapor:*' | xargs -r docker compose exec -T redis redis-cli del >/dev/null || true
echo "Geri yükleme tamamlandı."
