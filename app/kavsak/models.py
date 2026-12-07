from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Index,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def simdi() -> datetime:
    return datetime.now(timezone.utc)


ROLLER = ("operator", "planlamaci", "yonetici")
DURUMLAR = ("kuyrukta", "isleniyor", "tamamlandi", "hata")


class Kullanici(Base):
    __tablename__ = "kullanicilar"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kullanici_adi: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    parola: Mapped[str] = mapped_column(String(255))  # bcrypt özeti
    rol: Mapped[str] = mapped_column(String(20))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)


class Kamera(Base):
    __tablename__ = "kameralar"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ad: Mapped[str] = mapped_column(String(120))
    konum: Mapped[str] = mapped_column(String(255))
    genislik: Mapped[int] = mapped_column(Integer)
    yukseklik: Mapped[int] = mapped_column(Integer)
    cizgi_x1: Mapped[float] = mapped_column(Float)
    cizgi_y1: Mapped[float] = mapped_column(Float)
    cizgi_x2: Mapped[float] = mapped_column(Float)
    cizgi_y2: Mapped[float] = mapped_column(Float)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    guncelleme: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=simdi, onupdate=simdi
    )


class Analiz(Base):
    __tablename__ = "analizler"
    __table_args__ = (UniqueConstraint("kamera_id", "sha256", name="uq_analiz_kamera_sha"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kamera_id: Mapped[int] = mapped_column(ForeignKey("kameralar.id", ondelete="CASCADE"), index=True)
    tur: Mapped[str] = mapped_column(String(10))  # video | iz
    dosya_adi: Mapped[str] = mapped_column(String(255))
    dosya_yolu: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sha256: Mapped[str] = mapped_column(String(64))
    boyut: Mapped[int] = mapped_column(BigInteger)
    sure_sn: Mapped[float | None] = mapped_column(Float, nullable=True)
    baslangic_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    durum: Mapped[str] = mapped_column(String(20), default="kuyrukta", index=True)
    hata_mesaji: Mapped[str | None] = mapped_column(Text, nullable=True)
    toplam_arac: Mapped[int | None] = mapped_column(Integer, nullable=True)
    iz_sayisi: Mapped[int | None] = mapped_column(Integer, nullable=True)
    onizleme_yolu: Mapped[str | None] = mapped_column(String(500), nullable=True)
    vision_modu: Mapped[str | None] = mapped_column(String(10), nullable=True)
    olusturan_id: Mapped[int | None] = mapped_column(
        ForeignKey("kullanicilar.id", ondelete="SET NULL"), nullable=True
    )
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    baslama: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    bitis: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Gecis(Base):
    """Sayım çizgisini geçen (sayılan) bir araç."""

    __tablename__ = "gecisler"
    __table_args__ = (
        UniqueConstraint("analiz_id", "iz_kimligi", name="uq_gecis_analiz_iz"),
        Index("ix_gecis_kamera_dilim", "kamera_id", "dilim_baslangic"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    analiz_id: Mapped[int] = mapped_column(ForeignKey("analizler.id", ondelete="CASCADE"), index=True)
    kamera_id: Mapped[int] = mapped_column(ForeignKey("kameralar.id", ondelete="CASCADE"))
    iz_kimligi: Mapped[str] = mapped_column(String(64))
    arac_turu: Mapped[str] = mapped_column(String(32))
    yon: Mapped[str] = mapped_column(String(8))  # A→B | B→A
    kare: Mapped[int] = mapped_column(Integer)
    zaman: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    dilim_baslangic: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Bildirim(Base):
    __tablename__ = "bildirimler"
    __table_args__ = (UniqueConstraint("kamera_id", "dilim_baslangic", "tur", name="uq_bildirim_dilim"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kamera_id: Mapped[int] = mapped_column(ForeignKey("kameralar.id", ondelete="CASCADE"), index=True)
    tur: Mapped[str] = mapped_column(String(32), default="yogun_trafik")
    dilim_baslangic: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    dilim_bitis: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sayim: Mapped[int] = mapped_column(Integer)
    esik: Mapped[int] = mapped_column(Integer)
    mesaj: Mapped[str] = mapped_column(String(255))
    analiz_id: Mapped[int | None] = mapped_column(
        ForeignKey("analizler.id", ondelete="SET NULL"), nullable=True
    )
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
