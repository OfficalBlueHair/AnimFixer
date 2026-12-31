"""Metin tabanlı proje dosyası temizleyici (null bayt, encoding, satır sonu)."""
from __future__ import annotations

import os
from typing import Optional

from app.modules.base import BaseModule, RepairResult
from app.utils.fileio import backup, read_bytes, read_text, write_bytes, write_text
from app.utils.verify import verify_text_file


class CleanTextModule(BaseModule):
    name = "clean"
    label = "Metin Dosyası Temizle"
    extensions = (".txt", ".xml", ".json", ".js", ".jsx", ".jsxbin", ".py", ".html", ".css")

    def repair(self, path: str, out_path: Optional[str] = None) -> RepairResult:
        result = RepairResult()
        if not os.path.exists(path):
            result.message = f"Dosya bulunamadı: {path}"
            return result

        if out_path is None:
            out_path = self._default_output(path, "_cleaned")

        try:
            backup(path)
            result.add("Yedek oluşturuldu.")
        except Exception as exc:
            result.add(f"Yedek oluşturulamadı: {exc}")

        ops = 0
        raw = read_bytes(path)

        # 1. Null baytları kaldır.
        cleaned = raw.replace(b"\x00", b"")
        if cleaned != raw:
            ops += 1
            result.add("Null baytlar kaldırıldı.")

        # 2. Metni çöz, satır sonlarını düzelt, utf-8 olarak yaz.
        try:
            text = read_text(path)
        except Exception:
            text = cleaned.decode("utf-8", errors="replace")

        text = text.replace("\r\n", "\n").replace("\r", "\n")
        try:
            write_text(out_path, text, encoding="utf-8")
        except Exception:
            write_bytes(out_path, cleaned)
        ops += 1
        result.add("UTF-8 olarak normalize edildi.")

        ok, errors = verify_text_file(out_path)
        result.verified = ok
        result.verify_errors = errors
        result.success = ok
        result.output_path = out_path
        if ok:
            result.add("Doğrulama: 0 hata (geçerli UTF-8, null bayt yok).")
            result.message = f"Temizlendi ve doğrulandı: 0 hata. Çıktı: {out_path}"
        else:
            for err in errors[:20]:
                result.add(f"  - {err}")
            result.message = f"Temizlendi ama {len(errors)} hata kaldı. Çıktı: {out_path}"
        return result