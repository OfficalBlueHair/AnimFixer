"""Bozuk / yarım indirilen ZIP arşivi kurtarma.

RAR için sistemde 'unrar' varsa desteklenir; yoksa kullanıcıya bilgi verilir.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from typing import List, Optional

from app.modules.base import BaseModule, RepairResult
from app.utils.ziputils import list_zip_members, recover_zip, test_zip_integrity


class ArchiveModule(BaseModule):
    name = "archive"
    label = "Arşiv Kurtar (ZIP/RAR)"
    extensions = (".zip", ".rar")

    def repair(self, path: str, out_path: Optional[str] = None) -> RepairResult:
        result = RepairResult()
        if not os.path.exists(path):
            result.message = f"Dosya bulunamadı: {path}"
            return result

        if out_path is None:
            base, ext = os.path.splitext(path)
            out_path = f"{base}_recovered{ext}"

        try:
            from app.utils.fileio import backup
            backup(path)
            result.add("Yedek oluşturuldu.")
        except Exception as exc:
            result.add(f"Yedek oluşturulamadı: {exc}")

        ops = 0

        if path.lower().endswith(".zip"):
            ops = self._recover_zip(path, out_path, result)
        else:
            ops = self._recover_rar(path, out_path, result)

        result.success = ops > 0
        result.output_path = out_path
        if result.success:
            result.message = f"{ops} dosya kurtarıldı. Çıktı: {out_path}"
        else:
            result.message = "Kurtarılabilir dosya bulunamadı."
        return result

    def _recover_zip(self, path: str, out_path: str, result: RepairResult) -> int:
        valid, bad = test_zip_integrity(path)
        if bad:
            for b in bad[:10]:
                result.add(f"Bozuk üye: {b}")
        recovered = recover_zip(path, out_path)
        result.add(f"ZIP integrity: {'geçerli' if valid else 'bozuk (kurtarıldı)'}")
        result.add(f"Kurtarılan üye sayısı: {recovered}")
        return recovered

    def _recover_rar(self, path: str, out_path: str, result: RepairResult) -> int:
        # unrar komut satırı aracı dene.
        unrar = shutil.which("unrar")
        if not unrar:
            result.add("RAR desteği için 'unrar' kurulu değil.")
            result.message = "unrar bulunamadı. Lütfen unrar kurun veya ZIP deneyin."
            return 0

        out_dir = out_path + "_extracted"
        os.makedirs(out_dir, exist_ok=True)
        try:
            # 'unrar x' bozuk parçaları atlayarak çıkarmaya çalışır (-keep-broken)
            subprocess.run(
                [unrar, "x", "-kb", path, out_dir],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as exc:
            result.add(f"unrar çalıştırılamadı: {exc}")
            return 0

        files = [
            os.path.join(r, f)
            for r, _d, fs in os.walk(out_dir)
            for f in fs
        ]
        result.add(f"RAR'dan çıkarılan dosya: {len(files)}")
        return len(files)