"""Ortak platform testleri (O02, O03, O05, D03, sayfalama, API belgesi)."""
from conftest import iz, iz_dosyasi, yukle


def test_O02_saglik(istemci):
    r = istemci.get("/saglik")
    assert r.status_code == 200
    v = r.json()
    assert v["durum"] == v["veritabani"] == v["redis"] == "ok" and v["surum"]


def test_O03_401_403_200(istemci, planlamaci, operator):
    govde = {"ad": "a", "konum": "b", "genislik": 100, "yukseklik": 100, "cizgi": {"x1": 0, "y1": 50, "x2": 100, "y2": 50}}
    assert istemci.post("/api/kameralar", json=govde).status_code == 401
    assert istemci.post("/api/kameralar", json=govde, headers=planlamaci).status_code == 403
    assert istemci.post("/api/kameralar", json=govde, headers=operator).status_code == 201
    r = istemci.get("/api/kameralar", headers={"Authorization": "Bearer bozuk.token"})
    assert r.status_code == 401 and "hata" in r.json()


def test_O05_bozuk_json_400_olmayan_kayit_404(istemci, operator):
    r = istemci.post("/api/kameralar", content=b'{"ad": "x", ', headers={**operator, "Content-Type": "application/json"})
    assert r.status_code == 400 and set(r.json()) == {"hata"}
    r = istemci.post("/api/auth/giris", content=b"{bozuk", headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and set(r.json()) == {"hata"}
    for url in ("/api/kameralar/999999", "/api/analizler/999999", "/api/analizler/999999/rapor"):
        r = istemci.get(url, headers=operator)
        assert r.status_code == 404 and set(r.json()) == {"hata"}
    r = istemci.get("/api/olmayan-adres")
    assert r.status_code == 404 and "hata" in r.json()


def test_eksik_alan_422(istemci, operator):
    r = istemci.post("/api/kameralar", json={"ad": "x"}, headers=operator)
    assert r.status_code == 422 and set(r.json()) == {"hata"}


def test_kayit_tekrari_409_ve_yetkisiz_rol(istemci):
    istemci.post("/api/auth/kayit", json={"kullanici_adi": "tekrar", "parola": "Parola123!"})
    r = istemci.post("/api/auth/kayit", json={"kullanici_adi": "tekrar", "parola": "Parola123!"})
    assert r.status_code == 409
    r = istemci.post("/api/auth/kayit", json={"kullanici_adi": "kotu", "parola": "Parola123!", "rol": "yonetici"})
    assert r.status_code == 422


def test_D03_giris_sinir(istemci):
    istemci.post("/api/auth/kayit", json={"kullanici_adi": "kaba", "parola": "Parola123!"})
    kodlar = [istemci.post("/api/auth/giris", json={"kullanici_adi": "kaba", "parola": "yanlis"}).status_code
              for _ in range(6)]
    assert kodlar == [401] * 5 + [429]
    # kilitliyken doğru parola da 429
    assert istemci.post("/api/auth/giris", json={"kullanici_adi": "kaba", "parola": "Parola123!"}).status_code == 429


def test_sayfalama(istemci, operator, kamera):
    for i in range(3):
        yukle(istemci, operator, kamera["id"], iz_dosyasi(iz(i, [(1, 300), (1, 500)], k0=i)))
    v = istemci.get("/api/analizler?sayfa=1&boyut=2", headers=operator).json()
    assert len(v["ogeler"]) == 2 and v["boyut"] == 2 and v["toplam"] >= 3
    v = istemci.get("/api/analizler?boyut=1000", headers=operator).json()
    assert v["boyut"] == 100
    assert istemci.get("/api/analizler?sayfa=0", headers=operator).status_code == 422
    assert istemci.get("/api/analizler?boyut=abc", headers=operator).status_code == 422


def test_yonetici_kullanicilari_listeler(istemci, yonetici, operator):
    assert istemci.get("/api/kullanicilar", headers=yonetici).status_code == 200
    assert istemci.get("/api/kullanicilar", headers=operator).status_code == 403


def test_O10_api_belgesi(istemci):
    assert istemci.get("/api/docs").status_code == 200
    belge = istemci.get("/api/openapi.json").json()
    for yol in ("/api/auth/giris", "/api/kameralar", "/api/kameralar/{kamera_id}/analizler",
                "/api/analizler/{analiz_id}/rapor", "/api/bildirimler", "/saglik"):
        assert yol in belge["paths"], yol
