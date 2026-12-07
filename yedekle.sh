#!/usr/bin/env bash
# PostgreSQL yedeği alır: yedekler/yedek_YYYYMMDD_HHMMSS.dump
set -euo pipefail
cd "$(dirname "$0")"
set -a; [ -f .env ] && . ./.env; set +a
mkdir -p yedekler
DOSYA="yedekler/yedek_$(date +%Y%m%d_%H%M%S).dump"
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-kavsak}" -d "${POSTGRES_DB:-kavsak}" -Fc > "$DOSYA"
echo "Yedek alındı: $DOSYA ($(du -h "$DOSYA" | cut -f1))"
