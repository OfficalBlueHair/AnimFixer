"""Güvenli dosya okuma/yazma ve yedekleme işlemleri."""
from __future__ import annotations

import os
import shutil
import time
from typing import Tuple


def backup(path: str) -> str:
    """Dosyanın zaman damgalı bir yedeğini oluştur ve yedek yolunu döndür."""
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    base, ext = os.path.splitext(path)
    backup_path = f"{base}.bak_{stamp}{ext}"
    shutil.copy2(path, backup_path)
    return backup_path


def read_bytes(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def write_bytes(path: str, data: bytes) -> None:
    with open(path, "wb") as fh:
        fh.write(data)


def read_text(path: str, encodings: Tuple[str, ...] = ("utf-8", "latin-1", "cp1254")) -> str:
    """Birden fazla kodlama deneyerek metni oku."""
    data = read_bytes(path)
    last_error: Exception | None = None
    for enc in encodings:
        try:
            return data.decode(enc)
        except UnicodeDecodeError as exc:
            last_error = exc
    # Son çare: hatalı karakterleri yok say.
    return data.decode("utf-8", errors="replace")


def write_text(path: str, text: str, encoding: str = "utf-8") -> None:
    write_bytes(path, text.encode(encoding))


def ensure_unique(path: str) -> str:
    """Dosya varsa sonuna (1), (2)... ekleyerek benzersiz yol döndür."""
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    i = 1
    while True:
        cand = f"{base} ({i}){ext}"
        if not os.path.exists(cand):
            return cand
        i += 1