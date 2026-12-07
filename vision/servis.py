"""Vision servisi: ayrı konteyner. Worker videonun yolunu (paylaşılan volume) gönderir,
servis araçları tespit edip izler ve iz satırlarını döner. Sayım mantığı burada DEĞİL,
worker'daki sayim.py modülündedir (tespitten ayrı).
"""
import logging
import os
import sys
import threading

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from analiz import VideoHatasi, videoyu_analiz_et

logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("vision")

MODEL_YOLU = os.getenv("MODEL_YOLU", "/modeller/yolox_s.onnx")
MEDYA = os.path.realpath(os.getenv("MEDYA_DIZINI", "/veri/medya"))
app = FastAPI(title="Vision servisi", docs_url=None, redoc_url=None)

_tespitci = None
_kilit = threading.Lock()


def tespitci():
    global _tespitci
    with _kilit:
        if _tespitci is None:
            from tespit import Tespitci
            _tespitci = Tespitci(MODEL_YOLU)
            log.info("model yüklendi: %s", MODEL_YOLU)
    return _tespitci


class AnalizIstegi(BaseModel):
    video_yolu: str
    onizleme_yolu: str | None = None
    cizgi: list[float] = Field(min_length=4, max_length=4)
    genislik: int = Field(gt=0)
    yukseklik: int = Field(gt=0)


def _guvenli(yol: str | None) -> bool:
    return yol is None or os.path.realpath(yol).startswith(MEDYA + os.sep)


@app.get("/saglik")
def saglik():
    return {"durum": "ok", "model": os.path.basename(MODEL_YOLU), "model_var": os.path.exists(MODEL_YOLU)}


@app.post("/analiz")
def analiz(istek: AnalizIstegi):
    if not (_guvenli(istek.video_yolu) and _guvenli(istek.onizleme_yolu)):
        return JSONResponse({"hata": "dosya yolu medya dizini dışında"}, status_code=400)
    if not os.path.exists(istek.video_yolu):
        return JSONResponse({"hata": "video bulunamadı"}, status_code=404)
    try:
        return videoyu_analiz_et(tespitci(), istek.video_yolu, istek.cizgi, istek.genislik, istek.yukseklik,
                                 istek.onizleme_yolu)
    except VideoHatasi as e:
        return JSONResponse({"hata": str(e)}, status_code=422)
    except Exception as e:  # noqa: BLE001
        log.exception("analiz hatası")
        return JSONResponse({"hata": f"vision hatası: {e}"}, status_code=500)
