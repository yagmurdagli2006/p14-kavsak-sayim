"""Sayım geometrisi birim testleri (kural 4'ün kenar durumları)."""
from kavsak.sayim import A_B, B_A, Cizgi, Nokta, iz_degerlendir, izleri_say, parcalar_kesisir, taraf

YATAY = Cizgi(0, 400, 1280, 400)  # üst A, alt B


def n(*pts):
    return [Nokta(i, x, y) for i, (x, y) in enumerate(pts)]


def test_taraflar():
    assert taraf(YATAY, 100, 300) == "A"
    assert taraf(YATAY, 100, 500) == "B"
    assert taraf(YATAY, 100, 400) is None


def test_a_dan_b_ye():
    assert iz_degerlendir(YATAY, n((10, 300), (10, 500)))[0] == A_B


def test_b_den_a_ya():
    assert iz_degerlendir(YATAY, n((10, 500), (10, 300)))[0] == B_A


def test_gecip_geri_donen_sayilmaz():
    assert iz_degerlendir(YATAY, n((10, 300), (10, 500), (10, 300)))[0] is None


def test_uzantidan_gecen_sayilmaz():
    kisa = Cizgi(400, 400, 800, 400)
    assert iz_degerlendir(kisa, n((1000, 300), (1000, 500)))[0] is None
    assert iz_degerlendir(kisa, n((200, 300), (200, 500)))[0] is None


def test_cizgi_ucuna_degen_sayilir():
    kisa = Cizgi(400, 400, 800, 400)
    assert iz_degerlendir(kisa, n((800, 300), (800, 500)))[0] == A_B


def test_zikzak_bir_kez():
    sonuc = izleri_say(YATAY, [
        {"kare": i, "iz_kimligi": 1, "arac_turu": "otomobil", "x": 5, "y": y}
        for i, y in enumerate([300, 410, 390, 410, 390, 410, 500])])
    assert len(sonuc) == 1 and sonuc[0].yon == A_B


def test_tek_nokta_sayilmaz():
    assert iz_degerlendir(YATAY, n((10, 300)))[0] is None


def test_kare_sirasi_karisik_gelse_de_dogru():
    noktalar = [Nokta(2, 10, 500), Nokta(0, 10, 300), Nokta(1, 10, 390)]
    assert iz_degerlendir(YATAY, noktalar)[0] == A_B


def test_cizgi_ustunden_baslayan():
    # İlk nokta tam çizgi üstünde: yön için çizgi dışındaki ilk nokta (A) kullanılır
    assert iz_degerlendir(YATAY, n((10, 400), (10, 300), (10, 500)))[0] == A_B
    # Çizgi üstünde başlayıp B'de biten: tek taraf → sayılmaz
    assert iz_degerlendir(YATAY, n((10, 400), (10, 500)))[0] is None


def test_hep_cizgi_ustunde_sayilmaz():
    assert iz_degerlendir(YATAY, n((10, 400), (50, 400)))[0] is None


def test_capraz_cizgi():
    c = Cizgi(100, 100, 500, 500)  # sol üstten sağ alta: sağ üst taraf A
    assert taraf(c, 400, 100) == "A"
    assert iz_degerlendir(c, n((400, 100), (100, 400)))[0] == A_B


def test_kesisim():
    assert parcalar_kesisir((0, 0), (10, 10), (0, 10), (10, 0))
    assert not parcalar_kesisir((0, 0), (1, 1), (5, 0), (5, 10))
    assert parcalar_kesisir((0, 0), (10, 0), (5, 0), (15, 0))  # doğrusal örtüşme


def test_ayni_iz_kimligi_bir_kez_ve_tur_cogunluk():
    satirlar = [{"kare": i, "iz_kimligi": "7", "arac_turu": t, "x": 1, "y": y}
                for i, (t, y) in enumerate([("kamyon", 300), ("otomobil", 350), ("kamyon", 450), ("kamyon", 500)])]
    sonuc = izleri_say(YATAY, satirlar)
    assert len(sonuc) == 1 and sonuc[0].arac_turu == "kamyon"
