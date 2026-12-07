"""Bütün ayarlar ortam değişkenlerinden okunur (yönerge 3. madde)."""
import os
from functools import lru_cache


def _int(ad: str, varsayilan: int) -> int:
    try:
        return int(os.getenv(ad, str(varsayilan)))
    except ValueError:
        return varsayilan


def _float(ad: str, varsayilan: float) -> float:
    try:
        return float(os.getenv(ad, str(varsayilan)))
    except ValueError:
        return varsayilan


def _surum() -> str:
    sha = os.getenv("GIT_SHA", "").strip()
    if sha:
        return sha
    for yol in ("/app/SURUM", os.path.join(os.path.dirname(__file__), "..", "SURUM")):
        try:
            with open(yol, encoding="utf-8") as f:
                deger = f.read().strip()
                if deger:
                    return deger
        except OSError:
            pass
    return "bilinmiyor"


class Ayarlar:
    def __init__(self) -> None:
        self.DATABASE_URL = os.getenv(
            "DATABASE_URL", "postgresql+psycopg://kavsak:kavsak@postgres:5432/kavsak"
        )
        self.REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
        self.JWT_SECRET = os.getenv("JWT_SECRET", "degistir-beni")
        self.JWT_SURE_DK = _int("JWT_SURE_DK", 120)

        # İş kuralları
        self.VIDEO_MAKS_SN = _float("VIDEO_MAKS_SN", 120)
        self.DOSYA_MAKS_MB = _int("DOSYA_MAKS_MB", 100)
        self.YOGUNLUK_ESIGI = _int("YOGUNLUK_ESIGI", 100)
        self.DILIM_DK = _int("DILIM_DK", 5)
        self.ONBELLEK_SN = _int("ONBELLEK_SN", 60)

        # Güvenlik
        self.GIRIS_DENEME_SINIRI = _int("GIRIS_DENEME_SINIRI", 5)
        self.GIRIS_DENEME_PENCERE_SN = _int("GIRIS_DENEME_PENCERE_SN", 60)

        # Arka plan işleri
        self.KUYRUK_ADI = os.getenv("KUYRUK_ADI", "analizler")
        self.ANALIZ_ZAMAN_ASIMI_SN = _int("ANALIZ_ZAMAN_ASIMI_SN", 1800)
        self.KUYRUK_SENKRON = os.getenv("KUYRUK_SENKRON", "0") == "1"  # yalnızca testler
        self.UZLASTIRMA_ARALIK_SN = _int("UZLASTIRMA_ARALIK_SN", 15)

        # Görüntü işleme
        self.VISION_MODU = os.getenv("VISION_MODU", "sahte").strip().lower()
        self.VISION_URL = os.getenv("VISION_URL", "http://vision:8100")
        self.VISION_ZAMAN_ASIMI_SN = _int("VISION_ZAMAN_ASIMI_SN", 1500)

        # Dosyalar ve kişisel veri
        self.MEDYA_DIZINI = os.getenv("MEDYA_DIZINI", "/veri/medya")
        self.VIDEO_ANALIZ_SONRA_SIL = os.getenv("VIDEO_ANALIZ_SONRA_SIL", "1") == "1"
        self.ONIZLEME_SAKLAMA_SAAT = _int("ONIZLEME_SAKLAMA_SAAT", 24)

        self.SAAT_DILIMI = os.getenv("SAAT_DILIMI", "Europe/Istanbul")
        self.SURUM = _surum()

    @property
    def DOSYA_MAKS_BAYT(self) -> int:
        return self.DOSYA_MAKS_MB * 1024 * 1024


@lru_cache
def ayarlar() -> Ayarlar:
    return Ayarlar()
