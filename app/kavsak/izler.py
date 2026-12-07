"""izler.json biçimi ve doğrulaması (iş kuralı 2).

Kabul edilen biçim (README'de de anlatılır):

    {
      "baslangic_zamani": "2026-12-24T10:00:00+03:00",
      "fps": 25,
      "izler": [
        {"kare": 0, "iz_kimligi": 1, "arac_turu": "otomobil", "x": 320, "y": 100},
        ...
      ]
    }

Aynı veriler JSON Lines olarak da gönderilebilir: ilk satır
{"baslangic_zamani": ..., "fps": ...}, sonraki her satır bir iz kaydıdır.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .config import ayarlar

TUR_ESLEME = {
    "car": "otomobil",
    "araba": "otomobil",
    "otomobil": "otomobil",
    "truck": "kamyon",
    "kamyon": "kamyon",
    "bus": "otobus",
    "otobüs": "otobus",
    "otobus": "otobus",
    "motorcycle": "motosiklet",
    "motorbike": "motosiklet",
    "motosiklet": "motosiklet",
    "bicycle": "bisiklet",
    "bike": "bisiklet",
    "bisiklet": "bisiklet",
    "van": "kamyonet",
    "kamyonet": "kamyonet",
}

_ALAN_ADLARI = {
    "kare": ("kare", "frame"),
    "iz_kimligi": ("iz_kimligi", "iz_id", "iz", "track_id", "id"),
    "arac_turu": ("arac_turu", "tur", "tür", "sinif", "class", "type"),
    "x": ("x",),
    "y": ("y",),
}


class IzDosyasiHatasi(ValueError):
    pass


def tur_normalle(deger: str) -> str:
    d = deger.strip().lower()
    return TUR_ESLEME.get(d, d)


def zaman_coz(deger) -> datetime:
    if not isinstance(deger, str) or not deger.strip():
        raise IzDosyasiHatasi("baslangic_zamani ISO 8601 biçiminde bir metin olmalı")
    metin = deger.strip()
    if metin.endswith("Z"):
        metin = metin[:-1] + "+00:00"
    try:
        z = datetime.fromisoformat(metin)
    except ValueError as e:
        raise IzDosyasiHatasi("baslangic_zamani ISO 8601 biçiminde değil") from e
    if z.tzinfo is None:
        z = z.replace(tzinfo=ZoneInfo(ayarlar().SAAT_DILIMI))
    return z.astimezone(timezone.utc)


def _sayi(deger, alan: str, i: int) -> float:
    if isinstance(deger, bool) or not isinstance(deger, (int, float)):
        raise IzDosyasiHatasi(f"{i}. satırda '{alan}' sayı olmalı")
    if not math.isfinite(deger):
        raise IzDosyasiHatasi(f"{i}. satırda '{alan}' sonlu bir sayı olmalı")
    return float(deger)


def _al(kayit: dict, alan: str):
    for ad in _ALAN_ADLARI[alan]:
        if ad in kayit:
            return kayit[ad]
    return None


def _satir_dogrula(kayit, i: int) -> dict:
    if not isinstance(kayit, dict):
        raise IzDosyasiHatasi(f"{i}. satır bir JSON nesnesi olmalı")
    kare = _al(kayit, "kare")
    if isinstance(kare, bool) or not isinstance(kare, (int, float)) or kare != int(kare) or kare < 0:
        raise IzDosyasiHatasi(f"{i}. satırda 'kare' 0 ya da daha büyük bir tam sayı olmalı")
    iz = _al(kayit, "iz_kimligi")
    if isinstance(iz, bool) or not isinstance(iz, (int, str)) or (isinstance(iz, str) and not iz.strip()):
        raise IzDosyasiHatasi(f"{i}. satırda 'iz_kimligi' tam sayı ya da boş olmayan metin olmalı")
    tur = _al(kayit, "arac_turu")
    if not isinstance(tur, str) or not tur.strip():
        raise IzDosyasiHatasi(f"{i}. satırda 'arac_turu' boş olmayan bir metin olmalı")
    x = _sayi(_al(kayit, "x"), "x", i)
    y = _sayi(_al(kayit, "y"), "y", i)
    iz_metin = str(iz).strip()
    if len(iz_metin) > 64:
        raise IzDosyasiHatasi(f"{i}. satırda 'iz_kimligi' en fazla 64 karakter olabilir")
    return {"kare": int(kare), "iz_kimligi": iz_metin, "arac_turu": tur_normalle(tur)[:32], "x": x, "y": y}


def iz_dosyasi_coz(icerik: bytes) -> dict:
    """Dosyayı çözer ve doğrular. Hata varsa IzDosyasiHatasi (→ 422)."""
    try:
        metin = icerik.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise IzDosyasiHatasi("iz dosyası UTF-8 metin olmalı") from e
    if not metin.strip():
        raise IzDosyasiHatasi("iz dosyası boş")

    try:
        veri = json.loads(metin)
    except json.JSONDecodeError:
        veri = _json_lines(metin)

    if not isinstance(veri, dict):
        raise IzDosyasiHatasi("iz dosyası 'baslangic_zamani', 'fps' ve 'izler' alanlarını içeren bir nesne olmalı")

    baslangic = zaman_coz(veri.get("baslangic_zamani", veri.get("baslangic")))
    fps = veri.get("fps")
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) or not math.isfinite(fps) or fps <= 0:
        raise IzDosyasiHatasi("'fps' 0'dan büyük bir sayı olmalı")

    satirlar = veri.get("izler", veri.get("satirlar"))
    if not isinstance(satirlar, list):
        raise IzDosyasiHatasi("'izler' bir liste olmalı")

    temiz = [_satir_dogrula(k, i + 1) for i, k in enumerate(satirlar)]
    return {"baslangic_zamani": baslangic, "fps": float(fps), "izler": temiz}


def _json_lines(metin: str) -> dict:
    satirlar = [s for s in metin.splitlines() if s.strip()]
    nesneler = []
    for i, s in enumerate(satirlar, start=1):
        try:
            nesneler.append(json.loads(s))
        except json.JSONDecodeError as e:
            raise IzDosyasiHatasi(f"iz dosyası geçerli JSON değil ({i}. satır)") from e
    if not nesneler or not isinstance(nesneler[0], dict) or "fps" not in nesneler[0]:
        raise IzDosyasiHatasi("JSON Lines biçiminde ilk satır 'baslangic_zamani' ve 'fps' içermeli")
    baslik = dict(nesneler[0])
    baslik["izler"] = nesneler[1:]
    return baslik
