"""Onarım sonrası doğrulama: dosya gerçekten hatasız mı (0 hata)?"""
from __future__ import annotations

import zipfile
import xml.etree.ElementTree as ET
from typing import List, Tuple


def verify_zip_file(path: str) -> Tuple[bool, List[str]]:
    """ZIP'i aç, tüm üyeleri oku; XML'leri ayrıştır. Hata listesi boşsa 0 hata."""
    errors: List[str] = []
    try:
        with zipfile.ZipFile(path, "r") as zf:
            infos = zf.infolist()
            if not infos:
                errors.append("ZIP boş (hiç üye yok).")
            for info in infos:
                if info.is_dir():
                    continue
                try:
                    data = zf.read(info.filename)
                except Exception as exc:
                    errors.append(f"Okunamadı: {info.filename} ({exc})")
                    continue
                if info.filename.lower().endswith(".xml"):
                    try:
                        ET.fromstring(data)
                    except Exception as exc:
                        errors.append(f"XML geçersiz: {info.filename} ({exc})")
    except Exception as exc:
        return False, [f"ZIP açılamıyor: {exc}"]
    return len(errors) == 0, errors


def verify_fla_file(path: str) -> Tuple[bool, List[str]]:
    """FLA doğrulaması: ZIP + XML'ler + zorunlu DOMDocument.xml."""
    ok, errors = verify_zip_file(path)
    try:
        with zipfile.ZipFile(path, "r") as zf:
            names = zf.namelist()
    except Exception:
        return False, errors or ["ZIP açılamıyor."]
    if "DOMDocument.xml" not in names:
        errors.append("Zorunlu DOMDocument.xml eksik (Animate projeyi açamaz).")
    return len(errors) == 0, errors


def verify_text_file(path: str) -> Tuple[bool, List[str]]:
    """Metin dosyası doğrulaması: null bayt kalmamış ve geçerli UTF-8 mi?"""
    errors: List[str] = []
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except Exception as exc:
        return False, [f"Okunamadı: {exc}"]
    if b"\x00" in data:
        errors.append("Null bayt kaldı.")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        errors.append(f"Geçersiz UTF-8: {exc}")
    return len(errors) == 0, errors
