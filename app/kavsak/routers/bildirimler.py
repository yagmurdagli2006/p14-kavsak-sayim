from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..guvenlik import HERKES, rol_gerekli
from ..models import Bildirim, Kullanici
from ..semalar import BildirimYaniti, sayfa_semasi
from .ortak import Sayfalama, hata_yanitlari

router = APIRouter(prefix="/api", tags=["Bildirimler"])


@router.get("/bildirimler", response_model=sayfa_semasi(BildirimYaniti), responses=hata_yanitlari(401, 422),
            summary="Arka plan işlerinin ürettiği 'yoğun trafik' bildirimleri (sayfalı)")
def bildirimler(sf: Sayfalama = Depends(), kamera_id: int | None = None, db: Session = Depends(get_db),
                _: Kullanici = Depends(rol_gerekli(*HERKES))):
    sorgu = select(Bildirim).order_by(Bildirim.id.desc())
    if kamera_id is not None:
        sorgu = sorgu.where(Bildirim.kamera_id == kamera_id)
    return sf.uygula(db, sorgu, lambda b: BildirimYaniti.model_validate(b).model_dump(mode="json"))
