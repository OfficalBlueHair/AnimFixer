"""Dosya başlığı (magic byte) tabanlı gerçek tür tespiti ve uzantı düzeltmesi."""
from __future__ import annotations

import os
from typing import List, Optional, Tuple

from app.modules.base import BaseModule, RepairResult


# (magic bytes, gerçek uzantı, açıklama)
MAGIC_SIGNATURES: List[Tuple[bytes, str, str]] = [
    (b"\x50\x4B\x03\x04", ".zip", "ZIP arşivi (FLA/XFL da ZIP tabanlıdır)"),
    (b"\x52\x61\x72\x21", ".rar", "RAR arşivi"),
    (b"\x25\x50\x44\x46", ".pdf", "PDF belgesi"),
    (b"\xFF\xD8\xFF", ".jpg", "JPEG görseli"),
    (b"\x89\x50\x4E\x47", ".png", "PNG görseli"),
    (b"\x47\x49\x46\x38", ".gif", "GIF görseli"),
    (b"\x25\x50\x53", ".ps", "PostScript / EPS"),
    (b"\x3C\x3F\x78\x6D\x6C", ".xml", "XML metin dosyası"),
    (b"\x7B\x5C\x5C\x72\x74\x66\x31", ".rtf", "RTF belgesi"),
    (b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1", ".doc", "Microsoft OLE2 (DOC/XLS/PPT eski)"),
]


class HeaderModule(BaseModule):
    name = "header"
    label = "Başlık / Uzantı Düzelt"
    extensions = ()  # Tüm dosyaları destekle

    def supports(self, path: str) -> bool:
        return os.path.isfile(path)

    def repair(self, path: str, out_path: Optional[str] = None) -> RepairResult:
        result = RepairResult()
        if not os.path.exists(path):
            result.message = f"Dosya bulunamadı: {path}"
            return result

        try:
            with open(path, "rb") as fh:
                head = fh.read(32)
        except Exception as exc:
            result.message = f"Okunamadı: {exc}"
            return result

        detected: Optional[Tuple[bytes, str, str]] = None
        for magic, ext, desc in MAGIC_SIGNATURES:
            if head.startswith(magic):
                detected = (magic, ext, desc)
                break

        current_ext = os.path.splitext(path)[1].lower()
        result.add(f"Geçerli uzantı: {current_ext or '(yok)'}")

        if detected:
            magic, ext, desc = detected
            result.add(f"Tespit edilen tür: {desc} ({ext})")
            result.add(f"Magic byte: {magic.hex().upper()}")
            if current_ext != ext:
                if out_path is None:
                    base = os.path.splitext(path)[0]
                    out_path = f"{base}_fixed{ext}"
                try:
                    from app.utils.fileio import backup, read_bytes, write_bytes
                    backup(path)
                    write_bytes(out_path, read_bytes(path))
                    result.add(f"Kopyalandı: {out_path}")
                    result.success = True
                    result.output_path = out_path
                    result.message = f"Uzantı düzeltildi: {current_ext} -> {ext}"
                except Exception as exc:
                    result.message = f"Kopyalama hatası: {exc}"
            else:
                result.success = True
                result.output_path = path
                result.message = f"Zaten doğru uzantı ({ext})."
        else:
            result.message = "Tanımlanamaz dosya başlığı."
            result.success = False

        return result