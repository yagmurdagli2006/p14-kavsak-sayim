"""Bütün hatalar {"hata": "açıklama"} biçiminde döner (yönerge 3.5)."""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, InterfaceError
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("kavsak")


class ApiHatasi(Exception):
    def __init__(self, kod: int, mesaj: str, basliklar: dict | None = None):
        self.kod = kod
        self.mesaj = mesaj
        self.basliklar = basliklar or {}


def hata(kod: int, mesaj: str, basliklar: dict | None = None) -> JSONResponse:
    return JSONResponse({"hata": mesaj}, status_code=kod, headers=basliklar)


_VARSAYILAN = {
    400: "istek hatalı",
    401: "kimlik doğrulama gerekli",
    403: "bu işlem için yetkiniz yok",
    404: "kayıt bulunamadı",
    405: "bu adres bu yöntemi desteklemiyor",
    409: "çakışma",
    413: "dosya çok büyük",
    415: "desteklenmeyen dosya türü",
    422: "doğrulama hatası",
    429: "çok fazla istek",
    503: "servis geçici olarak kullanılamıyor",
}


def _dogrulama_mesaji(exc: RequestValidationError) -> tuple[int, str]:
    hatalar = exc.errors()
    for h in hatalar:
        if h.get("type") == "json_invalid":
            return 400, "istek gövdesi geçerli JSON değil"
    if hatalar:
        h = hatalar[0]
        yer = ".".join(str(p) for p in h.get("loc", []) if p not in ("body",))
        if h.get("type") == "model_attributes_type" or (
            h.get("type") in ("dict_type", "model_type") and yer in ("", "body")
        ):
            return 400, "istek gövdesi bir JSON nesnesi olmalı"
        return 422, f"{yer}: {h.get('msg', 'geçersiz değer')}" if yer else h.get("msg", "geçersiz değer")
    return 422, "doğrulama hatası"


def kur(app: FastAPI) -> None:
    @app.exception_handler(ApiHatasi)
    async def _api(_: Request, exc: ApiHatasi):
        return hata(exc.kod, exc.mesaj, exc.basliklar)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        mesaj = exc.detail if isinstance(exc.detail, str) and exc.detail not in (
            "Not Found", "Method Not Allowed", "Unauthorized", "Forbidden", "Not authenticated"
        ) else _VARSAYILAN.get(exc.status_code, "hata")
        return hata(exc.status_code, mesaj, getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _dogrulama(_: Request, exc: RequestValidationError):
        kod, mesaj = _dogrulama_mesaji(exc)
        return hata(kod, mesaj)

    @app.exception_handler(OperationalError)
    @app.exception_handler(InterfaceError)
    async def _vt(_: Request, exc: Exception):
        log.error("veritabanı hatası: %s", exc)
        return hata(503, "veritabanına şu anda erişilemiyor")

    @app.exception_handler(Exception)
    async def _genel(_: Request, exc: Exception):
        log.exception("beklenmeyen hata: %s", exc)
        return hata(500, "sunucu hatası")
