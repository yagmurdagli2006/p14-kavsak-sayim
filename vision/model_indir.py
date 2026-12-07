"""İmaj oluşturulurken önceden eğitilmiş modeli indirir ve SHA-256 özetini doğrular."""
import hashlib
import os
import sys
import urllib.request

url, beklenen, hedef = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(os.path.dirname(hedef), exist_ok=True)
urllib.request.urlretrieve(url, hedef)
ozet = hashlib.sha256(open(hedef, "rb").read()).hexdigest()
if ozet != beklenen:
    sys.exit(f"model özeti uyuşmuyor: {ozet} != {beklenen}")
print("model indirildi:", hedef, ozet)
