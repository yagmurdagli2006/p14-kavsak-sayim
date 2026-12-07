"""5 dakikalık dilimler, yoğunluk bildirimi (kural 6) ve raporlar (2.3)."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from .config import ayarlar
from .models import Analiz, Bildirim, Gecis
from .sayim import A_B, B_A


def dilim_baslangici(zaman: datetime) -> datetime:
    saniye = ayarlar().DILIM_DK * 60
    ts = zaman.astimezone(timezone.utc).timestamp()
    return datetime.fromtimestamp(ts - (ts % saniye), tz=timezone.utc)


def _yerel(z: datetime) -> datetime:
    return z.astimezone(ZoneInfo(ayarlar().SAAT_DILIMI))


def _iso(z: datetime) -> str:
    return _yerel(z).isoformat()


def yogunluk_bildirimlerini_uret(db: Session, kamera_id: int, dilimler: set[datetime], analiz_id: int | None) -> int:
    """Eşiği AŞAN (sayım > YOGUNLUK_ESIGI) her dilim için en fazla bir bildirim.

    Bu fonksiyon geçişler commit edildikten SONRA çağrılır; böylece aynı dilime
    eşzamanlı yazan iki iş de toplamı görür. Tekil kısıt (kamera, dilim, tür)
    aynı dilim için ikinci bildirimi engeller.
    """
    if not dilimler:
        return 0
    esik = ayarlar().YOGUNLUK_ESIGI
    sure = timedelta(minutes=ayarlar().DILIM_DK)
    sayimlar = dict(
        db.execute(
            select(Gecis.dilim_baslangic, func.count(Gecis.id))
            .where(Gecis.kamera_id == kamera_id, Gecis.dilim_baslangic.in_(list(dilimler)))
            .group_by(Gecis.dilim_baslangic)
        ).all()
    )
    uretilen = 0
    for dilim, sayi in sorted(sayimlar.items()):
        if sayi <= esik:
            continue
        degerler = dict(
            kamera_id=kamera_id,
            tur="yogun_trafik",
            dilim_baslangic=dilim,
            dilim_bitis=dilim + sure,
            sayim=int(sayi),
            esik=esik,
            mesaj=f"Yoğun trafik: {_yerel(dilim):%d.%m.%Y %H:%M}–{_yerel(dilim + sure):%H:%M} diliminde "
                  f"{sayi} araç (eşik {esik})",
            analiz_id=analiz_id,
            olusturma=datetime.now(timezone.utc),
        )
        if db.bind.dialect.name == "postgresql":
            sonuc = db.execute(
                pg_insert(Bildirim).values(**degerler).on_conflict_do_nothing(constraint="uq_bildirim_dilim")
            )
            uretilen += sonuc.rowcount or 0
        else:  # testlerde sqlite
            var = db.scalar(select(Bildirim.id).where(
                Bildirim.kamera_id == kamera_id, Bildirim.dilim_baslangic == dilim,
                Bildirim.tur == "yogun_trafik"))
            if var is None:
                db.add(Bildirim(**degerler))
                uretilen += 1
    db.commit()
    return uretilen


def _bos_tur_yon():
    return {A_B: 0, B_A: 0}


def _ozet(gecisler) -> dict:
    yonler = _bos_tur_yon()
    turler: dict[str, int] = defaultdict(int)
    tur_yon: dict[str, dict] = defaultdict(_bos_tur_yon)
    for g in gecisler:
        yonler[g.yon] += 1
        turler[g.arac_turu] += 1
        tur_yon[g.arac_turu][g.yon] += 1
    return {
        "toplam": sum(yonler.values()),
        "yonler": yonler,
        "turler": dict(sorted(turler.items())),
        "tur_yon": dict(sorted(tur_yon.items())),
    }


def _dilimler(gecisler) -> list[dict]:
    sure = timedelta(minutes=ayarlar().DILIM_DK)
    gruplar: dict[datetime, list] = defaultdict(list)
    for g in gecisler:
        d = g.dilim_baslangic if g.dilim_baslangic.tzinfo else g.dilim_baslangic.replace(tzinfo=timezone.utc)
        gruplar[d].append(g)
    return [
        {"baslangic": _iso(d), "bitis": _iso(d + sure), **_ozet(gs)}
        for d, gs in sorted(gruplar.items())
    ]


def _en_yogun_saatler(gecisler) -> tuple[dict | None, list[dict]]:
    """Her gün için en çok aracın geçtiği saat (yerel saat dilimine göre)."""
    gun_saat: dict[date, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for g in gecisler:
        z = g.zaman if g.zaman.tzinfo else g.zaman.replace(tzinfo=timezone.utc)
        y = _yerel(z)
        gun_saat[y.date()][y.hour] += 1
    gunluk = []
    for gun, saatler in sorted(gun_saat.items()):
        saat, sayi = sorted(saatler.items(), key=lambda kv: (-kv[1], kv[0]))[0]
        gunluk.append({
            "tarih": gun.isoformat(),
            "saat": f"{saat:02d}:00-{(saat + 1) % 24:02d}:00",
            "baslangic_saati": saat,
            "arac_sayisi": sayi,
            "gunluk_toplam": sum(saatler.values()),
        })
    return (gunluk[-1] if gunluk else None), gunluk


def kamera_raporu(db: Session, kamera_id: int, tarih: date | None) -> dict:
    sorgu = select(Gecis).where(Gecis.kamera_id == kamera_id).order_by(Gecis.zaman)
    if tarih is not None:
        tz = ZoneInfo(ayarlar().SAAT_DILIMI)
        bas = datetime(tarih.year, tarih.month, tarih.day, tzinfo=tz)
        sorgu = sorgu.where(Gecis.zaman >= bas, Gecis.zaman < bas + timedelta(days=1))
    gecisler = db.scalars(sorgu).all()
    en_yogun, gunluk = _en_yogun_saatler(gecisler)
    return {
        "kamera_id": kamera_id,
        "tarih": tarih.isoformat() if tarih else None,
        "dilim_dk": ayarlar().DILIM_DK,
        **_ozet(gecisler),
        "dilimler": _dilimler(gecisler),
        "en_yogun_saat": en_yogun,
        "gunluk_en_yogun_saatler": gunluk,
        "olusturma": datetime.now(timezone.utc).isoformat(),
    }


def analiz_raporu(db: Session, analiz: Analiz) -> dict:
    gecisler = db.scalars(select(Gecis).where(Gecis.analiz_id == analiz.id).order_by(Gecis.zaman)).all()
    en_yogun, gunluk = _en_yogun_saatler(gecisler)
    return {
        "analiz_id": analiz.id,
        "kamera_id": analiz.kamera_id,
        "durum": analiz.durum,
        "iz_sayisi": analiz.iz_sayisi,
        **_ozet(gecisler),
        "araclar": [
            {"iz_kimligi": g.iz_kimligi, "arac_turu": g.arac_turu, "yon": g.yon, "kare": g.kare,
             "zaman": _iso(g.zaman if g.zaman.tzinfo else g.zaman.replace(tzinfo=timezone.utc))}
            for g in gecisler
        ],
        "dilimler": _dilimler(gecisler),
        "en_yogun_saat": en_yogun,
        "gunluk_en_yogun_saatler": gunluk,
    }
