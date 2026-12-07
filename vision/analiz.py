"""Videoyu kare kare işler: tespit → izleme → iz satırları + önizleme karesi."""
from __future__ import annotations

import logging
import math
import os
import time
from collections import defaultdict

import cv2
import numpy as np

from izleyici import Izleyici
from tespit import Tespitci

log = logging.getLogger("vision")

RENKLER = [(71, 99, 255), (225, 105, 65), (113, 179, 60), (238, 130, 238), (0, 165, 255),
           (209, 206, 0), (0, 215, 255), (133, 21, 199)]


class VideoHatasi(ValueError):
    pass


def videoyu_analiz_et(tespitci: Tespitci, video_yolu: str, cizgi: list[float], kamera_w: int, kamera_h: int,
                      onizleme_yolu: str | None) -> dict:
    cap = cv2.VideoCapture(video_yolu)
    if not cap.isOpened():
        raise VideoHatasi("video açılamadı")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    if not math.isfinite(fps) or fps <= 0 or fps > 240:
        fps = 25.0
    vw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    vh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    hedef_fps = float(os.getenv("VISION_HEDEF_FPS", "12"))
    adim = max(1, round(fps / hedef_fps))
    # Kare başına kaç işlenmiş kare görülmezse iz kapanır (~1,5 sn)
    izleyici = Izleyici(kayip_kare=max(3, int(1.5 * fps)))
    sx, sy = kamera_w / max(vw, 1), kamera_h / max(vh, 1)  # video → kamera koordinatı

    satirlar: list[dict] = []
    yollar: dict[int, list] = defaultdict(list)
    en_iyi = (-1, None, [], [])  # (aktif iz sayısı, kare, eşleşmeler, insanlar)
    kare_no = -1
    bas = time.perf_counter()
    while True:
        ok = cap.grab()
        if not ok:
            break
        kare_no += 1
        if kare_no % adim:
            continue
        ok, kare = cap.retrieve()
        if not ok:
            break
        araclar, insanlar = tespitci.tespit_et(kare)
        eslesmeler = izleyici.guncelle(araclar, kare_no)
        for iz, t in eslesmeler:
            cx, cy = t.merkez
            satirlar.append({"kare": kare_no, "iz_kimligi": iz.kimlik, "arac_turu": t.tur,
                             "x": round(cx * sx, 2), "y": round(cy * sy, 2)})
            yollar[iz.kimlik].append((int(cx), int(cy)))
        if onizleme_yolu and len(eslesmeler) > en_iyi[0]:
            en_iyi = (len(eslesmeler), kare.copy(), [(iz.kimlik, t) for iz, t in eslesmeler], insanlar)
    cap.release()
    if kare_no < 0:
        raise VideoHatasi("videoda okunabilir kare yok")

    sure = time.perf_counter() - bas
    log.info("video işlendi: %s kare (adım %s), %.1f sn, %s iz", kare_no + 1, adim, sure, len(yollar))

    onizleme = None
    if onizleme_yolu and en_iyi[1] is not None:
        onizleme_ciz(onizleme_yolu, en_iyi[1], en_iyi[2], en_iyi[3], yollar, cizgi, 1 / sx, 1 / sy, len(yollar))
        onizleme = onizleme_yolu
    return {"fps": fps, "kare_sayisi": kare_no + 1, "genislik": vw, "yukseklik": vh, "izler": satirlar,
            "iz_sayisi": len(yollar), "islem_suresi_sn": round(sure, 2), "onizleme_yolu": onizleme}


def onizleme_ciz(yol, kare, eslesmeler, insanlar, yollar, cizgi, kx, ky, iz_sayisi):
    img = kare.copy()
    # Kişisel veri: insanlar (yüzler) bulanıklaştırılır
    for t in insanlar:
        x1, y1, x2, y2 = [int(max(0, v)) for v in (t.x1, t.y1, t.x2, t.y2)]
        if x2 > x1 and y2 > y1:
            img[y1:y2, x1:x2] = cv2.GaussianBlur(img[y1:y2, x1:x2], (0, 0), 12)
    for kimlik, yol_ in yollar.items():
        renk = RENKLER[kimlik % len(RENKLER)]
        if len(yol_) > 1:
            cv2.polylines(img, [np.array(yol_, np.int32)], False, renk, 1, cv2.LINE_AA)
    for kimlik, t in eslesmeler:
        renk = RENKLER[kimlik % len(RENKLER)]
        cv2.rectangle(img, (int(t.x1), int(t.y1)), (int(t.x2), int(t.y2)), renk, 2)
        cv2.putText(img, f"#{kimlik} {t.tur}", (int(t.x1), max(12, int(t.y1) - 4)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, renk, 1, cv2.LINE_AA)
    x1, y1, x2, y2 = cizgi[0] * kx, cizgi[1] * ky, cizgi[2] * kx, cizgi[3] * ky
    cv2.line(img, (int(x1), int(y1)), (int(x2), int(y2)), (0, 230, 255), 3, cv2.LINE_AA)
    dx, dy = x2 - x1, y2 - y1
    uz = math.hypot(dx, dy) or 1
    nx, ny = dy / uz, -dx / uz
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    for etiket, isaret in (("A", 1), ("B", -1)):
        cv2.putText(img, etiket, (int(mx + nx * 22 * isaret) - 7, int(my + ny * 22 * isaret) + 7),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 230, 255), 2, cv2.LINE_AA)
    cv2.rectangle(img, (0, 0), (img.shape[1], 22), (0, 0, 0), -1)
    cv2.putText(img, f"Toplam iz: {iz_sayisi}  |  sari cizgi: sayim cizgisi", (6, 16),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.imwrite(yol, img, [cv2.IMWRITE_JPEG_QUALITY, 88])
