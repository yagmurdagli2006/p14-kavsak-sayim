"""Redis kuyruğu (RQ). Analiz işleri kuyruğa iş kimliği "analiz-<id>" ile girer.

Redis o an kapalıysa analiz veritabanında "kuyrukta" olarak kalır; worker
açılınca uzlaştırma döngüsü onu kuyruğa yeniden ekler. Böylece iş kaybolmaz.
"""
import logging

from redis.exceptions import RedisError
from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job

from .config import ayarlar
from .redis_baglanti import redis_istemci

log = logging.getLogger("kavsak")


def kuyruk() -> Queue:
    a = ayarlar()
    return Queue(a.KUYRUK_ADI, connection=redis_istemci(), is_async=not a.KUYRUK_SENKRON,
                 default_timeout=a.ANALIZ_ZAMAN_ASIMI_SN)


def is_kimligi(analiz_id: int) -> str:
    return f"analiz-{analiz_id}"


def kuyrukta_mi(analiz_id: int) -> bool:
    """İş Redis'te bekliyor ya da çalışıyor mu?"""
    try:
        job = Job.fetch(is_kimligi(analiz_id), connection=redis_istemci())
    except NoSuchJobError:
        return False
    durum = job.get_status(refresh=True)
    return durum in ("queued", "started", "deferred", "scheduled")


def analizi_kuyruga_ekle(analiz_id: int) -> bool:
    try:
        kuyruk().enqueue(
            "kavsak.gorevler.analiz_isle",
            analiz_id,
            job_id=is_kimligi(analiz_id),
            job_timeout=ayarlar().ANALIZ_ZAMAN_ASIMI_SN,
            result_ttl=3600,
            failure_ttl=86400,
        )
        return True
    except RedisError as e:
        log.warning("analiz %s kuyruğa eklenemedi (Redis kapalı?): %s — worker açılınca eklenecek", analiz_id, e)
        return False


def isi_sil(analiz_id: int) -> None:
    try:
        Job.fetch(is_kimligi(analiz_id), connection=redis_istemci()).delete()
    except NoSuchJobError:
        pass
    except RedisError as e:
        log.warning("iş silinemedi: %s", e)
