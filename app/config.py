"""Uygulama sabitleri ve yollar."""
from __future__ import annotations

import os
import sys
import tempfile

APP_NAME = "AnimFixer"
APP_VERSION = "1.2.0"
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

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def user_data_dir() -> str:
    """İşletim sistemine uygun, yazılabilir kullanıcı veri klasörü."""
    home = os.path.expanduser("~")
    try:
        if os.name == "nt":
            base = os.environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        elif sys.platform == "darwin":
            base = os.path.join(home, "Library", "Application Support")
        else:
            base = os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share")
        path = os.path.join(base, "AnimFixer")
        os.makedirs(path, exist_ok=True)
        return path
    except Exception:
        path = os.path.join(tempfile.gettempdir(), "AnimFixer")
        os.makedirs(path, exist_ok=True)
        return path


DATA_DIR = user_data_dir()
LOG_DIR = os.path.join(DATA_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "animfixer.log")

# Otomasyon (guard) dosyaları
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
EVENTS_FILE = os.path.join(DATA_DIR, "events.json")
LOCK_FILE = os.path.join(DATA_DIR, "guard.lock")
RECENT_FILE = os.path.join(DATA_DIR, "recent.json")