"""Basit ByteTrack benzeri izleyici (Kalman yerine sabit hız tahmini).

1. Mevcut izlerin kutuları son hızlarıyla bir sonraki kareye taşınır.
2. Yüksek skorlu tespitler IoU ile izlere eşlenir.
3. Eşlenmeyen izler düşük skorlu tespitlerle ikinci kez eşlenir (örtülen araçlar kopmasın).
4. Eşlenmeyen yüksek skorlu tespitlerden yeni iz açılır.
5. Belirli sayıda kare görülmeyen iz kapanır.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from tespit import Tespit


def iou_matrisi(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    kesisim = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    alan_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    alan_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return kesisim / (alan_a[:, None] + alan_b[None, :] - kesisim + 1e-9)


def merkez_yakinligi(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """1 - (merkez uzaklığı / izin boyutu). Uzaklık kutu boyutunun 1 katını aşarsa negatif (eşlenmez)."""
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    ca = np.stack([(a[:, 0] + a[:, 2]) / 2, (a[:, 1] + a[:, 3]) / 2], 1)
    cb = np.stack([(b[:, 0] + b[:, 2]) / 2, (b[:, 1] + b[:, 3]) / 2], 1)
    olcek = np.sqrt(np.clip((a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]), 1, None))
    d = np.linalg.norm(ca[:, None, :] - cb[None, :, :], axis=2)
    # boyut oranı çok farklıysa eşleme
    alan_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    alan_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    oran = np.minimum(alan_a[:, None], alan_b[None, :]) / np.maximum(alan_a[:, None], alan_b[None, :]).clip(1)
    sonuc = 1 - d / olcek[:, None]
    sonuc[oran < 0.4] = -1
    return sonuc


def _acgozlu_esle(benzerlik: np.ndarray, esik: float):
    eslesmeler = []
    if benzerlik.size == 0:
        return eslesmeler
    b = benzerlik.copy()
    while True:
        i, j = np.unravel_index(np.argmax(b), b.shape)
        if b[i, j] <= esik:
            break
        eslesmeler.append((i, j))
        b[i, :] = -1
        b[:, j] = -1
    return eslesmeler


@dataclass
class Iz:
    kimlik: int
    kutu: np.ndarray
    hiz: np.ndarray = field(default_factory=lambda: np.zeros(4))
    son_kare: int = 0
    vurus: int = 1
    turler: Counter = field(default_factory=Counter)

    def tahmin(self, kare: int) -> np.ndarray:
        return self.kutu + self.hiz * (kare - self.son_kare)

    def guncelle(self, t: Tespit, kare: int) -> None:
        yeni = np.array([t.x1, t.y1, t.x2, t.y2])
        fark = max(1, kare - self.son_kare)
        self.hiz = 0.6 * self.hiz + 0.4 * (yeni - self.kutu) / fark
        self.kutu = yeni
        self.son_kare = kare
        self.vurus += 1
        self.turler[t.tur] += t.skor


class Izleyici:
    def __init__(self, yuksek_skor=0.4, yeni_iz_skor=0.35, iou_esik=0.2, dusuk_iou_esik=0.3, kayip_kare=15):
        self.yuksek_skor = yuksek_skor
        self.yeni_iz_skor = yeni_iz_skor
        self.iou_esik = iou_esik
        self.dusuk_iou_esik = dusuk_iou_esik
        self.kayip_kare = kayip_kare
        self.izler: list[Iz] = []
        self._sonraki = 1

    def guncelle(self, tespitler: list[Tespit], kare: int) -> list[tuple[Iz, Tespit]]:
        """Bu karede eşlenen (iz, tespit) çiftlerini döner."""
        self.izler = [i for i in self.izler if kare - i.son_kare <= self.kayip_kare]
        yuksek = [t for t in tespitler if t.skor >= self.yuksek_skor]
        dusuk = [t for t in tespitler if t.skor < self.yuksek_skor]
        tahminler = np.array([i.tahmin(kare) for i in self.izler]).reshape(-1, 4)
        sonuc: list[tuple[Iz, Tespit]] = []

        def _kutular(ts):
            return np.array([[t.x1, t.y1, t.x2, t.y2] for t in ts]).reshape(-1, 4)

        eslesen_iz, eslesen_yuksek = set(), set()
        for i, j in _acgozlu_esle(iou_matrisi(tahminler, _kutular(yuksek)), self.iou_esik):
            self.izler[i].guncelle(yuksek[j], kare)
            sonuc.append((self.izler[i], yuksek[j]))
            eslesen_iz.add(i)
            eslesen_yuksek.add(j)

        # IoU tutmayan hızlı araçlar için merkez uzaklığına göre ikinci eşleme
        kalan = [i for i in range(len(self.izler)) if i not in eslesen_iz]
        kalan_y = [j for j in range(len(yuksek)) if j not in eslesen_yuksek]
        if kalan and kalan_y:
            yakinlik = merkez_yakinligi(tahminler[kalan], _kutular([yuksek[j] for j in kalan_y]))
            for a, b in _acgozlu_esle(yakinlik, 0.0):
                iz, j = self.izler[kalan[a]], kalan_y[b]
                iz.guncelle(yuksek[j], kare)
                sonuc.append((iz, yuksek[j]))
                eslesen_iz.add(kalan[a])
                eslesen_yuksek.add(j)

        kalan = [i for i in range(len(self.izler)) if i not in eslesen_iz]
        if kalan and dusuk:
            for a, j in _acgozlu_esle(iou_matrisi(tahminler[kalan], _kutular(dusuk)), self.dusuk_iou_esik):
                iz = self.izler[kalan[a]]
                iz.guncelle(dusuk[j], kare)
                sonuc.append((iz, dusuk[j]))

        for j, t in enumerate(yuksek):
            if j in eslesen_yuksek or t.skor < self.yeni_iz_skor:
                continue
            yeni = Iz(self._sonraki, np.array([t.x1, t.y1, t.x2, t.y2]), son_kare=kare)
            yeni.turler[t.tur] += t.skor
            self._sonraki += 1
            self.izler.append(yeni)
            sonuc.append((yeni, t))
        return sonuc
