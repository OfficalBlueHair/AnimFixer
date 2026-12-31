"""Bağımsız tanı modülü: seçilen dosyanın neden bozuk olduğunu raporlar."""
from __future__ import annotations

import os
from typing import Optional

from app.modules.base import BaseModule, RepairResult
from app.utils.diagnose import diagnose_file, format_diagnosis


class DiagnoseModule(BaseModule):
    name = "diagnose"
    label = "Tanıla (Neden Bozuk?)"
    extensions = ()

    def supports(self, path: str) -> bool:
        return os.path.isfile(path)

    def repair(self, path: str, out_path: Optional[str] = None) -> RepairResult:
        result = RepairResult()
        if not os.path.exists(path):
            result.message = f"Dosya bulunamadı: {path}"
            return result

        diag = diagnose_file(path)
        result.diagnosis = diag
        result.operations = format_diagnosis(diag)
        result.success = diag.verdict == "saglam"
        result.verified = diag.verdict == "saglam"
        result.verify_errors = list(diag.reasons)
        result.message = diag.summary
        return result
