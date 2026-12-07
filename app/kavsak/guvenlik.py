"""Kimlik doğrulama (JWT), roller, parola özeti (bcrypt) ve giriş denemesi sınırı."""
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from .config import ayarlar
from .db import get_db
from .hatalar import ApiHatasi
from .models import Kullanici
from .redis_baglanti import redis_istemci

log = logging.getLogger("kavsak")

bearer = HTTPBearer(auto_error=False, description="Giriş yanıtındaki token")


# --- parola -----------------------------------------------------------------
def parola_ozeti(parola: str) -> str:
    return bcrypt.hashpw(parola.encode("utf-8")[:72], bcrypt.gensalt(rounds=12)).decode()


def parola_dogru(parola: str, ozet: str) -> bool:
    try:
        return bcrypt.checkpw(parola.encode("utf-8")[:72], ozet.encode())
    except ValueError:
        return False


_SAHTE_OZET = None


def sahte_kontrol(parola: str) -> None:
    """Kullanıcı yokken de aynı süre harcansın (kullanıcı adı tahmini zorlaşır)."""
    global _SAHTE_OZET
    if _SAHTE_OZET is None:
        _SAHTE_OZET = parola_ozeti("sahte-parola")
    parola_dogru(parola, _SAHTE_OZET)


# --- token ------------------------------------------------------------------
def token_uret(k: Kullanici) -> tuple[str, int]:
    a = ayarlar()
    sure = a.JWT_SURE_DK * 60
    yuk = {
        "sub": str(k.id),
        "rol": k.rol,
        "ad": k.kullanici_adi,
        "exp": datetime.now(timezone.utc) + timedelta(seconds=sure),
    }
    return jwt.encode(yuk, a.JWT_SECRET, algorithm="HS256"), sure


def mevcut_kullanici(
    kimlik: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Kullanici:
    if kimlik is None or kimlik.scheme.lower() != "bearer":
        raise ApiHatasi(401, "token gerekli (Authorization: Bearer <token>)", {"WWW-Authenticate": "Bearer"})
    try:
        yuk = jwt.decode(kimlik.credentials, ayarlar().JWT_SECRET, algorithms=["HS256"])
        kid = int(yuk["sub"])
    except jwt.ExpiredSignatureError:
        raise ApiHatasi(401, "token süresi dolmuş", {"WWW-Authenticate": "Bearer"})
    except (jwt.PyJWTError, KeyError, ValueError):
        raise ApiHatasi(401, "token geçersiz", {"WWW-Authenticate": "Bearer"})
    k = db.get(Kullanici, kid)
    if k is None:
        raise ApiHatasi(401, "token sahibi kullanıcı bulunamadı", {"WWW-Authenticate": "Bearer"})
    return k


def rol_gerekli(*roller: str):
    def _bagimlilik(k: Kullanici = Depends(mevcut_kullanici)) -> Kullanici:
        if k.rol not in roller:
            raise ApiHatasi(403, f"bu işlem için yetkiniz yok (gerekli rol: {', '.join(roller)})")
        return k

    return _bagimlilik


HERKES = ("operator", "planlamaci", "yonetici")
YAZABILEN = ("operator", "yonetici")


# --- giriş denemesi sınırı ----------------------------------------------------
_yerel_kilit = threading.Lock()
_yerel_denemeler: dict[str, list[float]] = {}


def _anahtar(kullanici_adi: str) -> str:
    return f"giris_hata:{kullanici_adi.strip().lower()}"


def _yerel_sayi(anahtar: str) -> int:
    pencere = ayarlar().GIRIS_DENEME_PENCERE_SN
    simdi_ = time.monotonic()
    with _yerel_kilit:
        liste = [t for t in _yerel_denemeler.get(anahtar, []) if simdi_ - t < pencere]
        _yerel_denemeler[anahtar] = liste
        return len(liste)


def hatali_deneme_sayisi(kullanici_adi: str) -> int:
    anahtar = _anahtar(kullanici_adi)
    try:
        r = redis_istemci()
        simdi_ = time.time()
        r.zremrangebyscore(anahtar, 0, simdi_ - ayarlar().GIRIS_DENEME_PENCERE_SN)
        return int(r.zcard(anahtar))
    except RedisError:
        return _yerel_sayi(anahtar)


def hatali_deneme_ekle(kullanici_adi: str) -> int:
    """Hatalı denemeyi kaydeder ve penceredeki toplam hatalı deneme sayısını döner."""
    import uuid

    anahtar = _anahtar(kullanici_adi)
    simdi_ = time.time()
    pencere = ayarlar().GIRIS_DENEME_PENCERE_SN
    try:
        r = redis_istemci()
        boru = r.pipeline(transaction=True)
        boru.zremrangebyscore(anahtar, 0, simdi_ - pencere)
        boru.zadd(anahtar, {uuid.uuid4().hex: simdi_})
        boru.zcard(anahtar)
        boru.expire(anahtar, pencere + 5)
        return int(boru.execute()[2])
    except RedisError:
        with _yerel_kilit:
            _yerel_denemeler.setdefault(anahtar, []).append(time.monotonic())
        return _yerel_sayi(anahtar)


def hatali_denemeleri_sifirla(kullanici_adi: str) -> None:
    anahtar = _anahtar(kullanici_adi)
    try:
        redis_istemci().delete(anahtar)
    except RedisError:
        pass
    with _yerel_kilit:
        _yerel_denemeler.pop(anahtar, None)


def istemci_ip(request: Request) -> str:
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "-")
