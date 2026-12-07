#!/bin/sh
# Web servisi açılışı: migration → seed → Gunicorn (exec ile PID 1 olur)
set -e
for i in $(seq 1 30); do
  alembic upgrade head && break
  echo "veritabanı bekleniyor ($i)..."; sleep 2
done
python -m kavsak.seed
exec gunicorn kavsak.main:app \
  --worker-class uvicorn.workers.UvicornWorker \
  --workers "${WEB_ISCI_SAYISI:-2}" \
  --bind 0.0.0.0:8000 \
  --timeout "${WEB_ZAMAN_ASIMI_SN:-180}" \
  --access-logfile - --error-logfile -
