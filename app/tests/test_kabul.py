"""Projeye özgü kabul testleri (T1, T2) ve puanlama tablosundaki kontroller."""
import time

from conftest import iz, iz_dosyasi, mp4_bayt, yukle


def _rapor(istemci, h, analiz_id):
    r = istemci.get(f"/api/analizler/{analiz_id}/rapor", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


# --- 2. Sayım kuralları -------------------------------------------------------
def test_T1_cizgiyi_gecen_arac_bir_kez_sayilir(istemci, operator, kamera):
    r = yukle(istemci, operator, kamera["id"], iz_dosyasi(iz(1, [(640, 300), (640, 390), (640, 420), (640, 480)])))
    assert r.status_code == 202, r.text
    a = istemci.get(f"/api/analizler/{r.json()['id']}", headers=operator).json()
    assert a["durum"] == "tamamlandi"
    rapor = _rapor(istemci, operator, a["id"])
    assert rapor["toplam"] == 1
    assert rapor["yonler"] == {"A→B": 1, "B→A": 0}


def test_T2_gecip_geri_donen_sayilmaz(istemci, operator, kamera):
    r = yukle(istemci, operator, kamera["id"], iz_dosyasi(iz(1, [(640, 300), (640, 450), (640, 300)])))
    assert _rapor(istemci, operator, r.json()["id"])["toplam"] == 0


def test_uzantidan_gecen_sayilmaz(istemci, operator):
    k = istemci.post("/api/kameralar", headers=operator, json={
        "ad": "kısa", "konum": "x", "genislik": 1280, "yukseklik": 720,
        "cizgi": {"x1": 400, "y1": 400, "x2": 800, "y2": 400}}).json()
    r = yukle(istemci, operator, k["id"], iz_dosyasi(iz(1, [(1000, 300), (1000, 500)])))
    assert _rapor(istemci, operator, r.json()["id"])["toplam"] == 0


def test_cizgi_ustunde_gidip_gelmek_sayiyi_artirmaz(istemci, operator, kamera):
    r = yukle(istemci, operator, kamera["id"],
              iz_dosyasi(iz("x", [(5, 300), (5, 410), (5, 390), (5, 410), (5, 390), (5, 500)])))
    rapor = _rapor(istemci, operator, r.json()["id"])
    assert rapor["toplam"] == 1 and rapor["yonler"]["A→B"] == 1


def test_iki_yon_ve_turler(istemci, operator, kamera):
    izler = iz(1, [(10, 300), (10, 500)], "otomobil") + iz(2, [(20, 500), (20, 300)], "kamyon") \
        + iz(3, [(30, 500), (30, 300)], "car")
    rapor = _rapor(istemci, operator, yukle(istemci, operator, kamera["id"], iz_dosyasi(izler)).json()["id"])
    assert rapor["toplam"] == 3
    assert rapor["yonler"] == {"A→B": 1, "B→A": 2}
    assert rapor["tur_yon"]["kamyon"]["B→A"] == 1 and rapor["turler"]["otomobil"] == 2


# --- 3. Kamera ve sayım çizgisi -------------------------------------------------
def test_kamera_ekle_listele_planlamaci_duzenleyemez(istemci, operator, planlamaci, kamera):
    assert istemci.get("/api/kameralar", headers=planlamaci).status_code == 200
    r = istemci.put(f"/api/kameralar/{kamera['id']}", headers=planlamaci, json={"ad": "yeni"})
    assert r.status_code == 403 and "hata" in r.json()
    r = istemci.post("/api/kameralar", headers=planlamaci, json={
        "ad": "a", "konum": "b", "genislik": 10, "yukseklik": 10, "cizgi": {"x1": 0, "y1": 0, "x2": 5, "y2": 5}})
    assert r.status_code == 403
    assert istemci.put(f"/api/kameralar/{kamera['id']}", headers=operator, json={"ad": "yeni"}).status_code == 200


def test_cizgi_disarida_422(istemci, operator, kamera):
    govde = {"ad": "a", "konum": "b", "genislik": 640, "yukseklik": 480,
             "cizgi": {"x1": 0, "y1": 100, "x2": 641, "y2": 100}}
    r = istemci.post("/api/kameralar", headers=operator, json=govde)
    assert r.status_code == 422 and "hata" in r.json()
    govde["cizgi"] = {"x1": -1, "y1": 0, "x2": 10, "y2": 10}
    assert istemci.post("/api/kameralar", headers=operator, json=govde).status_code == 422
    govde["cizgi"] = {"x1": 0, "y1": 0, "x2": 640, "y2": 480}  # tam köşeler sınırın içinde sayılır
    assert istemci.post("/api/kameralar", headers=operator, json=govde).status_code == 201
    r = istemci.put(f"/api/kameralar/{kamera['id']}", headers=operator,
                    json={"cizgi": {"x1": 0, "y1": 0, "x2": 0, "y2": 721}})
    assert r.status_code == 422


def test_bozuk_iz_dosyasi_422(istemci, operator, kamera):
    for icerik in [b'{"fps": 25, "izler": [', b'[]', b'{"baslangic_zamani": "dun", "fps": 25, "izler": []}',
                   b'{"baslangic_zamani": "2026-12-24T10:00:00", "fps": 0, "izler": []}',
                   iz_dosyasi([{"kare": 0, "iz_kimligi": 1, "arac_turu": "otomobil", "x": "on", "y": 3}]),
                   iz_dosyasi([{"kare": -1, "iz_kimligi": 1, "arac_turu": "otomobil", "x": 1, "y": 3}]),
                   b"\xff\xfe\x00"]:
        r = yukle(istemci, operator, kamera["id"], icerik)
        assert r.status_code == 422, (icerik, r.text)
        assert "hata" in r.json()


def test_json_lines_iz_dosyasi(istemci, operator, kamera):
    icerik = b'{"baslangic_zamani": "2026-12-24T10:00:00+03:00", "fps": 10}\n' \
             b'{"kare": 0, "iz_kimligi": 1, "arac_turu": "otomobil", "x": 5, "y": 300}\n' \
             b'{"kare": 1, "iz_kimligi": 1, "arac_turu": "otomobil", "x": 5, "y": 500}\n'
    r = yukle(istemci, operator, kamera["id"], icerik, ad="izler.jsonl")
    assert r.status_code == 202
    assert _rapor(istemci, operator, r.json()["id"])["toplam"] == 1


# --- 4. Video ve analiz yönetimi ------------------------------------------------
def test_mp4_disi_415_uzun_video_422_buyuk_413(istemci, operator, kamera):
    r = yukle(istemci, operator, kamera["id"], b"RIFF....AVI LIST", ad="video.avi", tur="video/x-msvideo")
    assert r.status_code == 415 and "hata" in r.json()
    r = yukle(istemci, operator, kamera["id"], b"\x00\x00\x00\x14ftypqt  ", ad="video.mp4", tur="video/mp4")
    assert r.status_code == 415  # adı .mp4 ama içerik QuickTime
    r = yukle(istemci, operator, kamera["id"], b"bu bir video degil", ad="video.mp4", tur="video/mp4")
    assert r.status_code == 415
    r = yukle(istemci, operator, kamera["id"], mp4_bayt(121), ad="uzun.mp4", tur="video/mp4")
    assert r.status_code == 422 and "hata" in r.json()
    r = yukle(istemci, operator, kamera["id"], mp4_bayt(120), ad="tam_sinir_3arac.mp4", tur="video/mp4")
    assert r.status_code == 202
    r = yukle(istemci, operator, kamera["id"], mp4_bayt(10, dolgu=100 * 1024 * 1024), ad="buyuk.mp4", tur="video/mp4")
    assert r.status_code == 413 and "hata" in r.json()


def test_video_sahte_mod_ve_onizleme(istemci, operator, kamera):
    r = yukle(istemci, operator, kamera["id"], mp4_bayt(30), ad="kavsak_ab7_ba3.mp4", tur="video/mp4")
    assert r.status_code == 202
    a = istemci.get(f"/api/analizler/{r.json()['id']}", headers=operator).json()
    assert a["durum"] == "tamamlandi" and a["toplam_arac"] == 10 and a["onizleme_var"]
    rapor = _rapor(istemci, operator, a["id"])
    assert rapor["yonler"] == {"A→B": 7, "B→A": 3}
    o = istemci.get(f"/api/analizler/{a['id']}/onizleme", headers=operator)
    assert o.status_code == 200 and o.headers["content-type"] == "image/jpeg" and o.content[:2] == b"\xff\xd8"


def test_hatali_analiz_raporu_409(istemci, operator, kamera):
    r = yukle(istemci, operator, kamera["id"], mp4_bayt(5), ad="bozuk_hata.mp4", tur="video/mp4")
    a = istemci.get(f"/api/analizler/{r.json()['id']}", headers=operator).json()
    assert a["durum"] == "hata"
    assert istemci.get(f"/api/analizler/{a['id']}/rapor", headers=operator).status_code == 409


def test_tamamlanmamis_analiz_raporu_409(istemci, operator, kamera):
    from kavsak.db import oturum
    from kavsak.models import Analiz
    with oturum() as db:
        a = Analiz(kamera_id=kamera["id"], tur="iz", dosya_adi="x.json", sha256="0" * 64, boyut=1, durum="kuyrukta")
        db.add(a)
        db.commit()
        aid = a.id
    r = istemci.get(f"/api/analizler/{aid}/rapor", headers=operator)
    assert r.status_code == 409 and "hata" in r.json()
    assert istemci.get(f"/api/analizler/{aid}/onizleme", headers=operator).status_code == 409


def test_ayni_dosya_ikinci_kez_200_ayni_analiz(istemci, operator, kamera):
    icerik = iz_dosyasi(iz(1, [(1, 300), (1, 500)]), baslangic="2026-12-24T11:00:00+03:00")
    r1 = yukle(istemci, operator, kamera["id"], icerik)
    r2 = yukle(istemci, operator, kamera["id"], icerik, ad="baska_ad.json")
    assert r1.status_code == 202 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]
    liste = istemci.get(f"/api/analizler?kamera_id={kamera['id']}", headers=operator).json()
    assert liste["toplam"] == 1


def test_planlamaci_yukleyemez(istemci, planlamaci, kamera):
    assert yukle(istemci, planlamaci, kamera["id"], iz_dosyasi([])).status_code == 403


# --- 5. Yoğunluk bildirimi ------------------------------------------------------
def _n_arac(n, k0=0, bas_id=0, adim=1):
    satirlar = []
    for i in range(n):
        satirlar += iz(f"{bas_id + i}", [(10 + i, 300), (10 + i, 500)], k0=k0 + i * adim)
    return satirlar


def _bildirimler(istemci, h, kamera_id):
    return istemci.get(f"/api/bildirimler?kamera_id={kamera_id}", headers=h).json()["ogeler"]


def test_esik_tam_100_bildirim_yok_101_var(istemci, operator, kamera):
    yukle(istemci, operator, kamera["id"], iz_dosyasi(_n_arac(100)))
    assert _bildirimler(istemci, operator, kamera["id"]) == []
    yukle(istemci, operator, kamera["id"], iz_dosyasi(_n_arac(1, bas_id=500)))
    b = _bildirimler(istemci, operator, kamera["id"])
    assert len(b) == 1 and b[0]["sayim"] == 101 and b[0]["tur"] == "yogun_trafik"


def test_ayni_dilim_icin_ikinci_bildirim_yok(istemci, operator, kamera):
    yukle(istemci, operator, kamera["id"], iz_dosyasi(_n_arac(150)))
    yukle(istemci, operator, kamera["id"], iz_dosyasi(_n_arac(50, bas_id=1000)))
    assert len(_bildirimler(istemci, operator, kamera["id"])) == 1


def test_iki_dilime_bolunen_sayim_bildirim_uretmez(istemci, operator, kamera):
    # 10:04:00'dan itibaren saniyede bir araç: 170 araç 10:05 sınırında 60 + 110 diye bölünür
    izler = _n_arac(170, adim=25)  # 25 fps → 1 sn
    yukle(istemci, operator, kamera["id"], iz_dosyasi(izler, baslangic="2026-12-24T10:04:00+03:00"))
    b = _bildirimler(istemci, operator, kamera["id"])
    assert len(b) == 1 and b[0]["sayim"] == 110
    # 160 araç → 60 + 100: hiçbir dilim eşiği AŞMAZ
    k2 = istemci.post("/api/kameralar", headers=operator, json={**{x: kamera[x] for x in ("ad", "konum", "genislik", "yukseklik")}, "cizgi": kamera["cizgi"]}).json()
    yukle(istemci, operator, k2["id"], iz_dosyasi(_n_arac(160, adim=25), baslangic="2026-12-24T10:04:00+03:00"))
    assert _bildirimler(istemci, operator, k2["id"]) == []


def test_esik_ortam_degiskeniyle_degisir(istemci, operator, kamera, monkeypatch):
    from kavsak.config import ayarlar
    monkeypatch.setattr(ayarlar(), "YOGUNLUK_ESIGI", 2)
    yukle(istemci, operator, kamera["id"], iz_dosyasi(_n_arac(3)))
    assert len(_bildirimler(istemci, operator, kamera["id"])) == 1


# --- 6. Rapor -----------------------------------------------------------------
def test_kamera_raporu_dilimler_ve_en_yogun_saat(istemci, planlamaci, operator, kamera):
    izler = iz(1, [(1, 300), (1, 500)]) + iz(2, [(2, 300), (2, 500)], "kamyon", k0=25 * 400) \
        + iz(3, [(3, 500), (3, 300)], k0=25 * 3700)
    yukle(istemci, operator, kamera["id"], iz_dosyasi(izler, baslangic="2026-12-24T09:58:00+03:00"))
    r = istemci.get(f"/api/kameralar/{kamera['id']}/rapor?tarih=2026-12-24", headers=planlamaci)
    assert r.status_code == 200
    v = r.json()
    assert v["toplam"] == 3
    baslangiclar = [d["baslangic"] for d in v["dilimler"]]
    # 09:58:00 + 0 sn, + 400 sn (10:04:40), + 3700 sn (10:59:40)
    assert baslangiclar == ["2026-12-24T09:55:00+03:00", "2026-12-24T10:00:00+03:00", "2026-12-24T10:55:00+03:00"]
    assert v["dilimler"][1]["tur_yon"]["kamyon"]["A→B"] == 1
    assert v["dilimler"][2]["yonler"]["B→A"] == 1
    assert v["en_yogun_saat"]["saat"] == "10:00-11:00" and v["en_yogun_saat"]["arac_sayisi"] == 2


def test_onbellek_miss_hit_miss_ve_yeni_iz_dilimi_artirir(istemci, operator, kamera, monkeypatch):
    from kavsak.config import ayarlar
    monkeypatch.setattr(ayarlar(), "ONBELLEK_SN", 1)
    url = f"/api/kameralar/{kamera['id']}/rapor"
    yukle(istemci, operator, kamera["id"], iz_dosyasi(iz(1, [(1, 300), (1, 500)])))
    r1 = istemci.get(url, headers=operator)
    r2 = istemci.get(url, headers=operator)
    assert (r1.headers["X-Cache"], r2.headers["X-Cache"]) == ("MISS", "HIT")
    time.sleep(1.2)
    r3 = istemci.get(url, headers=operator)
    assert r3.headers["X-Cache"] == "MISS"
    yukle(istemci, operator, kamera["id"], iz_dosyasi(iz(2, [(1, 300), (1, 500)], k0=10)))
    time.sleep(1.2)
    r4 = istemci.get(url, headers=operator)
    assert r4.json()["dilimler"][0]["toplam"] == r3.json()["dilimler"][0]["toplam"] + 1
