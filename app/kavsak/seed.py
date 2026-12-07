"""Örnek veri yükler (idempotent): yönetici, operatör ve planlamacı kullanıcıları + bir örnek kamera.

Çalıştırma:  docker compose exec web python -m kavsak.seed
"""
import logging
import os
import sys

from sqlalchemy import select

from .db import oturum
from .guvenlik import parola_ozeti
from .models import Kamera, Kullanici

logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(levelname)s seed: %(message)s")
log = logging.getLogger("seed")


def _kullanici(db, ad: str, parola: str, rol: str) -> None:
    if db.scalar(select(Kullanici).where(Kullanici.kullanici_adi == ad)) is None:
        db.add(Kullanici(kullanici_adi=ad, parola=parola_ozeti(parola), rol=rol))
        log.info("kullanıcı oluşturuldu: %s (%s)", ad, rol)


def main() -> None:
    with oturum() as db:
        _kullanici(db, os.getenv("YONETICI_KULLANICI", "yonetici"), os.getenv("YONETICI_PAROLA", "Yonetici123!"), "yonetici")
        if os.getenv("ORNEK_KULLANICILAR", "1") == "1":
            _kullanici(db, "operator", os.getenv("OPERATOR_PAROLA", "Operator123!"), "operator")
            _kullanici(db, "planlamaci", os.getenv("PLANLAMACI_PAROLA", "Planlamaci123!"), "planlamaci")
        if db.scalar(select(Kamera.id).limit(1)) is None:
            db.add(Kamera(ad="Örnek Kavşak (Kuzey kolu)", konum="Ürgüp, Nevşehir", genislik=1280, yukseklik=720,
                          cizgi_x1=0, cizgi_y1=400, cizgi_x2=1280, cizgi_y2=400))
            log.info("örnek kamera oluşturuldu")
        db.commit()


if __name__ == "__main__":
    main()
