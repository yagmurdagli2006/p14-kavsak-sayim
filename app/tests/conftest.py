"""Testler gerçek PostgreSQL ve Redis ile çalışır (CI'da servis olarak, yerelde compose ile).

Kuyruk testte senkron çalışır (KUYRUK_SENKRON=1): yüklenen analiz istek içinde
işlenir; böylece kurallar worker beklemeden denenebilir.
"""
import os
import struct
import tempfile

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://kavsak:kavsak@127.0.0.1:5432/kavsak_test")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:6379/15")
os.environ["KUYRUK_SENKRON"] = "1"
os.environ["VISION_MODU"] = "sahte"
os.environ.setdefault("MEDYA_DIZINI", tempfile.mkdtemp(prefix="kavsak-test-"))
os.environ.setdefault("JWT_SECRET", "test-gizli-anahtar-en-az-32-karakter!!")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from kavsak import models  # noqa: E402,F401
from kavsak.db import Base, engine  # noqa: E402
from kavsak.main import app  # noqa: E402
from kavsak.redis_baglanti import redis_istemci  # noqa: E402
from kavsak.guvenlik import parola_ozeti  # noqa: E402
from kavsak.db import oturum  # noqa: E402
from kavsak.models import Kullanici  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def veritabani():
    Base.metadata.drop_all(engine())
    Base.metadata.create_all(engine())
    with oturum() as db:
        db.add(Kullanici(kullanici_adi="test_yonetici", parola=parola_ozeti("Yonetici123!"), rol="yonetici"))
        db.commit()
    yield


@pytest.fixture(autouse=True)
def redis_temiz():
    redis_istemci().flushdb()
    yield


@pytest.fixture
def istemci():
    return TestClient(app)


_sayac = {"n": 0}


def _kullanici(istemci, rol):
    _sayac["n"] += 1
    ad = f"{rol}_{_sayac['n']}"
    r = istemci.post("/api/auth/kayit", json={"kullanici_adi": ad, "parola": "Parola123!", "rol": rol})
    assert r.status_code == 201, r.text
    t = istemci.post("/api/auth/giris", json={"kullanici_adi": ad, "parola": "Parola123!"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture
def operator(istemci):
    return _kullanici(istemci, "operator")


@pytest.fixture
def planlamaci(istemci):
    return _kullanici(istemci, "planlamaci")


@pytest.fixture
def yonetici(istemci):
    t = istemci.post("/api/auth/giris", json={"kullanici_adi": "test_yonetici", "parola": "Yonetici123!"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture
def kamera(istemci, operator):
    """1280x720, çizgi (0,400)→(1280,400): üst taraf A, alt taraf B."""
    r = istemci.post("/api/kameralar", headers=operator, json={
        "ad": "Test", "konum": "Ürgüp", "genislik": 1280, "yukseklik": 720,
        "cizgi": {"x1": 0, "y1": 400, "x2": 1280, "y2": 400}})
    assert r.status_code == 201, r.text
    return r.json()


def mp4_bayt(sure_sn: float, dolgu: int = 0) -> bytes:
    """En küçük geçerli MP4 başlığı: ftyp + moov/mvhd (süre okunabilsin diye)."""
    ftyp = struct.pack(">I4s4sI4s4s", 24, b"ftyp", b"isom", 512, b"isom", b"mp41")
    timescale = 1000
    mvhd_ic = struct.pack(">B3sIIII", 0, b"\0\0\0", 0, 0, timescale, int(sure_sn * timescale)) + b"\0" * 80
    mvhd = struct.pack(">I4s", 8 + len(mvhd_ic), b"mvhd") + mvhd_ic
    moov = struct.pack(">I4s", 8 + len(mvhd), b"moov") + mvhd
    veri = ftyp + moov
    if dolgu:
        veri += struct.pack(">I4s", 8 + dolgu, b"free") + b"\0" * dolgu
    return veri


def iz_dosyasi(izler, baslangic="2026-12-24T10:00:00+03:00", fps=25):
    import json
    return json.dumps({"baslangic_zamani": baslangic, "fps": fps, "izler": izler}).encode()


def iz(iz_id, noktalar, tur="otomobil", k0=0):
    return [{"kare": k0 + i, "iz_kimligi": iz_id, "arac_turu": tur, "x": x, "y": y}
            for i, (x, y) in enumerate(noktalar)]


def yukle(istemci, basliklar, kamera_id, icerik: bytes, ad="izler.json", tur="application/json"):
    return istemci.post(f"/api/kameralar/{kamera_id}/analizler", headers=basliklar,
                        files={"dosya": (ad, icerik, tur)})
