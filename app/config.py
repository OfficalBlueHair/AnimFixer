"""Uygulama sabitleri ve yollar."""
from __future__ import annotations

import os
import sys

APP_NAME = "AnimFixer"
APP_VERSION = "1.0.0"

# Dil: tr (varsayılan) / en
DEFAULT_LANG = "tr"

# Desteklenen dosya uzantıları grupları
ANIMATION_EXTENSIONS = {
    "fla": "Adobe Animate FLA",
    "xfl": "Adobe Animate XFL",
    "aep": "After Effects AEP",
    "aepx": "After Effects AEPX",
    "psd": "Photoshop PSD",
    "ai": "Illustrator AI",
    "blend": "Blender",
    "zip": "ZIP arşivi",
    "rar": "RAR arşivi",
}

# Yedek dosya uzantıları
BACKUP_EXTENSIONS = (".bak", ".auto", ".tmp", ".autosave", ".recovery", ".old")

# Günlük dosyası
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

LOG_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "animfixer.log")