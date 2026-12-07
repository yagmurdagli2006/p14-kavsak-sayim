"""İz dosyası ve sahte modda önizleme karesi (Pillow ile; OpenCV gerekmez).

Gerçek videoda önizlemeyi vision servisi videonun kendi karesi üzerine çizer.
"""
from __future__ import annotations

import math
from collections import defaultdict

from PIL import Image, ImageDraw, ImageFont

from .sayim import Cizgi

RENKLER = [(255, 99, 71), (65, 105, 225), (60, 179, 113), (238, 130, 238), (255, 165, 0),
           (0, 206, 209), (255, 215, 0), (199, 21, 133)]


def _font(boyut: int):
    for ad in ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(ad, boyut)
        except OSError:
            continue
    return ImageFont.load_default()


def onizleme_ciz(yol: str, genislik: int, yukseklik: int, cizgi: Cizgi,
                 satirlar: list[dict], sayilanlar: dict[str, str], baslik: str) -> None:
    olcek = min(1.0, 1280 / max(genislik, 1))
    W, H = max(1, int(genislik * olcek)), max(1, int(yukseklik * olcek))
    img = Image.new("RGB", (W, H), (24, 28, 34))
    d = ImageDraw.Draw(img)
    for gx in range(0, W, 40):
        d.line([(gx, 0), (gx, H)], fill=(34, 39, 46))
    for gy in range(0, H, 40):
        d.line([(0, gy), (W, gy)], fill=(34, 39, 46))

    izler: dict[str, list] = defaultdict(list)
    for s in sorted(satirlar, key=lambda s: s["kare"]):
        izler[str(s["iz_kimligi"])].append((s["x"] * olcek, s["y"] * olcek))

    f_kucuk = _font(max(11, int(14 * max(olcek, 0.7))))
    for i, (iz, noktalar) in enumerate(sorted(izler.items())):
        sayildi = iz in sayilanlar
        renk = RENKLER[i % len(RENKLER)] if sayildi else (110, 116, 125)
        if len(noktalar) > 1:
            d.line(noktalar, fill=renk, width=3 if sayildi else 2)
        x, y = noktalar[-1]
        d.ellipse([x - 5, y - 5, x + 5, y + 5], fill=renk)
        etiket = f"#{iz}" + (f" {sayilanlar[iz]}" if sayildi else "")
        d.text((x + 7, y - 8), etiket, fill=renk, font=f_kucuk)

    x1, y1, x2, y2 = cizgi.x1 * olcek, cizgi.y1 * olcek, cizgi.x2 * olcek, cizgi.y2 * olcek
    d.line([(x1, y1), (x2, y2)], fill=(255, 230, 0), width=4)
    # A ve B taraflarını çizginin ortasından dik yönde işaretle
    dx, dy = x2 - x1, y2 - y1
    uz = math.hypot(dx, dy) or 1.0
    nx, ny = dy / uz, -dx / uz  # A tarafına (sol) dik birim vektör
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    f_buyuk = _font(26)
    d.text((mx + nx * 30 - 8, my + ny * 30 - 14), "A", fill=(255, 230, 0), font=f_buyuk)
    d.text((mx - nx * 30 - 8, my - ny * 30 - 14), "B", fill=(255, 230, 0), font=f_buyuk)

    d.rectangle([0, 0, W, 30], fill=(0, 0, 0))
    d.text((10, 7), baslik, fill=(255, 255, 255), font=_font(15))
    img.save(yol, "JPEG", quality=88)
