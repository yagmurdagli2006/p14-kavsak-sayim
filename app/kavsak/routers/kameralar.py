from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import onbellek
from ..db import get_db
from ..guvenlik import HERKES, YAZABILEN, rol_gerekli
from ..hatalar import ApiHatasi
from ..models import Kamera, Kullanici
from ..rapor import kamera_raporu
from ..semalar import ORNEK_RAPOR, CizgiSemasi, KameraGuncelle, KameraIstegi, KameraYaniti, sayfa_semasi
from .ortak import Sayfalama, hata_yanitlari

router = APIRouter(prefix="/api/kameralar", tags=["Kameralar ve rapor"])


def kamera_json(k: Kamera) -> dict:
    return KameraYaniti(
        id=k.id, ad=k.ad, konum=k.konum, genislik=k.genislik, yukseklik=k.yukseklik,
        cizgi=CizgiSemasi(x1=k.cizgi_x1, y1=k.cizgi_y1, x2=k.cizgi_x2, y2=k.cizgi_y2),
        olusturma=k.olusturma,
    ).model_dump(mode="json")


def cizgi_dogrula(c: CizgiSemasi, genislik: int, yukseklik: int) -> None:
    """Kural 3: çizgi noktalarından biri görüntü sınırları dışındaysa 422."""
    for ad, x, y in (("1", c.x1, c.y1), ("2", c.x2, c.y2)):
        if not (0 <= x <= genislik and 0 <= y <= yukseklik):
            raise ApiHatasi(422, f"sayım çizgisinin {ad}. noktası ({x:g}, {y:g}) görüntü sınırlarının "
                                 f"(0..{genislik}, 0..{yukseklik}) dışında")
    if c.x1 == c.x2 and c.y1 == c.y2:
        raise ApiHatasi(422, "sayım çizgisinin iki noktası aynı olamaz")


def kamera_bul(db: Session, kamera_id: int) -> Kamera:
    k = db.get(Kamera, kamera_id)
    if k is None:
        raise ApiHatasi(404, "kamera bulunamadı")
    return k


@router.post("", status_code=201, response_model=KameraYaniti, responses=hata_yanitlari(400, 401, 403, 422),
             summary="Kamera ekle (operatör, yönetici)")
def kamera_ekle(istek: KameraIstegi, db: Session = Depends(get_db),
                _: Kullanici = Depends(rol_gerekli(*YAZABILEN))):
    cizgi_dogrula(istek.cizgi, istek.genislik, istek.yukseklik)
    k = Kamera(ad=istek.ad, konum=istek.konum, genislik=istek.genislik, yukseklik=istek.yukseklik,
               cizgi_x1=istek.cizgi.x1, cizgi_y1=istek.cizgi.y1, cizgi_x2=istek.cizgi.x2, cizgi_y2=istek.cizgi.y2)
    db.add(k)
    db.commit()
    return JSONResponse(kamera_json(k), status_code=201)


@router.get("", response_model=sayfa_semasi(KameraYaniti), responses=hata_yanitlari(401, 422),
            summary="Kameraları listele (sayfalı)")
def kameralar(sf: Sayfalama = Depends(), db: Session = Depends(get_db),
              _: Kullanici = Depends(rol_gerekli(*HERKES))):
    return sf.uygula(db, select(Kamera).order_by(Kamera.id), kamera_json)


@router.get("/{kamera_id}", response_model=KameraYaniti, responses=hata_yanitlari(401, 404),
            summary="Kamera ayrıntısı")
def kamera(kamera_id: int, db: Session = Depends(get_db), _: Kullanici = Depends(rol_gerekli(*HERKES))):
    return kamera_json(kamera_bul(db, kamera_id))


@router.put("/{kamera_id}", response_model=KameraYaniti, responses=hata_yanitlari(400, 401, 403, 404, 422),
            summary="Kamerayı ya da sayım çizgisini güncelle (operatör, yönetici; planlamacı 403)")
@router.patch("/{kamera_id}", response_model=KameraYaniti, include_in_schema=False)
def kamera_guncelle(kamera_id: int, istek: KameraGuncelle, db: Session = Depends(get_db),
                    _: Kullanici = Depends(rol_gerekli(*YAZABILEN))):
    k = kamera_bul(db, kamera_id)
    genislik = istek.genislik or k.genislik
    yukseklik = istek.yukseklik or k.yukseklik
    cizgi = istek.cizgi or CizgiSemasi(x1=k.cizgi_x1, y1=k.cizgi_y1, x2=k.cizgi_x2, y2=k.cizgi_y2)
    cizgi_dogrula(cizgi, genislik, yukseklik)
    if istek.ad is not None:
        k.ad = istek.ad
    if istek.konum is not None:
        k.konum = istek.konum
    k.genislik, k.yukseklik = genislik, yukseklik
    k.cizgi_x1, k.cizgi_y1, k.cizgi_x2, k.cizgi_y2 = cizgi.x1, cizgi.y1, cizgi.x2, cizgi.y2
    db.commit()
    onbellek.kamera_raporlarini_sil(k.id)
    return kamera_json(k)


@router.delete("/{kamera_id}", status_code=200, responses=hata_yanitlari(401, 403, 404),
               summary="Kamerayı ve analizlerini sil (yalnızca yönetici)")
def kamera_sil(kamera_id: int, db: Session = Depends(get_db), _: Kullanici = Depends(rol_gerekli("yonetici"))):
    k = kamera_bul(db, kamera_id)
    db.delete(k)
    db.commit()
    onbellek.kamera_raporlarini_sil(kamera_id)
    return {"silindi": kamera_id}


@router.get("/{kamera_id}/rapor", responses={
    200: {"description": "Rapor. X-Cache başlığı HIT ya da MISS.", "content": {"application/json": {
        "example": {**{k: v for k, v in ORNEK_RAPOR.items() if k not in ("analiz_id", "araclar", "durum", "iz_sayisi")},
                    "tarih": "2026-12-24", "dilim_dk": 5}}}},
    **hata_yanitlari(401, 404, 422)},
    summary="Kamera raporu: 5 dakikalık dilimlerde türe ve yöne göre araç sayısı, günün en yoğun saati (önbellekli)")
def rapor(kamera_id: int,
          tarih: date | None = Query(None, description="YYYY-AA-GG; verilmezse bütün günler"),
          db: Session = Depends(get_db), _: Kullanici = Depends(rol_gerekli(*HERKES))):
    anahtar = f"rapor:kamera:{kamera_id}:{tarih.isoformat() if tarih else 'tumu'}"
    veri = onbellek.oku(anahtar)
    if veri is not None:
        return JSONResponse(veri, headers={"X-Cache": "HIT"})
    kamera_bul(db, kamera_id)
    veri = kamera_raporu(db, kamera_id, tarih)
    onbellek.yaz(anahtar, veri)
    return JSONResponse(veri, headers={"X-Cache": "MISS"})
