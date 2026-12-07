"""Worker süreci: RQ worker + uzlaştırma döngüsü.

Uzlaştırma, veritabanında "kuyrukta" görünüp Redis kuyruğunda olmayan
analizleri (ör. yükleme sırasında Redis kapalıydı) ve worker çöktüğü için
"isleniyor"da kalan analizleri yeniden kuyruğa ekler. Böylece hiçbir iş
kaybolmaz (O08).
"""
import logging
import os
import socket
import sys
import threading
import time
from datetime import datetime, timezone

from redis.exceptions import RedisError
from rq import SimpleWorker
from sqlalchemy import select

from .config import ayarlar
from .db import oturum
from .gorevler import eski_dosyalari_temizle
from .kuyruk import analizi_kuyruga_ekle, isi_sil, kuyrukta_mi
from .models import Analiz
from .redis_baglanti import redis_istemci

logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("kavsak.worker")


def uzlastir(ilk_calisma: bool = False) -> int:
    a = ayarlar()
    eklenen = 0
    with oturum() as db:
        bekleyenler = db.scalars(select(Analiz).where(Analiz.durum.in_(["kuyrukta", "isleniyor"]))).all()
        for analiz in bekleyenler:
            if analiz.durum == "isleniyor":
                if ilk_calisma:
                    # Worker açılırken "isleniyor"da kalan iş sahipsizdir (worker çökmüş).
                    isi_sil(analiz.id)
                    analiz.durum = "kuyrukta"
                    db.commit()
                elif kuyrukta_mi(analiz.id):
                    continue
                else:
                    gecen = (datetime.now(timezone.utc) - (analiz.baslama or analiz.olusturma)).total_seconds()
                    if gecen > a.ANALIZ_ZAMAN_ASIMI_SN + 60:
                        analiz.durum = "hata"
                        analiz.hata_mesaji = "analiz zaman aşımına uğradı"
                        analiz.bitis = datetime.now(timezone.utc)
                        db.commit()
                    continue
            elif kuyrukta_mi(analiz.id):
                continue
            if analizi_kuyruga_ekle(analiz.id):
                eklenen += 1
                log.info("analiz %s yeniden kuyruğa eklendi", analiz.id)
    return eklenen


def _dongu():
    ilk = True
    son_temizlik = 0.0
    while True:
        try:
            uzlastir(ilk_calisma=ilk)
            ilk = False
            if time.time() - son_temizlik > 600:
                eski_dosyalari_temizle()
                son_temizlik = time.time()
        except Exception as e:  # noqa: BLE001
            log.warning("uzlaştırma atlandı: %s", e)
        time.sleep(ayarlar().UZLASTIRMA_ARALIK_SN)


def main():
    a = ayarlar()
    os.makedirs(a.MEDYA_DIZINI, exist_ok=True)
    while True:  # Redis açılana kadar bekle
        try:
            redis_istemci().ping()
            break
        except RedisError as e:
            log.warning("Redis bekleniyor: %s", e)
            time.sleep(2)
    threading.Thread(target=_dongu, daemon=True, name="uzlastirma").start()
    log.info("worker başladı, kuyruk=%s, vision=%s", a.KUYRUK_ADI, a.VISION_MODU)
    while True:
        try:
            # SimpleWorker: işi fork etmeden aynı süreçte çalıştırır (uzlaştırma iş parçacığıyla
            # fork bir arada güvenli değildir; veritabanı bağlantıları paylaşılmasın).
            worker = SimpleWorker([a.KUYRUK_ADI], connection=redis_istemci(),
                            name=f"{socket.gethostname()}-{os.getpid()}-{int(time.time())}")
            worker.work(with_scheduler=False, logging_level="INFO")
            return
        except RedisError as e:  # Redis kesintisinde çökmek yerine bekle ve yeniden bağlan
            log.warning("Redis bağlantısı koptu, yeniden denenecek: %s", e)
            time.sleep(3)


if __name__ == "__main__":
    main()
