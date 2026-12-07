"""İstek ve yanıt şemaları (OpenAPI belgesindeki örnekler buradan gelir)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HataYaniti(BaseModel):
    hata: str = Field(examples=["kayıt bulunamadı"])


class KayitIstegi(BaseModel):
    kullanici_adi: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.\-]+$")
    parola: str = Field(min_length=6, max_length=128)
    rol: Literal["operator", "planlamaci"] = "planlamaci"
    model_config = ConfigDict(json_schema_extra={
        "examples": [{"kullanici_adi": "ayse", "parola": "Gizli123!", "rol": "operator"}]})


class RolIstegi(BaseModel):
    rol: Literal["operator", "planlamaci", "yonetici"]
    model_config = ConfigDict(json_schema_extra={"examples": [{"rol": "operator"}]})


class GirisIstegi(BaseModel):
    kullanici_adi: str = Field(min_length=1, max_length=64)
    parola: str = Field(min_length=1, max_length=128)
    model_config = ConfigDict(json_schema_extra={
        "examples": [{"kullanici_adi": "operator", "parola": "Operator123!"}]})


class KullaniciYaniti(BaseModel):
    id: int
    kullanici_adi: str
    rol: str
    olusturma: datetime
    model_config = ConfigDict(from_attributes=True, json_schema_extra={
        "examples": [{"id": 2, "kullanici_adi": "ayse", "rol": "operator",
                      "olusturma": "2026-12-07T10:00:00+00:00"}]})


class TokenYaniti(BaseModel):
    token: str
    token_turu: str = "bearer"
    sure_sn: int
    kullanici: KullaniciYaniti


class CizgiSemasi(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float


class KameraIstegi(BaseModel):
    ad: str = Field(min_length=1, max_length=120)
    konum: str = Field(min_length=1, max_length=255)
    genislik: int = Field(gt=0, le=10000)
    yukseklik: int = Field(gt=0, le=10000)
    cizgi: CizgiSemasi
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "ad": "Kavşak-1 Kuzey", "konum": "Ürgüp, Kayseri Cd. / Atatürk Blv. kavşağı",
        "genislik": 1280, "yukseklik": 720,
        "cizgi": {"x1": 100, "y1": 400, "x2": 1180, "y2": 400}}]})


class KameraGuncelle(BaseModel):
    ad: str | None = Field(default=None, min_length=1, max_length=120)
    konum: str | None = Field(default=None, min_length=1, max_length=255)
    genislik: int | None = Field(default=None, gt=0, le=10000)
    yukseklik: int | None = Field(default=None, gt=0, le=10000)
    cizgi: CizgiSemasi | None = None
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "cizgi": {"x1": 0, "y1": 360, "x2": 1280, "y2": 360}}]})


class KameraYaniti(BaseModel):
    id: int
    ad: str
    konum: str
    genislik: int
    yukseklik: int
    cizgi: CizgiSemasi
    taraflar: str = ("Çizgi (x1,y1)→(x2,y2) yönünde ilerlerken ekranda solda kalan taraf A, "
                     "sağda kalan taraf B'dir (soldan sağa yatay çizgide üst A, alt B).")
    olusturma: datetime
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "id": 1, "ad": "Kavşak-1 Kuzey", "konum": "Ürgüp", "genislik": 1280, "yukseklik": 720,
        "cizgi": {"x1": 100, "y1": 400, "x2": 1180, "y2": 400},
        "taraflar": "... üst A, alt B", "olusturma": "2026-12-07T10:00:00+00:00"}]})


class AnalizYaniti(BaseModel):
    id: int
    kamera_id: int
    tur: str
    dosya_adi: str
    sha256: str
    boyut: int
    sure_sn: float | None
    durum: Literal["kuyrukta", "isleniyor", "tamamlandi", "hata"]
    hata_mesaji: str | None
    toplam_arac: int | None
    iz_sayisi: int | None
    vision_modu: str | None
    onizleme_var: bool
    olusturma: datetime
    baslama: datetime | None
    bitis: datetime | None
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "id": 7, "kamera_id": 1, "tur": "iz", "dosya_adi": "t1_izler.json",
        "sha256": "9f2c...e1", "boyut": 512, "sure_sn": None, "durum": "tamamlandi",
        "hata_mesaji": None, "toplam_arac": 1, "iz_sayisi": 1, "vision_modu": None,
        "onizleme_var": True, "olusturma": "2026-12-07T10:00:00+00:00",
        "baslama": "2026-12-07T10:00:01+00:00", "bitis": "2026-12-07T10:00:01+00:00"}]})


class BildirimYaniti(BaseModel):
    id: int
    kamera_id: int
    tur: str
    dilim_baslangic: datetime
    dilim_bitis: datetime
    sayim: int
    esik: int
    mesaj: str
    analiz_id: int | None
    olusturma: datetime
    model_config = ConfigDict(from_attributes=True, json_schema_extra={"examples": [{
        "id": 1, "kamera_id": 1, "tur": "yogun_trafik",
        "dilim_baslangic": "2026-12-24T07:00:00+00:00", "dilim_bitis": "2026-12-24T07:05:00+00:00",
        "sayim": 101, "esik": 100, "mesaj": "Yoğun trafik: 24.12.2026 10:00–10:05 diliminde 101 araç (eşik 100)",
        "analiz_id": 7, "olusturma": "2026-12-07T10:00:02+00:00"}]})


def sayfa_semasi(oge):
    class _Sayfa(BaseModel):
        ogeler: list[oge]
        toplam: int
        sayfa: int
        boyut: int
        sayfa_sayisi: int
    _Sayfa.__name__ = f"Sayfa_{oge.__name__}"
    return _Sayfa


ORNEK_RAPOR = {
    "analiz_id": 7, "kamera_id": 1, "durum": "tamamlandi", "iz_sayisi": 1,
    "toplam": 1, "yonler": {"A→B": 1, "B→A": 0}, "turler": {"otomobil": 1},
    "tur_yon": {"otomobil": {"A→B": 1, "B→A": 0}},
    "araclar": [{"iz_kimligi": "1", "arac_turu": "otomobil", "yon": "A→B", "kare": 5,
                 "zaman": "2026-12-24T10:00:00.200000+03:00"}],
    "dilimler": [{"baslangic": "2026-12-24T10:00:00+03:00", "bitis": "2026-12-24T10:05:00+03:00",
                  "toplam": 1, "yonler": {"A→B": 1, "B→A": 0}, "turler": {"otomobil": 1},
                  "tur_yon": {"otomobil": {"A→B": 1, "B→A": 0}}}],
    "en_yogun_saat": {"tarih": "2026-12-24", "saat": "10:00-11:00", "baslangic_saati": 10,
                      "arac_sayisi": 1, "gunluk_toplam": 1},
    "gunluk_en_yogun_saatler": [],
}
