"""Rapor önbelleği (yönerge 2.3 ve 3.6). Yanıtta X-Cache: HIT | MISS."""
import json
import logging

from redis.exceptions import RedisError

from .config import ayarlar
from .redis_baglanti import redis_istemci

log = logging.getLogger("kavsak")


def oku(anahtar: str):
    try:
        ham = redis_istemci().get(anahtar)
    except RedisError as e:
        log.warning("önbellek okunamadı (%s), önbelleksiz devam", e)
        return None
    if ham is None:
        return None
    try:
        return json.loads(ham)
    except ValueError:
        return None


def yaz(anahtar: str, deger) -> None:
    try:
        redis_istemci().set(anahtar, json.dumps(deger, ensure_ascii=False), ex=max(1, ayarlar().ONBELLEK_SN))
    except RedisError as e:
        log.warning("önbelleğe yazılamadı: %s", e)


def kamera_raporlarini_sil(kamera_id: int) -> None:
    try:
        r = redis_istemci()
        anahtarlar = list(r.scan_iter(f"rapor:kamera:{kamera_id}:*", count=200))
        if anahtarlar:
            r.delete(*anahtarlar)
    except RedisError as e:
        log.warning("önbellek temizlenemedi: %s", e)
