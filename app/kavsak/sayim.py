"""Sayım çizgisi geometrisi ve sayım kuralları (iş kuralı 3 ve 4).

Bu modül tespitten tamamen bağımsızdır: girdi yalnızca izlerdir
(kare, iz kimliği, araç türü, x, y). Böylece kurallar video yerine
iz dosyasıyla test edilebilir.

Taraf tanımı: Çizgi (x1, y1) noktasından (x2, y2) noktasına doğru
ilerlerken ekranda SOL tarafta kalan bölge "A", SAĞ tarafta kalan bölge
"B"dir. Görüntü koordinatlarında y aşağı doğru büyüdüğü için, soldan
sağa çizilen yatay bir çizginin ÜSTÜ A, ALTI B olur.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

EPS = 1e-9

A_B = "A→B"
B_A = "B→A"


@dataclass(frozen=True)
class Cizgi:
    x1: float
    y1: float
    x2: float
    y2: float


@dataclass(frozen=True)
class Nokta:
    kare: int
    x: float
    y: float


@dataclass
class SayilanArac:
    iz_kimligi: str
    arac_turu: str
    yon: str
    kare: int  # çizginin ilk kesildiği kare


def _capraz(ax, ay, bx, by, cx, cy) -> float:
    """(b - a) x (c - a) vektörel çarpımı."""
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def taraf(cizgi: Cizgi, x: float, y: float) -> str | None:
    """Noktanın çizginin hangi tarafında olduğu: "A", "B" ya da tam üstündeyse None."""
    c = _capraz(cizgi.x1, cizgi.y1, cizgi.x2, cizgi.y2, x, y)
    if abs(c) <= EPS:
        return None
    return "A" if c < 0 else "B"


def _parca_uzerinde(px, py, qx, qy, rx, ry) -> bool:
    """r noktası p-q parçasının sınır kutusunda mı (doğrusal olduğu biliniyorken)."""
    return (
        min(px, qx) - EPS <= rx <= max(px, qx) + EPS
        and min(py, qy) - EPS <= ry <= max(py, qy) + EPS
    )


def parcalar_kesisir(p1, p2, q1, q2) -> bool:
    """p1-p2 ve q1-q2 doğru parçaları kesişiyor ya da değiyor mu."""
    d1 = _capraz(q1[0], q1[1], q2[0], q2[1], p1[0], p1[1])
    d2 = _capraz(q1[0], q1[1], q2[0], q2[1], p2[0], p2[1])
    d3 = _capraz(p1[0], p1[1], p2[0], p2[1], q1[0], q1[1])
    d4 = _capraz(p1[0], p1[1], p2[0], p2[1], q2[0], q2[1])

    if ((d1 > EPS and d2 < -EPS) or (d1 < -EPS and d2 > EPS)) and (
        (d3 > EPS and d4 < -EPS) or (d3 < -EPS and d4 > EPS)
    ):
        return True
    if abs(d1) <= EPS and _parca_uzerinde(q1[0], q1[1], q2[0], q2[1], p1[0], p1[1]):
        return True
    if abs(d2) <= EPS and _parca_uzerinde(q1[0], q1[1], q2[0], q2[1], p2[0], p2[1]):
        return True
    if abs(d3) <= EPS and _parca_uzerinde(p1[0], p1[1], p2[0], p2[1], q1[0], q1[1]):
        return True
    if abs(d4) <= EPS and _parca_uzerinde(p1[0], p1[1], p2[0], p2[1], q2[0], q2[1]):
        return True
    return False


def iz_degerlendir(cizgi: Cizgi, noktalar: list[Nokta]) -> tuple[str | None, int | None]:
    """Tek bir izi değerlendirir. Sayılıyorsa (yön, kesme karesi), değilse (None, None).

    Kural 4:
      * Yön, izin ilk ve son konumunun hangi tarafta olduğuna göre bulunur.
        (Tam çizgi üstündeki noktaların tarafı yoktur; yön için çizgi
        dışındaki ilk ve son nokta kullanılır.)
      * İlk ve son konum aynı taraftaysa sayılmaz (geçip geri dönen araç).
      * İzin yolu çizgi PARÇASINI hiç kesmiyorsa sayılmaz (uzantıdan geçen araç).
      * Çizgi üstünde ileri geri gidip gelmek sayıyı artırmaz (iz en fazla bir kez sayılır).
    """
    if len(noktalar) < 2:
        return None, None
    sirali = sorted(noktalar, key=lambda n: n.kare)

    taraflar = [taraf(cizgi, n.x, n.y) for n in sirali]
    ilk = next((t for t in taraflar if t is not None), None)
    son = next((t for t in reversed(taraflar) if t is not None), None)
    if ilk is None or son is None or ilk == son:
        return None, None

    c1 = (cizgi.x1, cizgi.y1)
    c2 = (cizgi.x2, cizgi.y2)
    kesme_karesi = None
    for onceki, sonraki in zip(sirali, sirali[1:]):
        if parcalar_kesisir((onceki.x, onceki.y), (sonraki.x, sonraki.y), c1, c2):
            kesme_karesi = sonraki.kare
            break
    if kesme_karesi is None:
        return None, None

    return (A_B if ilk == "A" else B_A), kesme_karesi


def izleri_say(cizgi: Cizgi, satirlar: list[dict]) -> list[SayilanArac]:
    """satirlar: {"kare", "iz_kimligi", "arac_turu", "x", "y"} sözlükleri."""
    gruplar: dict[str, list[Nokta]] = defaultdict(list)
    turler: dict[str, Counter] = defaultdict(Counter)
    for s in satirlar:
        iz = str(s["iz_kimligi"])
        gruplar[iz].append(Nokta(int(s["kare"]), float(s["x"]), float(s["y"])))
        turler[iz][s["arac_turu"]] += 1

    sonuc: list[SayilanArac] = []
    for iz, noktalar in gruplar.items():
        yon, kare = iz_degerlendir(cizgi, noktalar)
        if yon is None:
            continue
        # Bir izde tür birden fazla kez değişmişse en sık görülen tür alınır.
        tur = sorted(turler[iz].items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        sonuc.append(SayilanArac(iz_kimligi=iz, arac_turu=tur, yon=yon, kare=kare))
    sonuc.sort(key=lambda s: (s.kare, s.iz_kimligi))
    return sonuc
