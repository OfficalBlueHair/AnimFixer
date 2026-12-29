"""Bozuk / yarım indirilen ZIP arşivi kurtarma yardımcıları."""
from __future__ import annotations

import struct
import zipfile
import zlib
from typing import List, Tuple

LOCAL_HDR_SIG = b"\x50\x4B\x03\x04"  # PK\x03\x04


def list_zip_members(path: str) -> List[Tuple[str, int, bool]]:
    """Arşivdeki üyeleri (ad, sıkıştırılmamış boyut, okunabilir mi) listele."""
    result: List[Tuple[str, int, bool]] = []
    try:
        with zipfile.ZipFile(path, "r") as zf:
            for info in zf.infolist():
                ok = True
                try:
                    zf.read(info.filename)
                except Exception:
                    ok = False
                result.append((info.filename, info.file_size, ok))
    except Exception:
        pass
    return result


def _scan_local_headers(data: bytes) -> List[dict]:
    """Dosya içindeki tüm yerel ZIP başlıklarını (PK\x03\x04) tara."""
    members: List[dict] = []
    pos = 0
    n = len(data)
    while True:
        idx = data.find(LOCAL_HDR_SIG, pos)
        if idx == -1:
            break
        if idx + 30 > n:
            break
        # Yerel başlık alanları (30 bayt sabit bölüm)
        (
            _ver,
            _flag,
            method,
            _mtime,
            _mdate,
            _crc,
            csize,
            usize,
            name_len,
            extra_len,
        ) = struct.unpack_from("<HHHHHIIIHH", data, idx + 4)
        name_start = idx + 30
        name_end = name_start + name_len
        extra_end = name_end + extra_len
        if extra_end > n:
            break
        try:
            name = data[name_start:name_end].decode("utf-8", errors="replace")
        except Exception:
            name = f"member_{idx}"
        # Veri segmenti (sıkıştırılmış)
        data_start = extra_end
        data_end = data_start + csize
        members.append({
            "offset": idx,
            "name": name,
            "method": method,
            "csize": csize,
            "usize": usize,
            "data_start": data_start,
            "data_end": data_end,
        })
        pos = idx + 1
    return members


def recover_zip(src: str, dst: str) -> int:
    """
    Bozuk ZIP'ten okunabilen üyeleri yeni bir ZIP'e çıkar.
    Önce normal ZipFile denenir; başarısız olursa yerel başlık taraması yapılır.
    Döndür: başarıyla kurtarılan dosya sayısı.
    """
    recovered = 0

    # Yol 1: normal ZIP
    try:
        with zipfile.ZipFile(src, "r") as zf:
            with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as out:
                for info in zf.infolist():
                    try:
                        out.writestr(info.filename, zf.read(info.filename))
                        recovered += 1
                    except Exception:
                        continue
        if recovered:
            return recovered
    except Exception:
        pass

    # Yol 2: yerel başlık taraması (merkez dizini eksik/bozuk dosyalar için)
    try:
        data = open(src, "rb").read()
    except Exception:
        return 0

    members = _scan_local_headers(data)
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as out:
        for m in members:
            try:
                raw = data[m["data_start"]:m["data_end"]]
                if m["method"] == 8:  # deflate
                    try:
                        content = zlib.decompress(raw, -15)
                    except Exception:
                        # İki kez dene: genellikle zlib/(raw) degrade edebilir.
                        content = zlib.decompress(raw)
                elif m["method"] == 0:  # stored
                    content = raw
                else:
                    continue
                out.writestr(m["name"], content)
                recovered += 1
            except Exception:
                continue
    return recovered


def test_zip_integrity(path: str) -> Tuple[bool, List[str]]:
    """ZIP bütünlüğünü test et; (geçerli mi, bozuk üyeler) döndür."""
    bad: List[str] = []
    try:
        with zipfile.ZipFile(path, "r") as zf:
            for info in zf.infolist():
                try:
                    zf.read(info.filename)
                except Exception:
                    bad.append(info.filename)
    except Exception as exc:
        return False, [f"ARŞIV AÇILAMADI: {exc}"]
    return (len(bad) == 0), bad