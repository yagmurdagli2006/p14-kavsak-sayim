# P14 · Kavşak Araç Sayımı ve Trafik Yoğunluğu

**Kapadokya Üniversitesi · BST305 / BGT325 Yazılım Geliştirme Süreçleri · 2026 Güz · Grup 8**

Bu sistem trafik kamerası videolarındaki araçları tespit edip izler. Sanal bir **sayım çizgisini** geçen araçları **türüne** (otomobil, kamyon, otobüs, motosiklet, bisiklet) ve **yönüne** (A→B / B→A) göre sayar. Kamera bazında **5 dakikalık dilimlerle yoğunluk raporu** üretir ve bir dilimde eşik aşılınca **"yoğun trafik" bildirimi** oluşturur.

| Rol | Ne yapar |
|---|---|
| `operator` (trafik operatörü) | Kamera ekler, sayım çizgisini düzenler, video ya da iz dosyası yükler, raporları okur |
| `planlamaci` (ulaşım planlamacısı) | Yalnızca rapor, analiz ve bildirimleri okur (kamera düzenleyemez, yükleme yapamaz → 403) |
| `yonetici` | Her şey + kullanıcı listesi, rol değiştirme, kamera silme |

---

## 1. Mimari

```
                 ┌──────────────┐  yalnızca 80/443 dışarı açık
 tarayıcı/curl ─▶│    nginx     │── /  → web arayüzü (statik)
                 └──────┬───────┘── /api, /saglik → web
                        ▼
                 ┌──────────────┐   JWT, iş kuralları, rapor (Redis önbellek)
                 │ web (Gunicorn│──────────────┐
                 │  + FastAPI)  │              │ kuyruğa iş ekler (RQ)
                 └──────┬───────┘              ▼
                        │              ┌──────────────┐
                        │              │    redis     │ kuyruk + önbellek + giriş sınırı
                        │              └──────┬───────┘
                        ▼                     ▼
                 ┌──────────────┐      ┌──────────────┐   video yolu   ┌──────────────┐
                 │   postgres   │◀─────│    worker    │───────────────▶│    vision    │
                 │ (kalıcı veri)│      │ sayım, dilim,│◀───────────────│ OpenCV+YOLOX │
                 └──────────────┘      │ bildirim     │   iz satırları │ (ONNX, CPU)  │
                                       └──────────────┘                └──────────────┘
                         paylaşılan "medya" volume'u: videolar, iz dosyaları, önizleme kareleri
```

* **nginx**: Reverse proxy. Dışarıya açık tek servis. Web arayüzünü sunar.
* **web**: FastAPI uygulaması, Gunicorn (Uvicorn worker) ile çalışır. Kimlik doğrulama, kamera, yükleme, rapor ve bildirim uç noktalarını içerir. **Web imajında OpenCV ya da model dosyası yoktur.**
* **worker**: Redis kuyruğundaki (RQ) analiz işlerini alır. Videoyu vision servisine gönderir, dönen izlerden sayımı yapar (`app/kavsak/sayim.py`), 5 dakikalık dilimleri ve bildirimleri üretir.
* **vision** (ek bileşen): Ayrı konteyner. OpenCV ve önceden eğitilmiş YOLOX-S modeliyle araçları tespit eder, basit bir ByteTrack benzeri izleyiciyle izler ve önizleme karesini çizer. Sayım mantığı burada **değildir**. Tespit ile sayım birbirinden ayrıdır.
* **postgres**: Kullanıcılar, kameralar, analizler, geçişler (sayılan araçlar), bildirimler.
* **redis**: İş kuyruğu (AOF ile diske yazılır, worker kapalıyken iş kaybolmaz), rapor önbelleği, giriş denemesi sayacı.

### Analiz akışı

1. `POST /api/kameralar/{id}/analizler` ile MP4 ya da `izler.json` yüklenir. Dosya doğrulanır ve **202** döner. Analiz `kuyrukta` durumuna geçer.
2. Worker işi alır: `isleniyor`.
3. Video ise vision servisi kare kare tespit ve izleme yapar. İz dosyası ise izler doğrudan okunur.
4. Sayım modülü her izi çizgiye göre değerlendirir. Sayılan araçlar `gecisler` tablosuna yazılır.
5. Analiz `tamamlandi` (ya da `hata`) olur. Yoğunluk bildirimi kontrol edilir, rapor önbelleği temizlenir.
6. Kişisel veri: Video analizden sonra silinir. Önizleme kareleri `ONIZLEME_SAKLAMA_SAAT` sonra silinir ve karedeki insanlar bulanıklaştırılır.

---

## 2. Kurulum

Gereken tek şey Docker (Compose v2 ile).

```bash
git clone https://github.com/<kullanici>/<depo>.git kavsak && cd kavsak
cp .env.example .env
docker compose up -d --build
```

İlk derleme birkaç dakika sürer, çünkü vision imajı derlenirken model indirilir. Sonra:

```bash
docker compose ps                 # bütün servisler "healthy"
curl http://localhost/saglik      # {"durum":"ok","veritabani":"ok","redis":"ok","surum":"<commit SHA>"}
```

* Arayüz: <http://localhost/>
* API belgesi (OpenAPI/Swagger): <http://localhost/api/docs>

Açılışta migration'lar (`alembic upgrade head`) ve seed komutu kendiliğinden çalışır. Seed komutu elle de çalıştırılabilir:

```bash
docker compose exec web python -m kavsak.seed
```

Seed ile oluşan hesaplar (parolalar `.env`'den gelir):

| Kullanıcı | Parola (varsayılan) | Rol |
|---|---|---|
| `yonetici` | `Yonetici123!` | yonetici |
| `operator` | `Operator123!` | operator |
| `planlamaci` | `Planlamaci123!` | planlamaci |

Seed ayrıca 1280×720 boyutlu, sayım çizgisi `(0,400)→(1280,400)` olan bir örnek kamera ekler.

---

## 3. Ortam değişkenleri

Bütün ayarlar ve süreler `.env` ile değiştirilebilir. Depoda yalnızca `.env.example` bulunur.

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | kavsak / – / kavsak | Veritabanı |
| `JWT_SECRET` | – | JWT imza anahtarı (**zorunlu**, uzun ve rastgele olmalı) |
| `JWT_SURE_DK` | 120 | Token geçerlilik süresi (dakika) |
| `YONETICI_KULLANICI` / `YONETICI_PAROLA` | yonetici / – | Seed ile oluşturulan yönetici |
| `OPERATOR_PAROLA` / `PLANLAMACI_PAROLA` | Operator123! / Planlamaci123! | Örnek kullanıcıların parolaları |
| `VIDEO_MAKS_SN` | 120 | En uzun video (saniye). Daha uzun video **422** |
| `DOSYA_MAKS_MB` | 100 | En büyük dosya. Daha büyük dosya **413** |
| `YOGUNLUK_ESIGI` | 100 | Bir dilimdeki sayım bu değeri **aşarsa** (>) bildirim üretilir |
| `DILIM_DK` | 5 | Sayım dilimi uzunluğu (dakika) |
| `ONBELLEK_SN` | 60 | Rapor önbelleği süresi (saniye) |
| `GIRIS_DENEME_SINIRI` / `GIRIS_DENEME_PENCERE_SN` | 5 / 60 | Aynı kullanıcı adı için pencerede 5 hatalı denemeden sonra **429** |
| `ANALIZ_ZAMAN_ASIMI_SN` | 1800 | Bir analiz işinin en uzun süresi |
| `UZLASTIRMA_ARALIK_SN` | 15 | Worker'ın kuyrukta kalmış işleri yeniden kuyruğa ekleme aralığı |
| `VISION_MODU` | gercek | `gercek`: YOLOX modeli · `sahte`: model çalışmaz, sonuç dosya adından okunur |
| `VISION_ZAMAN_ASIMI_SN` | 1500 | Worker'ın vision servisini bekleme süresi |
| `VISION_HEDEF_FPS` | 12 | Videodan saniyede işlenecek kare (25 fps video → 2 karede bir) |
| `ONNX_IS_PARCACIGI` | 0 | ONNX Runtime iş parçacığı sayısı (0 = otomatik) |
| `VIDEO_ANALIZ_SONRA_SIL` | 1 | 1 ise video analizden hemen sonra silinir (kişisel veri) |
| `ONIZLEME_SAKLAMA_SAAT` | 24 | Önizleme kareleri bu süreden sonra silinir |
| `SAAT_DILIMI` | Europe/Istanbul | Rapordaki saatler ve saat dilimi belirtilmemiş zamanlar için |
| `WEB_ISCI_SAYISI` | 2 | Gunicorn worker sayısı |
| `HTTP_PORT` / `HTTPS_PORT` | 80 / 443 | Nginx'in dışarı açılan portları |
| `NGINX_SABLON` | http | `http` ya da `https` (HTTPS için `ALAN_ADI` ve sertifika gerekir) |
| `ALAN_ADI` | localhost | Sunucunun alan adı (ör. `kavsak8.duckdns.org`) |
| `SERTIFIKA_DIZINI` | ./nginx/sertifika-yok | Let's Encrypt dizini (sunucuda `/etc/letsencrypt`) |
| `WEB_IMAGE` / `VISION_IMAGE` / `IMAGE_TAG` | kavsak-web / kavsak-vision / yerel | Sunucuda GHCR imajları ve commit SHA etiketi (CD ayarlar) |
| `GIT_SHA` | (boş) | Boşsa sürüm imajın derlendiği commit'ten okunur |

---

## 4. API'nin kullanımı

Bütün yanıtlar JSON'dur. Hatalar `{"hata": "açıklama"}` biçimindedir. Liste uç noktaları `?sayfa=1&boyut=20` ile sayfalanır (`boyut` en fazla 100, daha büyük değerler 100'e indirilir). Ayrıntılar ve örnekler `/api/docs` adresindedir.

| Yöntem | Adres | Rol | Açıklama |
|---|---|---|---|
| GET | `/saglik` | – | `{"durum","veritabani","redis","surum"}`. VT ya da Redis yoksa **503** |
| POST | `/api/auth/kayit` | – | Kayıt (`rol`: operator / planlamaci) |
| POST | `/api/auth/giris` | – | Token (JWT). Dakikada 5 hatalı denemeden sonra **429** |
| GET | `/api/auth/ben` | hepsi | Token sahibi |
| GET | `/api/kullanicilar` | yonetici | Kullanıcı listesi |
| PUT | `/api/kullanicilar/{id}/rol` | yonetici | Rol değiştirme |
| POST / GET | `/api/kameralar` | operator, yonetici / hepsi | Kamera ekleme / listeleme |
| GET / PUT / DELETE | `/api/kameralar/{id}` | hepsi / operator, yonetici / yonetici | Kamera ayrıntısı / sayım çizgisi güncelleme / silme |
| GET | `/api/kameralar/{id}/rapor?tarih=YYYY-AA-GG` | hepsi | **Önbellekli rapor** (`X-Cache: HIT/MISS`) |
| POST | `/api/kameralar/{id}/analizler` | operator, yonetici | MP4 ya da izler.json yükleme → **202** (aynı dosya → **200**) |
| GET | `/api/analizler` | hepsi | Analiz listesi (`kamera_id`, `durum` ile süzülebilir) |
| GET | `/api/analizler/{id}` | hepsi | Durum: `kuyrukta → isleniyor → tamamlandi` ya da `hata` |
| GET | `/api/analizler/{id}/rapor` | hepsi | Analiz raporu. Tamamlanmamışsa **409** |
| GET | `/api/analizler/{id}/onizleme` | hepsi | Sayım çizgisi ve iz kimlikleri çizilmiş JPEG |
| GET | `/api/bildirimler` | hepsi | Yoğun trafik bildirimleri |

Örnek:

```bash
TOKEN=$(curl -s localhost/api/auth/giris -H 'Content-Type: application/json' \
  -d '{"kullanici_adi":"operator","parola":"Operator123!"}' | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -s localhost/api/kameralar/1/analizler -H "Authorization: Bearer $TOKEN" -F "dosya=@ornekler/t1_tek_arac_A_B.json"
curl -s localhost/api/analizler/1/rapor -H "Authorization: Bearer $TOKEN"
# {"toplam":1,"yonler":{"A→B":1,"B→A":0}, ...}
```

Bütün ana akışları ve hata kodlarını gösteren betik: `bash demo/demo.sh http://localhost`

---

## 5. İş kuralları ve sayım geometrisi

**A ve B tarafları.** Sayım çizgisi iki noktayla tanımlanır: `(x1,y1)` → `(x2,y2)`. Çizgi boyunca 1. noktadan 2. noktaya giderken ekranda **sol tarafta kalan bölge A**, **sağ tarafta kalan bölge B**'dir. Görüntü koordinatlarında y aşağı doğru büyür. Bu yüzden soldan sağa çizilen yatay bir çizginin **üstü A, altı B** olur. Matematiksel olarak `(P2−P1) × (Q−P1) < 0` ise Q noktası A tarafındadır.

**Sayım kuralları (kural 4):**

* Bir iz (aynı iz kimliği) en fazla **bir kez** sayılır.
* İz noktaları kare numarasına göre sıralanır. Yön, izin **ilk ve son** konumunun tarafına göre bulunur (A→B ya da B→A). Tam çizgi üstündeki noktaların tarafı yoktur. Yön için çizgi dışındaki ilk ve son nokta kullanılır.
* İlk ve son konum **aynı taraftaysa** araç sayılmaz (geçip geri dönen araç).
* İzin yolu (ardışık noktaları birleştiren parçalar) çizgi **parçasını** hiç kesmiyorsa araç sayılmaz (çizginin uzantısından geçen araç). Çizginin ucuna tam değmek kesmek sayılır.
* Çizgi üstünde ileri geri gidip gelmek sayıyı artırmaz.
* Bir izde araç türü kareden kareye değişebilir. Bu durumda en sık görülen tür kullanılır.
* Geçiş zamanı = başlangıç zamanı + (çizginin ilk kesildiği kare / fps). Bu zaman, saat başına hizalı 5 dakikalık dilime yazılır (10:00–10:05, 10:05–10:10 …).

**Yoğunluk bildirimi (kural 6):** Bir kameranın bir dilimindeki toplam sayım (o dilime düşen bütün analizler birlikte) `YOGUNLUK_ESIGI`'ni **aşarsa** (eşik 100 ise 101 ve üstü) bildirim üretilir. Veritabanındaki tekil kısıt `(kamera, dilim, tür)` sayesinde aynı dilim için ikinci bildirim, eşzamanlı işlerde bile üretilmez.

**Durum kodları:**

| Durum | Kod |
|---|---|
| Yükleme kabul edildi | 202 |
| Aynı dosya (SHA-256 aynı) aynı kameraya ikinci kez yüklendi: mevcut analiz | 200 |
| MP4 olmayan video (uzantı, içerik türü ve dosya imzası `ftyp` denetlenir) | 415 |
| 100 MB'tan büyük dosya | 413 |
| `VIDEO_MAKS_SN`'den uzun video ya da süresi okunamayan MP4 | 422 |
| Biçimi bozuk iz dosyası | 422 |
| Sayım çizgisi noktası görüntü dışında (`0 ≤ x ≤ genişlik`, `0 ≤ y ≤ yükseklik` olmalı) | 422 |
| Tamamlanmamış (kuyrukta / işleniyor / hata) analizin raporu | 409 |
| Bozuk JSON gövdesi | 400 |
| Token yok / yetki yok | 401 / 403 |

### `izler.json` biçimi

```json
{
  "baslangic_zamani": "2026-12-24T10:00:00+03:00",
  "fps": 25,
  "izler": [
    {"kare": 0,  "iz_kimligi": 1, "arac_turu": "otomobil", "x": 640, "y": 300},
    {"kare": 10, "iz_kimligi": 1, "arac_turu": "otomobil", "x": 640, "y": 480}
  ]
}
```

* `x`, `y`: Araç kutusunun merkezi (kamera görüntüsü pikseli).
* `baslangic_zamani`: ISO 8601 biçiminde. Saat dilimi verilmezse `SAAT_DILIMI` kullanılır.
* `arac_turu`: Türkçe ya da İngilizce olabilir (`car`→otomobil, `truck`→kamyon, `bus`→otobus, `motorcycle`→motosiklet, `bicycle`→bisiklet).
* Aynı veriler **JSON Lines** olarak da gönderilebilir. İlk satır `{"baslangic_zamani", "fps"}` olur, sonraki her satır bir iz kaydıdır.
* Örnekler `ornekler/` klasöründedir: T1, T2, zikzak, bozuk dosya ve 40 araçlık karışık örnek.

---

## 6. Görüntü işleme

* **Model:** [YOLOX-S](https://github.com/Megvii-BaseDetection/YOLOX). COCO üzerinde önceden eğitilmiştir. Lisansı **Apache-2.0**'dır, sahibi Megvii'dir. ONNX dosyası `https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx` adresinden **vision imajı derlenirken** indirilir ve SHA-256 özeti doğrulanır (`vision/model_indir.py`). Model dosyası git deposuna commit edilmez (`.gitignore`: `*.onnx`).
* **Çalışma ortamı:** CPU üzerinde ONNX Runtime ve `opencv-python-headless` kullanılır. GPU gerekmez.
* **Araç sınıfları (COCO):** car→otomobil, truck→kamyon, bus→otobus, motorcycle→motosiklet, bicycle→bisiklet. Araç sınıfları arasında sınıftan bağımsız NMS uygulanır, böylece aynı araç hem "car" hem "truck" diye iki kez sayılmaz.
* **İzleme:** ByteTrack benzeri bir izleyici kullanılır. Önce sabit hızla tahmin yapılır. Sonra yüksek skorlu tespitler IoU ile eşlenir. IoU tutmazsa merkez uzaklığıyla ikinci bir eşleme denenir. Örtülen araçlar düşük skorlu tespitlerle sürdürülür. Bir iz yaklaşık 1,5 sn görülmezse kapanır.
* **Önizleme:** En çok aracın görüldüğü kare seçilir. Üzerine sayım çizgisi, A/B tarafları, kutular, iz kimlikleri ve iz yolları çizilir. Karedeki insanlar bulanıklaştırılır.
* **`VISION_MODU=sahte`:** Model çalışmaz, sonuç dosya adından okunur. İş kuralları ve CI testleri bu modla çalışır:
  * Adında `hata` geçen dosyalar analizi `hata` durumuna düşürür. Örnek: `bozuk_hata.mp4`
  * `ab<N>` ve `ba<N>`: A→B ve B→A yönünde N araç. Örnek: `kavsak_ab12_ba5.mp4`
  * `<N>arac`: N aracın hepsi A→B yönündedir. Örnek: `sabah_40arac.mp4`
* **Doğruluk denemesi:** Açık örnek otoyol videolarında (320×240, 30 sn) elle sayılan değerle fark %0–5 çıktı. İşleme hızı 2 çekirdekli CPU'da yaklaşık 8 kare/sn'dir. 60 sn'lik 30 fps bir video ~2 dakikada işlenir.
* **Sayım çizgisini yerleştirme önerisi:** Araçların çizginin iki tarafında da birkaç kare boyunca tamamen görüneceği bir yer seçin. Görüntü kenarına çok yakın çizgiler araç tam görünmeden geçildiği için sayımı düşürür. Arayüzde videodan kare alınıp çizgi tıklanarak çizilebilir.

### Kişisel veri

* Plaka ve yüz kişisel veridir. Yüklenen video analiz biter bitmez silinir (`VIDEO_ANALIZ_SONRA_SIL=1`).
* Önizleme karesinde tespit edilen insanlar bulanıklaştırılır. Kareler `ONIZLEME_SAKLAMA_SAAT` (24 saat) sonra worker tarafından silinir.
* Testlerde yalnızca açık lisanslı ya da izinli görüntüler kullanılır.

---

## 7. Dayanıklılık

* **Worker kapalıyken:** İş Redis kuyruğunda bekler (AOF açık). Worker açılınca iş kendiliğinden tamamlanır. Worker açılışta `isleniyor`da kalmış (çökmüş) işleri yeniden kuyruğa ekler.
* **Redis kapalıyken:** `/saglik` **503** döner. Rapor önbelleksiz hesaplanır (`X-Cache: MISS`). Giriş denemesi sayacı geçici olarak süreç belleğinde tutulur. Yükleme kabul edilir ve analiz veritabanına `kuyrukta` olarak yazılır. Worker'daki uzlaştırma döngüsü, Redis açılınca bu analizi kuyruğa ekler. Hiçbir uç nokta 500 dönmez.
* **Web süreci ölürse:** `restart: always` ile konteyner kendiliğinden yeniden başlar. Nginx, Docker DNS'ini 10 sn'de bir yeniden çözer.
  Linux sunucuda test: `sudo kill -9 $(docker inspect -f '{{.State.Pid}}' $(docker compose ps -q web))`. Windows/macOS'ta Docker Desktop süreçleri bir sanal makinede çalıştırır; aynı test şöyle yapılır: `docker run --rm --privileged --pid=host --entrypoint kill redis:7-alpine -9 <PID>`. (`docker kill` kullanmayın; Docker onu elle durdurma sayar.)
* **Veriler** adlandırılmış volume'lardadır: `pg_veri`, `redis_veri`, `medya`. `docker compose down` (-v olmadan) verileri silmez.

---

## 8. Yedekleme

Betikler `bash` ile çalıştırılır (`./yedekle.sh` biçimi için önce `chmod +x *.sh` gerekir).

```bash
bash yedekle.sh                   # yedekler/yedek_YYYYMMDD_HHMMSS.dump (pg_dump -Fc)
bash geri_yukle.sh                # en son yedeği geri yükler
bash geri_yukle.sh yedekler/yedek_20261224_100000.dump
```

---

## 9. Sunucuya yayın ve otomatik dağıtım (CD)

### 9.1 Sunucuyu bir kez hazırlama

Bir Ubuntu sunucuda (Docker ve Compose v2 kurulu):

```bash
git clone https://github.com/<kullanici>/<depo>.git ~/kavsak && cd ~/kavsak
cp .env.example .env
nano .env     # parolaları ve JWT_SECRET'ı değiştirin, aşağıdaki satırları ekleyin:
#   WEB_IMAGE=ghcr.io/<kullanici>/kavsak-web
#   VISION_IMAGE=ghcr.io/<kullanici>/kavsak-vision
docker compose up -d --build      # ilk açılış (CD çalışana kadar sunucuda derlenir)
sudo ufw allow 22,80,443/tcp && sudo ufw enable   # 8000 dışarıya kapalı kalır
```

### 9.2 GitHub ayarları

Depo → **Settings → Secrets and variables → Actions** altına şunları ekleyin:

| Secret | Değer |
|---|---|
| `SUNUCU_ADRESI` | Sunucunun IP'si ya da alan adı |
| `SUNUCU_KULLANICI` | SSH kullanıcısı (ör. `ubuntu`) |
| `SUNUCU_SSH_ANAHTARI` | Bu kullanıcının özel SSH anahtarı. Açık anahtar sunucuda `~/.ssh/authorized_keys` dosyasında olmalı |
| `SUNUCU_DIZINI` | (isteğe bağlı) Depo dizini. Varsayılanı `~/kavsak` |

Aynı sayfanın **Variables** sekmesine `SUNUCU_HAZIR` = `true` ekleyin. Bu değişken yokken CD imajları derleyip GHCR'ye gönderir ama sunucuya dağıtım adımını atlar.

**CD akışı** (`.github/workflows/deploy.yml`): main'e push ya da PR merge edildiğinde testler çalışır. Sonra web ve vision imajları `ghcr.io/<kullanici>/kavsak-web:<commit SHA>` etiketiyle GHCR'ye gönderilir. Ardından SSH ile sunucuda `bash deploy.sh <SHA>` çalışır. Bu betik `.env`'deki `IMAGE_TAG`'ı yeni SHA yapar, imajları çeker ve servisleri yeniden başlatır. `/saglik` yanıtındaki `surum` yeni SHA'yı gösterir.

### 9.2.1 Yerel sunucu (kendi bilgisayarında, self-hosted runner)

İnternete açık bir sunucu yoksa sistem bir bilgisayarda (Windows + Docker Desktop) çalıştırılabilir; yayın testinde sunucu adresi HTTP ile çağrılır.

1. Depoyu klonlayın ve `.env`'e `WEB_IMAGE=ghcr.io/<kullanici>/kavsak-web`, `VISION_IMAGE=ghcr.io/<kullanici>/kavsak-vision` ekleyin, `docker compose up -d --build`.
2. GitHub → Settings → Actions → Runners → **New self-hosted runner** sayfasındaki komutlarla runner'ı kurun ve `run.cmd` ile çalıştırın.
3. Settings → Secrets and variables → Actions → **Variables**: `YEREL_SUNUCU` = `true` (depo `Belgeler\p14-kavsak-sayim` dışındaysa `DEPO_DIZINI` de ekleyin).

main'e her push'ta `dagit-yerel` işi bu bilgisayarda `bash deploy.sh <SHA>` çalıştırır.

### 9.3 Önceki sürüme dönüş

```bash
bash rollback.sh <önceki commit SHA>   # ör. bash rollback.sh 3f9c2ab4e1...
curl -s localhost/saglik               # surum önceki SHA
```

Önceki etiketler: GitHub → Packages → kavsak-web, ya da `git log --format=%H`.

### 9.4 HTTPS (DuckDNS + Let's Encrypt)

1. <https://www.duckdns.org> adresinden bir alan adı alın (ör. `kavsak8.duckdns.org`) ve sunucunun IP'sine yönlendirin.
2. Sunucuda sertifikayı alın. Nginx çalışırken webroot yöntemi kullanılır:
   ```bash
   docker run --rm -v /etc/letsencrypt:/etc/letsencrypt -v kavsak_certbot_www:/var/www/certbot \
     certbot/certbot certonly --webroot -w /var/www/certbot -d kavsak8.duckdns.org \
     --email <e-posta> --agree-tos --no-eff-email
   ```
   Volume adı, Compose proje adına göre `<klasör>_certbot_www` olur. `docker volume ls` ile kontrol edin.
3. `.env` dosyasında şunları ayarlayın: `NGINX_SABLON=https`, `ALAN_ADI=kavsak8.duckdns.org`, `SERTIFIKA_DIZINI=/etc/letsencrypt`. Sonra `docker compose up -d nginx` çalıştırın.
4. Yenileme için crontab'a şunu ekleyin: `0 3 * * 1 docker run --rm -v /etc/letsencrypt:/etc/letsencrypt -v kavsak_certbot_www:/var/www/certbot certbot/certbot renew && docker compose -f ~/kavsak/compose.yaml exec nginx nginx -s reload`

---

## 10. Testler

```bash
cd app
pip install -r requirements.txt pytest
# PostgreSQL ve Redis gerekir (ör. docker compose up -d postgres redis ile, portları açarak)
DATABASE_URL=postgresql+psycopg://kavsak:kavsak@127.0.0.1:5432/kavsak_test REDIS_URL=redis://127.0.0.1:6379/15 pytest -q
```

* `tests/test_sayim.py`: Sayım geometrisinin kenar durumları (uzantı, uca değme, çizgi üstünden başlama, zikzak, sıralanmamış kareler).
* `tests/test_kabul.py`: T1, T2 ve puanlama tablosundaki proje kontrolleri (415/413/422/409/200, eşik 100/101, dilim sınırı, önbellek).
* `tests/test_ortak.py`: 401/403/200, 400/404 hata biçimi, giriş sınırı 401×5→429, sayfalama, API belgesi.

CI (`.github/workflows/ci.yml`) her push'ta testleri çalıştırır ve web imajını derler. Derlenen imajda OpenCV ya da model dosyası olmadığını da denetler.

---

## 11. Klasör yapısı

```
app/                 web + worker (aynı imaj)
  kavsak/            uygulama: main, routers/, sayim.py, rapor.py, gorevler.py, worker_main.py …
  migrations/        Alembic migration'ları
  tests/             pytest
vision/              vision servisi: tespit.py (YOLOX), izleyici.py, analiz.py, servis.py
nginx/               http / https yapılandırma şablonları
web-arayuz/          tek sayfalık arayüz (nginx sunar)
ornekler/            örnek iz dosyaları
demo/demo.sh         sunumda canlı gösterim betiği
compose.yaml  .env.example  yedekle.sh  geri_yukle.sh  rollback.sh  deploy.sh
```
