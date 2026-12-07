import math

from fastapi import Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..hatalar import ApiHatasi
from ..semalar import HataYaniti

MAKS_BOYUT = 100


class Sayfalama:
    def __init__(
        self,
        sayfa: int = Query(1, description="1'den başlayan sayfa numarası"),
        boyut: int = Query(20, description="Sayfadaki kayıt sayısı (en fazla 100; büyük değerler 100'e indirilir)"),
    ):
        if sayfa < 1:
            raise ApiHatasi(422, "sayfa 1 ya da daha büyük olmalı")
        if boyut < 1:
            raise ApiHatasi(422, "boyut 1 ya da daha büyük olmalı")
        self.sayfa = sayfa
        self.boyut = min(boyut, MAKS_BOYUT)

    def uygula(self, db: Session, sorgu, donustur=lambda x: x) -> dict:
        toplam = db.scalar(select(func.count()).select_from(sorgu.order_by(None).subquery()))
        ogeler = db.scalars(sorgu.offset((self.sayfa - 1) * self.boyut).limit(self.boyut)).all()
        return {
            "ogeler": [donustur(o) for o in ogeler],
            "toplam": toplam,
            "sayfa": self.sayfa,
            "boyut": self.boyut,
            "sayfa_sayisi": math.ceil(toplam / self.boyut) if toplam else 0,
        }


def hata_yanitlari(*kodlar: int) -> dict:
    aciklama = {
        400: "Bozuk istek (ör. geçersiz JSON)", 401: "Token yok ya da geçersiz", 403: "Rol yetkisi yok",
        404: "Kayıt bulunamadı", 409: "Çakışma (ör. analiz henüz tamamlanmadı)", 413: "Dosya 100 MB'tan büyük",
        415: "Desteklenmeyen dosya türü", 422: "Doğrulama hatası", 429: "Çok fazla hatalı giriş denemesi",
        503: "Veritabanı ya da Redis erişilemiyor",
    }
    return {k: {"model": HataYaniti, "description": aciklama.get(k, "Hata")} for k in kodlar}
