"""Tüm onarma modüllerinin türettiği temel sınıf."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, List, Optional


@dataclass
class RepairResult:
    """Bir onarma işleminin sonucu."""
    success: bool = False
    message: str = ""
    operations: List[str] = field(default_factory=list)
    output_path: Optional[str] = None
    output_bytes: Optional[bytes] = None
    diagnosis: Optional[Any] = None
    verified: bool = False
    verify_errors: List[str] = field(default_factory=list)

    def add(self, text: str) -> None:
        self.operations.append(text)


class BaseModule:
    """Her onarma modülü bu sınıfı miras alır."""

    name: str = "base"
    label: str = "Temel"
    extensions: tuple = ()

    def supports(self, path: str) -> bool:
        return path.lower().endswith(self.extensions)

    def repair(self, path: str, out_path: Optional[str] = None) -> RepairResult:
        """Alt sınıflar tarafından override edilmelidir."""
        raise NotImplementedError

    def _default_output(self, path: str, suffix: str = "_fixed") -> str:
        base, ext = os.path.splitext(path)
        return f"{base}{suffix}{ext}"
