"""OpenCV olmadan MP4 tür ve süre denetimi (web imajı küçük kalsın diye).

MP4 dosyası "kutu"lardan (box) oluşur. Dosyanın MP4 olduğu ilk kutunun
'ftyp' olmasından, süresi ise moov/mvhd kutusundaki timescale ve
duration alanlarından okunur.
"""
from __future__ import annotations

import struct
from typing import BinaryIO

MP4_MARKALARI_DISI = {b"qt  "}  # QuickTime .mov dosyaları MP4 sayılmaz


def mp4_mu(bas: bytes) -> bool:
    if len(bas) < 12 or bas[4:8] != b"ftyp":
        return False
    return bas[8:12] not in MP4_MARKALARI_DISI


def _kutular(f: BinaryIO, bas: int, bit: int):
    konum = bas
    while konum + 8 <= bit:
        f.seek(konum)
        baslik = f.read(8)
        if len(baslik) < 8:
            return
        boyut, tur = struct.unpack(">I4s", baslik)
        ust = 8
        if boyut == 1:
            buyuk = f.read(8)
            if len(buyuk) < 8:
                return
            boyut = struct.unpack(">Q", buyuk)[0]
            ust = 16
        elif boyut == 0:
            boyut = bit - konum
        if boyut < ust:
            return
        yield tur, konum + ust, konum + boyut
        konum += boyut


def mp4_suresi(f: BinaryIO, dosya_boyutu: int) -> float | None:
    """Süreyi saniye cinsinden döner; okunamazsa None."""
    try:
        for tur, ic_bas, ic_bit in _kutular(f, 0, dosya_boyutu):
            if tur != b"moov":
                continue
            for alt, a_bas, _a_bit in _kutular(f, ic_bas, ic_bit):
                if alt != b"mvhd":
                    continue
                f.seek(a_bas)
                surum = f.read(4)[0]
                if surum == 1:
                    f.read(16)
                    timescale, sure = struct.unpack(">IQ", f.read(12))
                else:
                    f.read(8)
                    timescale, sure = struct.unpack(">II", f.read(8))
                if timescale == 0:
                    return None
                return sure / timescale
    except (struct.error, IndexError, OSError):
        return None
    return None
