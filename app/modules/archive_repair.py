"""Bozuk / yarım indirilen arşiv kurtarma (ZIP; RAR için unrar).

ZIP: tanı -> yerel başlık taramasıyla kurtar -> yeni ZIP yaz -> doğrula (0 hata).
RAR: sistemde 'unrar' varsa çıkarılır; yoksa kullanıcıya bilgi verilir.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from typing import Optional

from app.modules.base import BaseModule, RepairResult
from app.utils.diagnose import diagnose_file, format_diagnosis
from app.utils.fileio import backup
from app.utils.verify import verify_zip_file
from app.utils.ziputils import recover_zip


class ArchiveModule(BaseModule):
    name = "archive"
    label = "Arşiv Kurtar (ZIP/RAR)"
    extensions = (".zip", ".rar")

    def repair(self, path: str, out_path: Optional[str] = None) -> RepairResult:
        result = RepairResult()
        if not os.path.exists(path):
            result.message = f"Dosya bulunamadı: {path}"
            return result

        if path.lower().endswith(".rar"):
            return self._recover_rar(path, out_path, result)

        # --- ZIP ---
        diag = diagnose_file(path)
        result.diagnosis = diag
        for line in format_diagnosis(diag):
            result.add(line)

        if diag.verdict == "kurtarilamaz":
            result.success = False
            result.message = diag.summary
            return result

        if out_path is None:
            out_path = self._default_output(path, "_recovered")

        try:
            backup(path)
            result.add("Yedek oluşturuldu.")
        except Exception as exc:
            result.add(f"Yedek oluşturulamadı: {exc}")

        partial = sum(1 for m in diag.members if m.state == "partial")
        if partial:
            result.add(f"Not: {partial} üye kesik/yarım kurtarıldı.")

        recovered = recover_zip(path, out_path)
        if recovered <= 0:
            result.success = False
            result.message = "Kurtarılabilir dosya bulunamadı."
            return result

        ok, errors = verify_zip_file(out_path)
        result.verified = ok
        result.verify_errors = errors
        result.output_path = out_path
        result.success = ok
        if ok:
            result.add(f"Kurtarılan üye: {recovered}. Doğrulama: 0 hata.")
            result.message = f"{recovered} dosya kurtarıldı, doğrulandı: 0 hata. Çıktı: {out_path}"
        else:
            result.add(f"Doğrulama: {len(errors)} hata kaldı:")
            for err in errors[:20]:
                result.add(f"  - {err}")
            result.message = (f"{recovered} dosya kurtarıldı ama {len(errors)} hata kaldı. "
                              f"Çıktı: {out_path}")
        return result

    def _recover_rar(self, path: str, out_path: Optional[str],
                     result: RepairResult) -> RepairResult:
        if out_path is None:
            base, ext = os.path.splitext(path)
            out_path = f"{base}_recovered{ext}"

        unrar = shutil.which("unrar")
        if not unrar:
            result.add("RAR desteği için 'unrar' kurulu değil.")
            result.message = "unrar bulunamadı. Lütfen unrar kurun veya dosyayı ZIP olarak deneyin."
            return result

        try:
            backup(path)
            result.add("Yedek oluşturuldu.")
        except Exception as exc:
            result.add(f"Yedek oluşturulamadı: {exc}")

        out_dir = out_path + "_extracted"
        os.makedirs(out_dir, exist_ok=True)
        try:
            subprocess.run(
                [unrar, "x", "-kb", path, out_dir],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as exc:
            result.add(f"unrar çalıştırılamadı: {exc}")
            result.message = f"unrar çalıştırılamadı: {exc}"
            return result

        files = [os.path.join(r, f) for r, _d, fs in os.walk(out_dir) for f in fs]
        result.add(f"RAR'dan çıkarılan dosya: {len(files)}")
        result.success = len(files) > 0
        result.output_path = out_dir
        result.verified = len(files) > 0
        result.message = (f"{len(files)} dosya çıkarıldı: {out_dir}" if files
                          else "Kurtarılabilir dosya bulunamadı.")
        return result
