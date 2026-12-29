"""After Effects AEP / AEPX proje dosyası onarımı.

AEPX XML tabanlıdır; AEP ikili (binary) formattır. Her ikisi de
null-bayt ve bozuk karakter temizliği ile kurtarıma çalışılır.
"""
from __future__ import annotations

import os
from typing import Optional

from app.modules.base import BaseModule, RepairResult
from app.utils.fileio import backup, read_bytes, read_text, write_bytes, write_text


class AepModule(BaseModule):
    name = "aep"
    label = "AEP / AEPX Onar"
    extensions = (".aep", ".aepx")

    def repair(self, path: str, out_path: Optional[str] = None) -> RepairResult:
        result = RepairResult()
        if not os.path.exists(path):
            result.message = f"Dosya bulunamadı: {path}"
            return result

        if out_path is None:
            out_path = self._default_output(path, "_fixed")

        try:
            backup(path)
            result.add("Yedek oluşturuldu.")
        except Exception as exc:
            result.add(f"Yedek oluşturulamadı: {exc}")

        ops = 0
        is_xml = path.lower().endswith(".aepx")

        try:
            raw = read_bytes(path)
        except Exception as exc:
            result.message = f"Okunamadı: {exc}"
            return result

        # 1. Null baytları kaldır.
        cleaned = raw.replace(b"\x00", b"")
        if cleaned != raw:
            ops += 1
            result.add("Null baytlar temizlendi.")

        # 2. AEPX ise XML'i satır sonlarını düzelt ve yaz.
        if is_xml:
            try:
                text = read_text(path)
                text = text.replace("\r\n", "\n").replace("\r", "\n")
                write_text(out_path, text, encoding="utf-8")
                ops += 1
                result.add("AEPX XML normalize edildi (utf-8).")
            except Exception as exc:
                # Yedekle yoksa ham temizlenmiş veriyi yaz.
                write_bytes(out_path, cleaned)
                result.add(f"XML normalize edilemedi, ham veri yazıldı: {exc}")
        else:
            # AEP ikilisi: temizlenmiş baytları yaz.
            write_bytes(out_path, cleaned)
            ops += 1
            result.add("AEP ikili verisi temizlendi.")

        result.success = True
        result.output_path = out_path
        result.message = f"Onarıldı ({ops} işlem). Çıktı: {out_path}"
        return result