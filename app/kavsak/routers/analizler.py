import hashlib
import logging
import os
import re
import shutil
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import onbellek
from ..config import ayarlar
from ..db import get_db
from ..guvenlik import HERKES, YAZABILEN, rol_gerekli
from ..hatalar import ApiHatasi
from ..izler import IzDosyasiHatasi, iz_dosyasi_coz, zaman_coz
from ..kuyruk import analizi_kuyruga_ekle
from ..models import Analiz, Kamera, Kullanici
from ..mp4 import mp4_mu, mp4_suresi
from ..rapor import analiz_raporu
from ..semalar import ORNEK_RAPOR, AnalizYaniti, sayfa_semasi
from .ortak import Sayfalama, hata_yanitlari

log = logging.getLogger("kavsak")
router = APIRouter(prefix="/api", tags=["Video ve analizler"])

JSON_TURLERI = {"application/json", "application/x-ndjson", "application/jsonl", "text/json"}
VIDEO_TURLERI = {"video/mp4", "application/mp4"}


def analiz_json(a: Analiz) -> dict:
    return AnalizYaniti(
        id=a.id, kamera_id=a.kamera_id, tur=a.tur, dosya_adi=a.dosya_adi, sha256=a.sha256, boyut=a.boyut,
        sure_sn=a.sure_sn, durum=a.durum, hata_mesaji=a.hata_mesaji, toplam_arac=a.toplam_arac,
        iz_sayisi=a.iz_sayisi, vision_modu=a.vision_modu,
        onizleme_var=bool(a.onizleme_yolu and os.path.exists(a.onizleme_yolu)),
        olusturma=a.olusturma, baslama=a.baslama, bitis=a.bitis,
    ).model_dump(mode="json")


def _dizin(alt: str) -> str:
    d = os.path.join(ayarlar().MEDYA_DIZINI, alt)
    os.makedirs(d, exist_ok=True)
    return d


async def _diske_yaz(dosya: UploadFile, hedef: str) -> tuple[str, int]:
    """Parça parça yazar; boyut sınırı aşılırsa 413 (yükleme yarıda kesilir)."""
    sinir = ayarlar().DOSYA_MAKS_BAYT
    ozet = hashlib.sha256()
    boyut = 0
    with open(hedef, "wb") as f:
        while parca := await dosya.read(1024 * 1024):
            boyut += len(parca)
            if boyut > sinir:
                f.close()
                os.remove(hedef)
                raise ApiHatasi(413, f"dosya en fazla {ayarlar().DOSYA_MAKS_MB} MB olabilir")
            ozet.update(parca)
            f.write(parca)
    return ozet.hexdigest(), boyut


def _dosya_turu(ad: str, icerik_turu: str, bas: bytes) -> str:
    ad = ad.lower()
    icerik_turu = (icerik_turu or "").split(";")[0].strip().lower()
    if ad.endswith((".json", ".jsonl", ".ndjson")) or icerik_turu in JSON_TURLERI:
        return "iz"
    if ad.endswith(".mp4") or icerik_turu in VIDEO_TURLERI:
        if not mp4_mu(bas):
            raise ApiHatasi(415, "dosya MP4 değil (yalnızca MP4 video ya da izler.json kabul edilir)")
        return "video"
    raise ApiHatasi(415, "desteklenmeyen dosya türü: yalnızca MP4 video ya da izler.json kabul edilir")


@router.post(
    "/kameralar/{kamera_id}/analizler",
    status_code=202,
    response_model=AnalizYaniti,
    responses={200: {"model": AnalizYaniti, "description": "Aynı dosya (SHA-256) daha önce yüklenmiş: "
                                                          "yeni analiz açılmaz, mevcut analiz döner"},
               202: {"description": "Analiz kuyruğa alındı"},
               **hata_yanitlari(401, 403, 404, 413, 415, 422)},
    summary="MP4 video ya da izler.json yükle → analiz kuyruğa girer (202)",
    description=(
        "multipart/form-data ile `dosya` alanında MP4 (en fazla 100 MB ve VIDEO_MAKS_SN saniye) ya da "
        "izler.json gönderin. MP4 dışı video 415, 100 MB üstü 413, uzun video 422, biçimi bozuk iz dosyası 422. "
        "Videolar için isteğe bağlı `baslangic_zamani` (ISO 8601) alanı videonun kayıt başlangıcıdır."
    ),
)
async def yukle(
    kamera_id: int,
    request: Request,
    dosya: UploadFile = File(..., description="MP4 video ya da izler.json"),
    baslangic_zamani: str | None = Form(None, description="Video için kayıt başlangıcı, ör. 2026-12-24T10:00:00+03:00"),
    db: Session = Depends(get_db),
    kullanici: Kullanici = Depends(rol_gerekli(*YAZABILEN)),
):
    a = ayarlar()
    kamera = db.get(Kamera, kamera_id)
    if kamera is None:
        raise ApiHatasi(404, "kamera bulunamadı")
    ad = os.path.basename(dosya.filename or "dosya")[:200] or "dosya"
    bas = await dosya.read(64)
    await dosya.seek(0)
    tur = _dosya_turu(ad, dosya.content_type, bas)

    gecici = os.path.join(_dizin("gecici"), uuid.uuid4().hex)
    sha, boyut = await _diske_yaz(dosya, gecici)
    try:
        sure = None
        bas_zaman = None
        if tur == "video":
            with open(gecici, "rb") as f:
                sure = mp4_suresi(f, boyut)
            if sure is None:
                m = re.search(r"(\d+(?:\.\d+)?)\s*sn", ad.lower())
                if a.VISION_MODU != "gercek":
                    sure = float(m.group(1)) if m else None  # sahte modda süre dosya adından okunabilir
                else:
                    raise ApiHatasi(422, "video süresi okunamadı (geçerli bir MP4 değil)")
            if sure is not None and sure > a.VIDEO_MAKS_SN:
                raise ApiHatasi(422, f"video en fazla {a.VIDEO_MAKS_SN:g} saniye olabilir (bu video {sure:.1f} sn)")
            if baslangic_zamani:
                try:
                    bas_zaman = zaman_coz(baslangic_zamani)
                except IzDosyasiHatasi as e:
                    raise ApiHatasi(422, str(e))
            else:
                bas_zaman = datetime.now(timezone.utc)
        else:
            with open(gecici, "rb") as f:
                try:
                    veri = iz_dosyasi_coz(f.read())
                except IzDosyasiHatasi as e:
                    raise ApiHatasi(422, f"iz dosyası biçimi bozuk: {e}")
            bas_zaman = veri["baslangic_zamani"]

        # Kural 5: aynı dosya (SHA-256) ikinci kez → mevcut analiz, 200
        mevcut = db.scalar(select(Analiz).where(Analiz.kamera_id == kamera_id, Analiz.sha256 == sha))
        if mevcut is not None:
            return JSONResponse(analiz_json(mevcut), status_code=200)

        hedef_dizin = _dizin("videolar" if tur == "video" else "izler")
        hedef = os.path.join(hedef_dizin, f"{sha}{'.mp4' if tur == 'video' else '.json'}")
        shutil.move(gecici, hedef)
        analiz = Analiz(kamera_id=kamera_id, tur=tur, dosya_adi=ad, dosya_yolu=hedef, sha256=sha, boyut=boyut,
                        sure_sn=sure, baslangic_zamani=bas_zaman, durum="kuyrukta", olusturan_id=kullanici.id)
        db.add(analiz)
        try:
            db.commit()
        except IntegrityError:  # eşzamanlı iki yükleme
            db.rollback()
            mevcut = db.scalar(select(Analiz).where(Analiz.kamera_id == kamera_id, Analiz.sha256 == sha))
            return JSONResponse(analiz_json(mevcut), status_code=200)
    finally:
        if os.path.exists(gecici):
            os.remove(gecici)

    log.info("analiz %s oluşturuldu: kamera=%s tür=%s dosya=%s", analiz.id, kamera_id, tur, ad)
    analizi_kuyruga_ekle(analiz.id)
    db.refresh(analiz)
    return JSONResponse(analiz_json(analiz), status_code=202,
                        headers={"Location": f"/api/analizler/{analiz.id}"})


@router.get("/analizler", response_model=sayfa_semasi(AnalizYaniti), responses=hata_yanitlari(401, 422),
            summary="Analizleri listele (sayfalı; kamera_id ve durum ile süzülebilir)")
def analizler(sf: Sayfalama = Depends(), kamera_id: int | None = None,
              durum: str | None = Query(None, description="kuyrukta | isleniyor | tamamlandi | hata"),
              db: Session = Depends(get_db), _: Kullanici = Depends(rol_gerekli(*HERKES))):
    sorgu = select(Analiz).order_by(Analiz.id.desc())
    if kamera_id is not None:
        sorgu = sorgu.where(Analiz.kamera_id == kamera_id)
    if durum is not None:
        sorgu = sorgu.where(Analiz.durum == durum)
    return sf.uygula(db, sorgu, analiz_json)


def analiz_bul(db: Session, analiz_id: int) -> Analiz:
    a = db.get(Analiz, analiz_id)
    if a is None:
        raise ApiHatasi(404, "analiz bulunamadı")
    return a


@router.get("/analizler/{analiz_id}", response_model=AnalizYaniti, responses=hata_yanitlari(401, 404),
            summary="Analiz durumu: kuyrukta → isleniyor → tamamlandi | hata")
def analiz(analiz_id: int, db: Session = Depends(get_db), _: Kullanici = Depends(rol_gerekli(*HERKES))):
    return analiz_json(analiz_bul(db, analiz_id))


@router.get("/analizler/{analiz_id}/rapor",
            responses={200: {"description": "Analiz raporu (X-Cache: HIT | MISS)",
                             "content": {"application/json": {"example": ORNEK_RAPOR}}},
                       **hata_yanitlari(401, 404, 409)},
            summary="Analiz raporu: toplam, yön ve türe göre sayım (tamamlanmamış analiz 409)")
def analiz_rapor(analiz_id: int, db: Session = Depends(get_db), _: Kullanici = Depends(rol_gerekli(*HERKES))):
    anahtar = f"rapor:analiz:{analiz_id}"
    veri = onbellek.oku(anahtar)
    if veri is not None:
        return JSONResponse(veri, headers={"X-Cache": "HIT"})
    a = analiz_bul(db, analiz_id)
    if a.durum != "tamamlandi":
        ek = f": {a.hata_mesaji}" if a.durum == "hata" and a.hata_mesaji else ""
        raise ApiHatasi(409, f"analiz henüz tamamlanmadı (durum: {a.durum}){ek}")
    veri = analiz_raporu(db, a)
    onbellek.yaz(anahtar, veri)
    return JSONResponse(veri, headers={"X-Cache": "MISS"})


@router.get("/analizler/{analiz_id}/onizleme",
            responses={200: {"content": {"image/jpeg": {}},
                             "description": "Sayım çizgisi ve iz kimlikleri çizilmiş önizleme karesi"},
                       **hata_yanitlari(401, 404, 409)},
            summary="Önizleme karesini indir (JPEG)")
def onizleme(analiz_id: int, db: Session = Depends(get_db), _: Kullanici = Depends(rol_gerekli(*HERKES))):
    a = analiz_bul(db, analiz_id)
    if a.durum != "tamamlandi":
        raise ApiHatasi(409, f"analiz henüz tamamlanmadı (durum: {a.durum})")
    if not a.onizleme_yolu or not os.path.exists(a.onizleme_yolu):
        raise ApiHatasi(404, "önizleme karesi yok ya da saklama süresi dolduğu için silindi")
    return FileResponse(a.onizleme_yolu, media_type="image/jpeg", filename=f"analiz-{a.id}-onizleme.jpg")
