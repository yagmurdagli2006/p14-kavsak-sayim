import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db import get_db
from ..guvenlik import (
    HERKES,
    hatali_deneme_ekle,
    hatali_deneme_sayisi,
    hatali_denemeleri_sifirla,
    istemci_ip,
    mevcut_kullanici,
    parola_dogru,
    parola_ozeti,
    rol_gerekli,
    sahte_kontrol,
    token_uret,
)
from ..config import ayarlar
from ..hatalar import ApiHatasi
from ..models import Kullanici
from ..semalar import RolIstegi, GirisIstegi, KayitIstegi, KullaniciYaniti, TokenYaniti, sayfa_semasi
from .ortak import Sayfalama, hata_yanitlari

log = logging.getLogger("kavsak")
router = APIRouter(prefix="/api", tags=["Kimlik ve kullanıcılar"])


@router.post("/auth/kayit", status_code=201, response_model=KullaniciYaniti,
             responses=hata_yanitlari(400, 409, 422),
             summary="Kayıt ol (rol: operator ya da planlamaci; yönetici seed ile oluşturulur)")
def kayit(istek: KayitIstegi, db: Session = Depends(get_db)):
    k = Kullanici(kullanici_adi=istek.kullanici_adi, parola=parola_ozeti(istek.parola), rol=istek.rol)
    db.add(k)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiHatasi(409, "bu kullanıcı adı zaten kayıtlı")
    log.info("yeni kullanıcı: %s (%s)", k.kullanici_adi, k.rol)
    return k


@router.post("/auth/giris", response_model=TokenYaniti, responses=hata_yanitlari(400, 401, 422, 429),
             summary="Giriş yap ve JWT token al (aynı kullanıcı için dakikada 5 hatalı denemeden sonra 429)")
def giris(istek: GirisIstegi, request: Request, db: Session = Depends(get_db)):
    a = ayarlar()
    ad = istek.kullanici_adi
    sinir_basligi = {"Retry-After": str(a.GIRIS_DENEME_PENCERE_SN)}
    if hatali_deneme_sayisi(ad) >= a.GIRIS_DENEME_SINIRI:
        raise ApiHatasi(429, "çok fazla hatalı giriş denemesi, bir dakika sonra tekrar deneyin", sinir_basligi)

    k = db.scalar(select(Kullanici).where(Kullanici.kullanici_adi == ad))
    if k is None:
        sahte_kontrol(istek.parola)
        dogru = False
    else:
        dogru = parola_dogru(istek.parola, k.parola)
    if not dogru:
        sayi = hatali_deneme_ekle(ad)
        log.warning("hatalı giriş: kullanıcı=%s ip=%s deneme=%s", ad, istemci_ip(request), sayi)
        if sayi > a.GIRIS_DENEME_SINIRI:
            raise ApiHatasi(429, "çok fazla hatalı giriş denemesi, bir dakika sonra tekrar deneyin", sinir_basligi)
        raise ApiHatasi(401, "kullanıcı adı ya da parola hatalı")

    hatali_denemeleri_sifirla(ad)
    token, sure = token_uret(k)
    return {"token": token, "token_turu": "bearer", "sure_sn": sure, "kullanici": k}


@router.get("/auth/ben", response_model=KullaniciYaniti, responses=hata_yanitlari(401),
            summary="Token sahibinin bilgileri")
def ben(k: Kullanici = Depends(mevcut_kullanici)):
    return k


@router.get("/kullanicilar", response_model=sayfa_semasi(KullaniciYaniti), responses=hata_yanitlari(401, 403),
            summary="Kullanıcıları listele (yalnızca yönetici)")
def kullanicilar(sf: Sayfalama = Depends(), db: Session = Depends(get_db),
                 _: Kullanici = Depends(rol_gerekli("yonetici"))):
    return sf.uygula(db, select(Kullanici).order_by(Kullanici.id), KullaniciYaniti.model_validate)


@router.put("/kullanicilar/{kullanici_id}/rol", response_model=KullaniciYaniti,
            responses=hata_yanitlari(400, 401, 403, 404, 422),
            summary="Kullanıcının rolünü değiştir (yalnızca yönetici)")
def rol_degistir(kullanici_id: int, govde: RolIstegi, db: Session = Depends(get_db),
                 _: Kullanici = Depends(rol_gerekli("yonetici"))):
    rol = govde.rol
    k = db.get(Kullanici, kullanici_id)
    if k is None:
        raise ApiHatasi(404, "kullanıcı bulunamadı")
    k.rol = rol
    db.commit()
    return k


_ = HERKES
