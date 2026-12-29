"""Adobe Animate FLA / XFL dosya onarımı.

FLA aslında bir ZIP arşivi olup içinde XML (document.xml vb.) bulunur.
XFL ise sıkıştırılmamış bir klasör/XML yapısıdır.
"""
from __future__ import annotations

import os
import zipfile
from typing import Optional

from app.modules.base import BaseModule, RepairResult
from app.utils.fileio import backup, read_bytes, write_bytes, write_text
from app.utils.ziputils import recover_zip


class FlaModule(BaseModule):
    name = "fla"
    label = "FLA / XFL Onar"
    extensions = (".fla", ".xfl")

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

        if path.lower().endswith(".fla"):
            ops += self._repair_fla(path, out_path, result)
        else:
            ops += self._repair_xfl(path, out_path, result)

        result.success = True
        result.output_path = out_path
        result.message = f"Onarıldı ({ops} işlem). Çıktı: {out_path}"
        return result

    def _repair_fla(self, path: str, out_path: str, result: RepairResult) -> int:
        """FLA ZIP'ini kurtar ve içindeki XML dosyalarını temizle."""
        tmp_dir = out_path + "__extract__"
        ops = 0

        # 1. Bozuk ZIP'ten okunabilen üyeleri geçici klasöre çıkar.
        try:
            os.makedirs(tmp_dir, exist_ok=True)
            with zipfile.ZipFile(path, "r") as zf:
                for info in zf.infolist():
                    try:
                        data = zf.read(info.filename)
                        target = os.path.join(tmp_dir, info.filename)
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        with open(target, "wb") as fh:
                            fh.write(data)
                        ops += 1
                    except Exception:
                        result.add(f"Atlandı (okunamadı): {info.filename}")
        except Exception as exc:
            result.message = f"FLA açılamadı: {exc}"
            return ops

        # 2. İçindeki XML dosyalarını temizle (null bayt, bozuk satır sonu).
        for root, _dirs, files in os.walk(tmp_dir):
            for fname in files:
                fpath = os.path.join(root, fname)
                if fname.lower().endswith((".xml",)) or self._looks_like_text(fpath):
                    try:
                        cleaned = self._clean_text_bytes(read_bytes(fpath))
                        write_bytes(fpath, cleaned)
                        ops += 1
                        result.add(f"XML temizlendi: {fname}")
                    except Exception:
                        pass

        # 3. Temizlenmiş içeriği yeni FLA (ZIP) olarak geri yaz.
        try:
            with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zout:
                for root, _dirs, files in os.walk(tmp_dir):
                    for fname in files:
                        fpath = os.path.join(root, fname)
                        arcname = os.path.relpath(fpath, tmp_dir)
                        zout.write(fpath, arcname)
            ops += 1
        except Exception as exc:
            result.message = f"Çıktı FLA yazılamadı: {exc}"
            return ops

        # Temizlik
        try:
            import shutil
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass

        return ops

    def _repair_xfl(self, path: str, out_path: str, result: RepairResult) -> int:
        """XFL klasöründeki XML dosyalarını temizle ve kopyala."""
        ops = 0
        if os.path.isdir(path):
            import shutil
            if os.path.exists(out_path):
                shutil.rmtree(out_path, ignore_errors=True)
            shutil.copytree(path, out_path)
            for root, _dirs, files in os.walk(out_path):
                for fname in files:
                    fpath = os.path.join(root, fname)
                    if fname.lower().endswith(".xml"):
                        try:
                            cleaned = self._clean_text_bytes(read_bytes(fpath))
                            write_bytes(fpath, cleaned)
                            ops += 1
                        except Exception:
                            pass
            result.output_path = out_path
        else:
            # Tek dosyaysa olduğu gibi kopyala.
            write_bytes(out_path, read_bytes(path))
            ops = 1
        return ops

    @staticmethod
    def _looks_like_text(path: str) -> bool:
        try:
            with open(path, "rb") as fh:
                chunk = fh.read(512)
            return b"\x00" not in chunk
        except Exception:
            return False

    @staticmethod
    def _clean_text_bytes(data: bytes) -> bytes:
        """Null baytları kaldır ve satır sonlarını düzenle."""
        data = data.replace(b"\x00", b"")
        data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        return data