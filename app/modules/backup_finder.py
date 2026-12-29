"""Klasördeki yedek / otomatik kayıt dosyalarını bul ve listele."""
from __future__ import annotations

import os
from typing import List, Optional

from app.modules.base import BaseModule, RepairResult
from app.config import BACKUP_EXTENSIONS


class BackupFinderModule(BaseModule):
    name = "backup"
    label = "Yedek / Otomatik Kayıt Bul"
    extensions = ()  # Klasör tabanlı

    def supports(self, path: str) -> bool:
        return os.path.isdir(path)

    def repair(self, path: str, out_path: Optional[str] = None) -> RepairResult:
        """path bir klasör; bu klasördeki yedek dosyaları bulur."""
        result = RepairResult()
        if not os.path.isdir(path):
            result.message = f"Geçerli klasör değil: {path}"
            return result

        found: List[str] = []
        for root, _dirs, files in os.walk(path):
            for fname in files:
                low = fname.lower()
                if any(low.endswith(ext) for ext in BACKUP_EXTENSIONS):
                    found.append(os.path.join(root, fname))

        result.success = len(found) > 0
        result.output_path = path
        if found:
            result.message = f"{len(found)} yedek dosya bulundu."
            for f in found:
                result.add(f)
        else:
            result.message = "Yedek dosya bulunamadı."
        return result