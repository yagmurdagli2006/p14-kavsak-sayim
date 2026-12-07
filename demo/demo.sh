#!/usr/bin/env bash
# Sunumda canlı gösterim için: ana akışlar ve iş kuralı ihlallerinde dönen durum kodları.
# Kullanım: ./demo/demo.sh [adres]     örn. ./demo/demo.sh https://kavsak8.duckdns.org
set -uo pipefail
B="${1:-http://localhost}"
cd "$(dirname "$0")/.."
O=ornekler
renk() { case "$1" in 2*) printf "\033[32m%s\033[0m" "$1";; *) printf "\033[31m%s\033[0m" "$1";; esac; }
adim() { printf "\n\033[1;36m▶ %s\033[0m\n" "$1"; }
istek() { # açıklama, curl argümanları...
  local aciklama="$1"; shift
  local cikti kod
  cikti=$(curl -s -w $'\n%{http_code}' "$@"); kod="${cikti##*$'\n'}"; GOVDE="${cikti%$'\n'*}"
  printf "  %-58s HTTP %s  %s\n" "$aciklama" "$(renk "$kod")" "$(echo "$GOVDE" | head -c 110)"
}
# Python gerektirmeden (Windows Git Bash'te de çalışsın) JSON alanı okuma
token_al() { sed 's/.*"token":"\([^"]*\)".*/\1/'; }
id_al() { sed 's/^{"id":\([0-9]*\).*/\1/'; }
ozet_al() { echo "toplam=$(grep -o '"toplam":[0-9]*' | head -1 | cut -d: -f2)"; }
bekle() { [ -n "${DEMO_BEKLEME:-}" ] && return; read -r -p $'\n  [Enter] devam…' _; }

adim "1) Sağlık: veritabanı, Redis ve sürüm (commit SHA)"
istek "GET /saglik" "$B/saglik"

adim "2) Kimlik doğrulama ve roller"
istek "Token olmadan kamera listesi → 401" "$B/api/kameralar"
istek "Operatör girişi" -H 'Content-Type: application/json' -d '{"kullanici_adi":"operator","parola":"Operator123!"}' "$B/api/auth/giris"
OP="Authorization: Bearer $(echo "$GOVDE" | token_al)"
istek "Planlamacı girişi" -H 'Content-Type: application/json' -d '{"kullanici_adi":"planlamaci","parola":"Planlamaci123!"}' "$B/api/auth/giris"
PL="Authorization: Bearer $(echo "$GOVDE" | token_al)"
bekle

adim "3) Kamera ve sayım çizgisi (1280×720, çizgi y=400: üst A, alt B)"
istek "Operatör kamera ekler → 201" -H "$OP" -H 'Content-Type: application/json' \
  -d '{"ad":"Demo Kavsak","konum":"Urgup","genislik":1280,"yukseklik":720,"cizgi":{"x1":0,"y1":400,"x2":1280,"y2":400}}' "$B/api/kameralar"
K=$(echo "$GOVDE" | id_al)
istek "Planlamacı kamerayı düzenleyemez → 403" -X PUT -H "$PL" -H 'Content-Type: application/json' -d '{"ad":"x"}' "$B/api/kameralar/$K"
istek "Çizgi noktası görüntü dışında → 422" -H "$OP" -H 'Content-Type: application/json' \
  -d '{"ad":"x","konum":"y","genislik":1280,"yukseklik":720,"cizgi":{"x1":0,"y1":400,"x2":1500,"y2":400}}' "$B/api/kameralar"
istek "Bozuk JSON gövdesi → 400" -H "$OP" -H 'Content-Type: application/json' -d '{"ad": ' "$B/api/kameralar"
istek "Olmayan kamera → 404" -H "$OP" "$B/api/kameralar/999999"
bekle

adim "4) Sayım kuralları (iz dosyasıyla)"
istek "T1: A'dan B'ye geçen tek araç (yükleme → 202)" -H "$OP" -F "dosya=@$O/t1_tek_arac_A_B.json" "$B/api/kameralar/$K/analizler"
A1=$(echo "$GOVDE" | id_al)
istek "T2: geçip geri dönen araç" -H "$OP" -F "dosya=@$O/t2_gecip_geri_donen.json" "$B/api/kameralar/$K/analizler"
A2=$(echo "$GOVDE" | id_al)
istek "Çizgi üstünde zikzak yapan araç" -H "$OP" -F "dosya=@$O/cizgi_ustunde_zikzak.json" "$B/api/kameralar/$K/analizler"
A3=$(echo "$GOVDE" | id_al)
sleep 2
for a in $A1 $A2 $A3; do
  istek "Analiz $a raporu" -H "$OP" "$B/api/analizler/$a/rapor"
  echo "      → $(echo "$GOVDE" | ozet_al)  $(echo "$GOVDE" | grep -o '"yonler":{[^}]*}' | head -1)"
done
bekle

adim "5) Video ve analiz yönetimi kuralları"
istek "Aynı dosya ikinci kez → 200 ve aynı analiz kimliği" -H "$OP" -F "dosya=@$O/t1_tek_arac_A_B.json" "$B/api/kameralar/$K/analizler"
istek "Biçimi bozuk iz dosyası → 422" -H "$OP" -F "dosya=@$O/bozuk_izler.json" "$B/api/kameralar/$K/analizler"
printf 'AVI degil' > /tmp/demo.avi
istek "MP4 olmayan video → 415" -H "$OP" -F "dosya=@/tmp/demo.avi;type=video/x-msvideo" "$B/api/kameralar/$K/analizler"
istek "Planlamacı dosya yükleyemez → 403" -H "$PL" -F "dosya=@$O/karisik_40_arac.json" "$B/api/kameralar/$K/analizler"
bekle

adim "6) Rapor (önbellekli) ve bildirimler"
for i in 1 2; do
  curl -s -o /dev/null -D /tmp/demo_basliklar -H "$PL" "$B/api/kameralar/$K/rapor"
  printf "  Kamera raporu %s. çağrı: %s\n" "$i" "$(grep -i '^x-cache' /tmp/demo_basliklar | tr -d '\r')"
done
istek "Bildirimler" -H "$PL" "$B/api/bildirimler"

adim "7) Giriş denemesi sınırı (aynı kullanıcı, 6 yanlış parola)"
for i in 1 2 3 4 5 6; do
  istek "Yanlış parola denemesi $i" -H 'Content-Type: application/json' -d '{"kullanici_adi":"demo_kaba_kuvvet","parola":"yanlis"}' "$B/api/auth/giris"
done
echo; echo "Bitti. API belgesi: $B/api/docs   ·   Arayüz: $B/"
