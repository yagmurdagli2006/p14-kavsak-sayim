"""YOLOX (ONNX, CPU) ile araç tespiti.

Model: YOLOX-S, Megvii (Apache-2.0), COCO üzerinde önceden eğitilmiş.
Kaynak: https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0
Model dosyası imaj oluşturulurken indirilir; depoya commit edilmez.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import cv2
import numpy as np
import onnxruntime as ort

# COCO sınıf numarası → Türkçe araç türü
ARAC_SINIFLARI = {1: "bisiklet", 2: "otomobil", 3: "motosiklet", 5: "otobus", 7: "kamyon"}
INSAN = 0


@dataclass
class Tespit:
    x1: float
    y1: float
    x2: float
    y2: float
    skor: float
    tur: str

    @property
    def merkez(self):
        return (self.x1 + self.x2) / 2, (self.y1 + self.y2) / 2


class Tespitci:
    def __init__(self, model_yolu: str, giris: int = 640, dusuk_skor: float = 0.1, nms: float = 0.5):
        secenek = ort.SessionOptions()
        secenek.intra_op_num_threads = int(os.getenv("ONNX_IS_PARCACIGI", "0")) or 0
        secenek.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.oturum = ort.InferenceSession(model_yolu, secenek, providers=["CPUExecutionProvider"])
        girdi = self.oturum.get_inputs()[0]
        self.giris_adi = girdi.name
        self.giris = girdi.shape[2] if isinstance(girdi.shape[2], int) else giris
        self.dusuk_skor = dusuk_skor
        self.nms = nms
        self._izgara, self._adim = self._izgara_olustur(giris)

    @staticmethod
    def _izgara_olustur(boyut: int):
        izgaralar, adimlar = [], []
        for adim in (8, 16, 32):
            n = boyut // adim
            xv, yv = np.meshgrid(np.arange(n), np.arange(n))
            izgaralar.append(np.stack((xv, yv), 2).reshape(1, -1, 2))
            adimlar.append(np.full((1, n * n, 1), adim))
        return np.concatenate(izgaralar, 1), np.concatenate(adimlar, 1)

    def _on_isle(self, kare: np.ndarray):
        h, w = kare.shape[:2]
        r = min(self.giris / h, self.giris / w)
        yeni = cv2.resize(kare, (int(w * r), int(h * r)), interpolation=cv2.INTER_LINEAR)
        tuval = np.full((self.giris, self.giris, 3), 114, dtype=np.uint8)
        tuval[: yeni.shape[0], : yeni.shape[1]] = yeni
        return tuval.transpose(2, 0, 1)[None].astype(np.float32), r

    def tespit_et(self, kare: np.ndarray) -> tuple[list[Tespit], list[Tespit]]:
        """(araçlar, insanlar) döner. Araç sınıfları arasında sınıftan bağımsız NMS uygulanır."""
        girdi, r = self._on_isle(kare)
        cikti = self.oturum.run(None, {self.giris_adi: girdi})[0][0]
        cikti[:, :2] = (cikti[:, :2] + self._izgara[0]) * self._adim[0]
        cikti[:, 2:4] = np.exp(cikti[:, 2:4]) * self._adim[0]

        siniflar = cikti[:, 5:]
        sinif = siniflar.argmax(1)
        skor = cikti[:, 4] * siniflar[np.arange(len(sinif)), sinif]
        maske = skor >= self.dusuk_skor
        if not maske.any():
            return [], []
        kutular, skor, sinif = cikti[maske, :4], skor[maske], sinif[maske]
        xyxy = np.empty_like(kutular)
        xyxy[:, 0] = (kutular[:, 0] - kutular[:, 2] / 2) / r
        xyxy[:, 1] = (kutular[:, 1] - kutular[:, 3] / 2) / r
        xyxy[:, 2] = (kutular[:, 0] + kutular[:, 2] / 2) / r
        xyxy[:, 3] = (kutular[:, 1] + kutular[:, 3] / 2) / r

        araclar, insanlar = [], []
        arac_maske = np.isin(sinif, list(ARAC_SINIFLARI))
        for hedef, m in ((araclar, arac_maske), (insanlar, sinif == INSAN)):
            if not m.any():
                continue
            b, s, c = xyxy[m], skor[m], sinif[m]
            xywh = np.stack([b[:, 0], b[:, 1], b[:, 2] - b[:, 0], b[:, 3] - b[:, 1]], 1)
            secilen = cv2.dnn.NMSBoxes(xywh.tolist(), s.tolist(), self.dusuk_skor, self.nms)
            for i in np.array(secilen).flatten():
                hedef.append(Tespit(*map(float, b[i]), float(s[i]),
                                    ARAC_SINIFLARI.get(int(c[i]), "insan")))
        return araclar, insanlar
