"""Bozuk / yarım indirilen ZIP arşivi kurtarma yardımcıları."""
from __future__ import annotations

import zipfile
from typing import List, Tuple

from app.utils.diagnose import scan_members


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


def recover_zip(src: str, dst: str) -> int:
    """
    Bozuk ZIP'ten okunabilen üyeleri yeni bir ZIP'e çıkar.
    Önce normal ZipFile denenir; başarısız olursa yerel başlık taraması yapılır
    (kesik deflate akışları kısmen açılır, stored üyeler aynen kurtarılır).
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
        with open(src, "rb") as fh:
            data = fh.read()
    except Exception:
        return 0

    members = scan_members(data)
    seen = set()
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as out:
        for m in members:
            if m.content is None or m.state == "fail" or m.name in seen:
                continue
            seen.add(m.name)
            out.writestr(m.name, m.content)
            recovered += 1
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
        return False, [f"ARŞİV AÇILAMADI: {exc}"]
    return (len(bad) == 0), bad
