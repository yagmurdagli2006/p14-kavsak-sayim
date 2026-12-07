"""Kavşak araç sayımı ve trafik yoğunluğu — web servisi (FastAPI, Gunicorn ile çalışır)."""
import logging
import sys
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text

from . import hatalar
from .config import ayarlar
from .db import oturum
from .redis_baglanti import redis_istemci
from .routers import analizler, bildirimler, kameralar, kimlik

logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("kavsak")

ACIKLAMA = """
Trafik kamerası videolarında araçları tespit edip izleyen, sanal bir sayım çizgisini geçen araçları
**türüne ve yönüne göre** sayan ve **yoğunluk raporu** üreten sistem (P14 · Grup 8).

**Kullanım:** `POST /api/auth/giris` ile token alın, sağ üstteki **Authorize** düğmesine yapıştırın.

**Roller:** `operator` (kamera ve yükleme), `planlamaci` (yalnızca rapor okur), `yonetici` (her şey).

**Hata biçimi:** bütün hatalar `{"hata": "açıklama"}` biçimindedir.
"""

app = FastAPI(
    title="Kavşak Araç Sayımı API",
    version=ayarlar().SURUM,
    description=ACIKLAMA,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)
hatalar.kur(app)
for r in (kimlik.router, kameralar.router, analizler.router, bildirimler.router):
    app.include_router(r)


@app.middleware("http")
async def istek_logu(request: Request, call_next):
    bas = time.perf_counter()
    yanit = await call_next(request)
    if request.url.path not in ("/canli",):
        log.info("%s %s %s %.0fms", request.method, request.url.path, yanit.status_code,
                 (time.perf_counter() - bas) * 1000)
    return yanit


def _saglik():
    sonuc = {"durum": "ok", "veritabani": "ok", "redis": "ok", "surum": ayarlar().SURUM}
    try:
        with oturum() as db:
            db.execute(text("SELECT 1"))
    except Exception as e:  # noqa: BLE001
        log.error("sağlık: veritabanı erişilemiyor: %s", e)
        sonuc["veritabani"] = "hata"
    try:
        redis_istemci().ping()
    except (RedisError, OSError) as e:
        log.error("sağlık: redis erişilemiyor: %s", e)
        sonuc["redis"] = "hata"
    kod = 200
    if sonuc["veritabani"] != "ok" or sonuc["redis"] != "ok":
        sonuc["durum"] = "hata"
        kod = 503
    return JSONResponse(sonuc, status_code=kod)


@app.get("/saglik", tags=["Sağlık"], summary="Sağlık durumu (veritabanı ya da Redis erişilemezse 503)",
         responses={200: {"content": {"application/json": {"example": {
             "durum": "ok", "veritabani": "ok", "redis": "ok", "surum": "3f9c2ab..."}}}},
             503: {"content": {"application/json": {"example": {
                 "durum": "hata", "veritabani": "ok", "redis": "hata", "surum": "3f9c2ab..."}}}}})
def saglik():
    return _saglik()


@app.get("/api/saglik", include_in_schema=False)
def api_saglik():
    return _saglik()


@app.get("/canli", include_in_schema=False)
def canli():
    """Konteyner healthcheck'i: süreç ayakta mı (bağımlılıklardan bağımsız)."""
    return {"durum": "ok"}


# Yalnızca yerel geliştirme: arayüzü nginx olmadan sunmak için (compose'da nginx sunar)
if __import__("os").getenv("ARAYUZ_DIZINI"):
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=__import__("os").getenv("ARAYUZ_DIZINI"), html=True), name="arayuz")
