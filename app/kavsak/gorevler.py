"""Worker'da çalışan arka plan işleri."""
from __future__ import annotations

import json
import logging
import os
import time
import traceback
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import delete, select

from .config import ayarlar
from .db import oturum
from .izler import iz_dosyasi_coz
from .models import Analiz, Gecis, Kamera
from .onbellek import kamera_raporlarini_sil
from .onizleme import onizleme_ciz
from .rapor import dilim_baslangici, yogunluk_bildirimlerini_uret
from .sahte import sahte_izler
from .sayim import Cizgi, izleri_say

log = logging.getLogger("kavsak.worker")


def _simdi():
    return datetime.now(timezone.utc)


def onizleme_yolu(analiz_id: int) -> str:
    d = os.path.join(ayarlar().MEDYA_DIZINI, "onizleme")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"analiz-{analiz_id}.jpg")


def _vision_cagir(analiz: Analiz, kamera: Kamera, cikti: str) -> dict:
    a = ayarlar()
    istek = {
        "video_yolu": analiz.dosya_yolu,
        "onizleme_yolu": cikti,
        "cizgi": [kamera.cizgi_x1, kamera.cizgi_y1, kamera.cizgi_x2, kamera.cizgi_y2],
        "genislik": kamera.genislik,
        "yukseklik": kamera.yukseklik,
    }
    with httpx.Client(timeout=httpx.Timeout(a.VISION_ZAMAN_ASIMI_SN, connect=10)) as c:
        y = c.post(f"{a.VISION_URL}/analiz", json=istek)
    if y.status_code != 200:
        try:
            mesaj = y.json().get("hata", y.text)
        except ValueError:
            mesaj = y.text
        raise RuntimeError(f"vision servisi {y.status_code} döndü: {mesaj}")
    return y.json()


def analiz_isle(analiz_id: int) -> dict:
    """Kuyruktan gelen analiz işi: kuyrukta → işleniyor → tamamlandı | hata."""
    a = ayarlar()
    with oturum() as db:
        analiz = db.get(Analiz, analiz_id)
        if analiz is None:
            log.warning("analiz %s bulunamadı, iş atlandı", analiz_id)
            return {"durum": "yok"}
        if analiz.durum in ("tamamlandi", "hata"):
            return {"durum": analiz.durum}
        kamera = db.get(Kamera, analiz.kamera_id)
        analiz.durum = "isleniyor"
        analiz.baslama = _simdi()
        analiz.hata_mesaji = None
        db.commit()
        log.info("analiz %s işleniyor (tür=%s, mod=%s)", analiz_id, analiz.tur, a.VISION_MODU)

        try:
            cizgi = Cizgi(kamera.cizgi_x1, kamera.cizgi_y1, kamera.cizgi_x2, kamera.cizgi_y2)
            cikti = onizleme_yolu(analiz.id)
            baslangic = analiz.baslangic_zamani or analiz.olusturma
            vision_onizleme = False

            if analiz.tur == "iz":
                with open(analiz.dosya_yolu, "rb") as f:
                    veri = iz_dosyasi_coz(f.read())
                satirlar, fps = veri["izler"], veri["fps"]
                baslangic = veri["baslangic_zamani"]
                analiz.vision_modu = None
            elif a.VISION_MODU == "gercek":
                sonuc = _vision_cagir(analiz, kamera, cikti)
                satirlar, fps = sonuc["izler"], float(sonuc["fps"])
                vision_onizleme = bool(sonuc.get("onizleme_yolu"))
                analiz.vision_modu = "gercek"
            else:
                fps = 25.0
                satirlar = sahte_izler(analiz.dosya_adi, cizgi, analiz.sure_sn, fps)
                analiz.vision_modu = "sahte"

            sayilanlar = izleri_say(cizgi, satirlar)

            # İş yeniden çalışırsa (worker çökmesi vb.) çift sayım olmasın
            db.execute(delete(Gecis).where(Gecis.analiz_id == analiz.id))
            dilimler = set()
            for s in sayilanlar:
                zaman = baslangic + timedelta(seconds=s.kare / fps)
                dilim = dilim_baslangici(zaman)
                dilimler.add(dilim)
                db.add(Gecis(analiz_id=analiz.id, kamera_id=kamera.id, iz_kimligi=s.iz_kimligi,
                             arac_turu=s.arac_turu, yon=s.yon, kare=s.kare, zaman=zaman,
                             dilim_baslangic=dilim))

            if not vision_onizleme:
                baslik = (f"Analiz #{analiz.id} · kamera {kamera.ad} · sayılan {len(sayilanlar)} / "
                          f"{len({str(s['iz_kimligi']) for s in satirlar})} iz")
                onizleme_ciz(cikti, kamera.genislik, kamera.yukseklik, cizgi, satirlar,
                             {s.iz_kimligi: s.yon for s in sayilanlar}, baslik)

            analiz.fps = fps
            analiz.baslangic_zamani = baslangic
            analiz.onizleme_yolu = cikti if os.path.exists(cikti) else None
            analiz.toplam_arac = len(sayilanlar)
            analiz.iz_sayisi = len({str(s["iz_kimligi"]) for s in satirlar})
            analiz.durum = "tamamlandi"
            analiz.bitis = _simdi()
            db.commit()
        except Exception as e:  # noqa: BLE001 — her hata analiz durumuna yazılır
            db.rollback()
            analiz = db.get(Analiz, analiz_id)
            analiz.durum = "hata"
            analiz.hata_mesaji = str(e)[:2000]
            analiz.bitis = _simdi()
            db.commit()
            log.error("analiz %s hata: %s\n%s", analiz_id, e, traceback.format_exc())
            return {"durum": "hata", "hata": str(e)}

        uretilen = yogunluk_bildirimlerini_uret(db, kamera.id, dilimler, analiz.id)
        kamera_raporlarini_sil(kamera.id)

        # Kişisel veri: video analizden sonra silinir (yalnızca önizleme kalır)
        if analiz.tur == "video" and a.VIDEO_ANALIZ_SONRA_SIL and analiz.dosya_yolu:
            try:
                os.remove(analiz.dosya_yolu)
            except OSError:
                pass

        log.info("analiz %s tamamlandı: %s araç, %s yeni bildirim", analiz_id, analiz.toplam_arac, uretilen)
        return {"durum": "tamamlandi", "toplam": analiz.toplam_arac, "bildirim": uretilen}


def eski_dosyalari_temizle() -> int:
    """Saklama süresi dolan önizleme kareleri ve videolar silinir (kişisel veri)."""
    a = ayarlar()
    sinir = time.time() - a.ONIZLEME_SAKLAMA_SAAT * 3600
    silinen = 0
    for alt in ("onizleme", "videolar"):
        d = os.path.join(a.MEDYA_DIZINI, alt)
        if not os.path.isdir(d):
            continue
        for ad in os.listdir(d):
            yol = os.path.join(d, ad)
            try:
                if os.path.isfile(yol) and os.path.getmtime(yol) < sinir:
                    os.remove(yol)
                    silinen += 1
            except OSError:
                pass
    if silinen:
        with oturum() as db:
            for analiz in db.scalars(select(Analiz).where(Analiz.onizleme_yolu.is_not(None))):
                if not os.path.exists(analiz.onizleme_yolu):
                    analiz.onizleme_yolu = None
            db.commit()
    return silinen


def json_yaz(yol: str, veri) -> None:
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False)
