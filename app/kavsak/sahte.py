"""VISION_MODU=sahte: model çalışmaz, sonuç dosya adından okunur (yönerge 2.6).

Dosya adı kuralları (büyük/küçük harf fark etmez):
  * "hata" geçiyorsa analiz "hata" durumuna düşer.          ör. bozuk_hata.mp4
  * "ab<N>" ve/veya "ba<N>": A→B ve B→A yönünde N araç.     ör. kavsak_ab12_ba5.mp4
  * "<N>arac": N aracın hepsi A→B yönünde.                  ör. sabah_40arac.mp4
  * Hiçbiri yoksa 0 araç.
Sahte izler çizginin ortasından dik olarak geçen düz izlerdir; sayım yine
gerçek sayım modülünden (sayim.py) geçer.
"""
from __future__ import annotations

import math
import re

from .sayim import Cizgi

TURLER = ["otomobil", "otomobil", "otomobil", "kamyon", "otomobil", "otobus", "otomobil", "motosiklet"]


class SahteVisionHatasi(RuntimeError):
    pass


def adi_coz(dosya_adi: str) -> tuple[int, int]:
    ad = dosya_adi.lower()
    if "hata" in ad:
        raise SahteVisionHatasi("sahte mod: dosya adında 'hata' var, analiz başarısız sayıldı")
    ab = re.search(r"ab(\d+)", ad)
    ba = re.search(r"ba(\d+)", ad)
    if ab or ba:
        return int(ab.group(1)) if ab else 0, int(ba.group(1)) if ba else 0
    n = re.search(r"(\d+)\s*_?arac", ad)
    if n:
        return int(n.group(1)), 0
    return 0, 0


def sahte_izler(dosya_adi: str, cizgi: Cizgi, sure_sn: float | None, fps: float = 25.0) -> list[dict]:
    n_ab, n_ba = adi_coz(dosya_adi)
    toplam = min(n_ab + n_ba, 100000)
    if toplam == 0:
        return []
    dx, dy = cizgi.x2 - cizgi.x1, cizgi.y2 - cizgi.y1
    uz = math.hypot(dx, dy) or 1.0
    nx, ny = dy / uz, -dx / uz  # A tarafına bakan birim normal
    sure = sure_sn if sure_sn and sure_sn > 0 else max(1.0, toplam * 0.5)
    aralik = max(1, int(sure * fps / toplam))
    mesafe = 30.0
    satirlar = []
    for i in range(toplam):
        t = 0.2 + 0.6 * ((i * 0.618) % 1.0)  # çizgi üzerinde dağıt
        px, py = cizgi.x1 + dx * t, cizgi.y1 + dy * t
        isaret = 1 if i < n_ab else -1  # A'dan B'ye: A tarafından başla
        bas_kare = i * aralik
        for adim in range(6):
            oran = 1 - adim / 5 * 2  # +1 → -1
            satirlar.append({
                "kare": bas_kare + adim,
                "iz_kimligi": str(i + 1),
                "arac_turu": TURLER[i % len(TURLER)],
                "x": px + nx * mesafe * oran * isaret,
                "y": py + ny * mesafe * oran * isaret,
            })
    return satirlar
