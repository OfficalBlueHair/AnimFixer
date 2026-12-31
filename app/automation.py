"""Otomasyon: Adobe Animate projelerini izle, sağlam halini yedekle, 0x00 olursa kurtar.

Çalışma biçimi:
  * Arka plan gözcüsü yalnızca Adobe Animate çalışırken klasörleri tarar;
    Animate kapalıyken 5 saniyede bir sadece süreç kontrolü yapar (düşük RAM/CPU).
  * Her kayıtta (dosya değiştiğinde) sağlamsa son sağlam kopya yenilenir ve
    bir önceki kopya silinir (MAX_SNAPSHOTS = 1).
  * Dosya bir gün 0x00/bozuk hale gelirse son sağlam yedekten
    "<ad>_KurtarıldıAnimFix.fla" kopyası oluşturulur ve olay kaydedilir.
  * Uygulama açılışında bekleyen olaylar "Projeniz kurtarıldı!" diye gösterilir.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from typing import Dict, List, Optional

from app.config import BACKUP_DIR, CONFIG_FILE, EVENTS_FILE, LOCK_FILE
from app.utils.diagnose import diagnose_file

POLL_SECONDS = 2          # Animate açıkken tarama aralığı (saniye)
IDLE_POLL_SECONDS = 5     # Animate kapalıyken sadece süreç kontrolü
MAX_SNAPSHOTS = 1         # her dosya için yalnızca son sağlam kopya tutulur
WATCH_EXTENSIONS = (".fla", ".xfl")
RECOVERED_SUFFIX = "_KurtarıldıAnimFix"  # kurtarılan dosya adı: <ad>_KurtarıldıAnimFix.fla

DEFAULT_CONFIG = {"enabled": False, "folders": [], "poll_seconds": POLL_SECONDS,
                  "only_when_animate_runs": True}


# --------------------------------------------------------------------------- yapılandırma
def _atomic_write_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load_config() -> dict:
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
    except Exception:
        cfg = {}
    merged = dict(DEFAULT_CONFIG)
    if isinstance(cfg, dict):
        merged.update({k: v for k, v in cfg.items() if k in DEFAULT_CONFIG})
    return merged


def save_config(cfg: dict) -> None:
    _atomic_write_json(CONFIG_FILE, cfg)


# --------------------------------------------------------------------------- olaylar
def _load_events() -> List[dict]:
    try:
        with open(EVENTS_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def append_events(events: List[dict]) -> None:
    if not events:
        return
    data = _load_events()
    data.extend(events)
    try:
        _atomic_write_json(EVENTS_FILE, data)
    except Exception:
        pass


def pop_events() -> List[dict]:
    """Bekleyen olayları al ve dosyayı temizle."""
    events = _load_events()
    if events:
        try:
            os.remove(EVENTS_FILE)
        except OSError:
            pass
    return events


# --------------------------------------------------------------------------- klasörler / Animate
def default_folders() -> List[str]:
    """Varsayılan izleme klasörleri: masaüstü + belgeler (varsa)."""
    home = os.path.expanduser("~")
    cands = [
        os.path.join(home, "Desktop"),
        os.path.join(home, "Masaüstü"),
        os.path.join(home, "Documents"),
        os.path.join(home, "Belgeler"),
    ]
    out: List[str] = []
    seen = set()
    for c in cands:
        if os.path.isdir(c):
            real = os.path.realpath(c)
            if real not in seen:
                seen.add(real)
                out.append(c)
    return out or [home]


def detect_adobe_animate() -> List[dict]:
    """Kurulu Adobe Animate kopyalarını bul (crack/orijinal, 2020/2025... fark etmez)."""
    found: List[dict] = []
    bases: List[str] = []
    if os.name == "nt":
        for env in ("ProgramFiles", "ProgramFiles(x86)"):
            b = os.environ.get(env)
            if b:
                bases.append(os.path.join(b, "Adobe"))
    elif sys.platform == "darwin":
        bases.append("/Applications")
    else:
        home = os.path.expanduser("~")
        bases += [
            os.path.join(home, ".wine", "drive_c", "Program Files", "Adobe"),
            os.path.join(home, ".wine", "drive_c", "Program Files (x86)", "Adobe"),
        ]

    for base in bases:
        if not os.path.isdir(base):
            continue
        for entry in sorted(glob.glob(os.path.join(base, "*Animate*"))):
            if not os.path.isdir(entry):
                continue
            exe = None
            for root, dirs, files in os.walk(entry):
                depth = root[len(entry):].count(os.sep)
                if depth > 3:
                    dirs[:] = []
                    continue
                for f in files:
                    if f.lower() in ("animate.exe", "animate"):
                        exe = os.path.join(root, f)
                        break
                if exe:
                    break
            if all(f["path"] != entry for f in found):
                found.append({"path": entry, "exe": exe,
                              "version": os.path.basename(entry)})
    return found


def guard_command() -> List[str]:
    """Arka plan gözcüsünü başlatacak komut satırı."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "--guard"]
    main_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
    return [sys.executable, main_py, "--guard"]


def _proc_cmdlines_linux() -> List[str]:
    """Linux /proc'undan çalışan süreç komut satırlarını oku (harici komut yok, düşük maliyet)."""
    out: List[str] = []
    try:
        entries = os.listdir("/proc")
    except OSError:
        return out
    for name in entries:
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/cmdline", "rb") as fh:
                raw = fh.read(4096)
        except OSError:
            continue
        if raw:
            out.append(raw.replace(b"\x00", b" ").decode("utf-8", "replace"))
    return out


def is_adobe_animate_running() -> bool:
    """Adobe Animate (herhangi bir sürüm, orijinal/crack) çalışıyor mu?"""
    try:
        if os.name == "nt":
            import subprocess
            try:
                cp = subprocess.run(
                    ["tasklist", "/FI", "IMAGENAME eq Animate.exe", "/NH"],
                    capture_output=True, text=True, timeout=8,
                    creationflags=0x08000000)
                return "animate.exe" in (cp.stdout or "").lower()
            except Exception:
                return False
        if sys.platform == "darwin":
            import subprocess
            cp = subprocess.run(["pgrep", "-f", "Adobe Animate"],
                                capture_output=True, text=True, timeout=8)
            return cp.returncode == 0 and bool(cp.stdout.strip())
        for line in _proc_cmdlines_linux():
            low = line.lower()
            if "animate.exe" in low or "adobe animate" in low or "/animate" in low:
                if "animfixer" not in low and "--guard" not in low:
                    return True
        return False
    except Exception:
        return False


# --------------------------------------------------------------------------- yedek deposu
class BackupStore:
    """Sağlam FLA kopyalarını tutar: backups/<dosya-anahtarı>/<zaman>_<hash>.fla"""

    def __init__(self, root: str = BACKUP_DIR):
        self.root = root
        os.makedirs(root, exist_ok=True)
        self.manifest_path = os.path.join(root, "manifest.json")
        self.manifest = self._load()

    def _load(self) -> dict:
        try:
            with open(self.manifest_path, "r", encoding="utf-8") as fh:
                m = json.load(fh)
                if isinstance(m, dict) and isinstance(m.get("files"), dict):
                    return m
        except Exception:
            pass
        return {"files": {}}

    def _save(self) -> None:
        try:
            _atomic_write_json(self.manifest_path, self.manifest)
        except Exception:
            pass

    @staticmethod
    def _key(path: str) -> str:
        return hashlib.sha1(os.path.abspath(path).encode("utf-8", "replace")).hexdigest()[:16]

    @staticmethod
    def _sha256(path: str) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    def snapshots(self, path: str) -> List[dict]:
        return list(self.manifest["files"].get(self._key(path), {}).get("snapshots", []))

    def latest(self, path: str) -> Optional[str]:
        snaps = self.snapshots(path)
        if not snaps:
            return None
        p = os.path.join(self.root, snaps[-1]["file"])
        return p if os.path.isfile(p) else None

    def snapshot(self, path: str) -> Optional[str]:
        """Dosyanın şu anki halini yedekle. Yeni yedek yazıldıysa yolunu döndür."""
        try:
            digest = self._sha256(path)
        except OSError:
            return None
        key = self._key(path)
        rec = self.manifest["files"].setdefault(
            key, {"path": os.path.abspath(path), "snapshots": []})
        if rec["snapshots"] and rec["snapshots"][-1].get("sha256") == digest:
            return None  # içerik değişmemiş
        os.makedirs(os.path.join(self.root, key), exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        rel = os.path.join(key, f"{stamp}_{digest[:8]}{os.path.splitext(path)[1]}")
        dst = os.path.join(self.root, rel)
        try:
            shutil.copy2(path, dst)
        except OSError:
            return None
        rec["snapshots"].append({"file": rel, "ts": time.time(),
                                 "size": os.path.getsize(dst), "sha256": digest})
        while len(rec["snapshots"]) > MAX_SNAPSHOTS:
            old = rec["snapshots"].pop(0)
            try:
                os.remove(os.path.join(self.root, old["file"]))
            except OSError:
                pass
        self._save()
        return dst


def restore_copy(original: str, snapshot: str) -> str:
    """Son sağlam yedeği orijinalin yanına '<ad>_KurtarıldıAnimFix.fla' olarak kopyala.

    Aynı adlı kurtarma dosyası zaten varsa üzerine yazmaz (çakışma/veri kaybı
    olmaması için) '_2', '_3' … ekler.
    """
    base, ext = os.path.splitext(original)
    candidate = f"{base}{RECOVERED_SUFFIX}{ext}"
    i = 2
    while os.path.exists(candidate):
        candidate = f"{base}{RECOVERED_SUFFIX}_{i}{ext}"
        i += 1
    shutil.copy2(snapshot, candidate)
    return candidate


# --------------------------------------------------------------------------- gözcü mantığı
class Guard:
    """Klasörleri tarar: sağlamı yedekler, bozulanı son yedekten kurtarır."""

    def __init__(self, store: Optional[BackupStore] = None):
        self.store = store or BackupStore()
        self._seen: Dict[str, dict] = {}  # path -> {"sig": (size, mtime_ns), "stable": bool}

    def scan(self, folders: List[str]) -> List[dict]:
        """Bir tur tarama yap. Oluşan olayları (kurtarma) döndür."""
        events: List[dict] = []
        for folder in folders:
            if not os.path.isdir(folder):
                continue
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for fn in files:
                    if not fn.lower().endswith(WATCH_EXTENSIONS):
                        continue
                    path = os.path.join(root, fn)
                    try:
                        st = os.stat(path)
                    except OSError:
                        continue
                    if st.st_size == 0:
                        continue
                    sig = (st.st_size, st.st_mtime_ns)
                    info = self._seen.get(path)
                    if info is None or info["sig"] != sig:
                        # yeni veya değişmiş: bir sonraki taramada sabit mi diye bekle
                        self._seen[path] = {"sig": sig, "stable": False}
                        continue
                    if info["stable"]:
                        continue
                    info["stable"] = True  # iki taramadır aynı → işle
                    try:
                        ev = self._handle(path)
                    except Exception:
                        ev = None
                    if ev:
                        events.append(ev)
        return events

    def _handle(self, path: str) -> Optional[dict]:
        diag = diagnose_file(path)
        if diag.verdict == "saglam":
            self.store.snapshot(path)
            return None
        if diag.verdict in ("kismen", "kurtarilamaz"):
            snap = self.store.latest(path)
            if not snap:
                return None
            # Aynı yedekten zaten kurtarma kopyası varsa tekrar üretme (gözcü yeniden başlayınca).
            if self._already_restored(path, snap):
                return None
            restored = restore_copy(path, snap)
            return {
                "type": "recovered",
                "path": os.path.abspath(path),
                "restored": restored,
                "ts": time.time(),
                "summary": diag.summary,
            }
        return None

    @staticmethod
    def _already_restored(original: str, snapshot: str) -> bool:
        """Orijinalin yanında bu yedekle aynı içerikte bir kurtarma kopyası var mı?"""
        base, ext = os.path.splitext(original)
        try:
            snap_hash = BackupStore._sha256(snapshot)
        except OSError:
            return False
        patterns = (f"{RECOVERED_SUFFIX}*", "_kurtarildi*")
        for pat in patterns:
            for cand in glob.glob(glob.escape(base) + pat + glob.escape(ext)):
                try:
                    if BackupStore._sha256(cand) == snap_hash:
                        return True
                except OSError:
                    continue
        return False


# --------------------------------------------------------------------------- kilit (tek gözcü)
def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            h = ctypes.windll.kernel32.OpenProcess(0x1000, 0, pid)
            if not h:
                return False
            ctypes.windll.kernel32.CloseHandle(h)
            return True
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def guard_running() -> Optional[int]:
    """Çalışan gözcünün PID'i (yoksa None)."""
    try:
        with open(LOCK_FILE, "r", encoding="utf-8") as fh:
            pid = int(fh.read().strip())
    except Exception:
        return None
    return pid if _pid_alive(pid) else None


def acquire_lock() -> Optional[str]:
    """Gözcü kilidini al. Alınamazsa (başka gözcü çalışıyorsa) None."""
    for _ in range(2):
        try:
            fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return LOCK_FILE
        except FileExistsError:
            if guard_running():
                return None
            try:
                os.remove(LOCK_FILE)  # bayat kilit
            except OSError:
                return None
        except Exception:
            return None
    return None


def release_lock(_lock: Optional[str] = None) -> None:
    try:
        with open(LOCK_FILE, "r", encoding="utf-8") as fh:
            pid = int(fh.read().strip())
        if pid == os.getpid():
            os.remove(LOCK_FILE)
    except Exception:
        pass


# --------------------------------------------------------------------------- arka plan işçisi
class GuardThread(threading.Thread):
    """GUI içinde çalışan gözcü iş parçacığı; olayları events.json'a yazar."""

    def __init__(self, folders: List[str], poll_seconds: float = POLL_SECONDS):
        super().__init__(daemon=True)
        self.folders = list(folders)
        self.poll_seconds = poll_seconds
        self._stop_event = threading.Event()
        self.guard = Guard()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        was_running = False
        while not self._stop_event.is_set():
            try:
                running = is_adobe_animate_running()
                if running or was_running:
                    events = self.guard.scan(self.folders)
                    if events:
                        append_events(events)
                was_running = running
                wait = self.poll_seconds if running else IDLE_POLL_SECONDS
            except Exception:
                wait = IDLE_POLL_SECONDS
            self._stop_event.wait(wait)


def run_headless() -> None:
    """--guard modu: GUI olmadan arka planda izle (otomatik başlatma için).

    Animate açıkken poll_seconds aralıkla tarar; kapalıyken 5 sn'de bir
    yalnızca süreç kontrolü yapar. Animate kapanınca son bir tarama yapar.
    """
    lock = acquire_lock()
    if not lock:
        return
    try:
        cfg = load_config()
        if not cfg.get("enabled"):
            return
        folders = cfg.get("folders") or default_folders()
        poll = max(1.0, float(cfg.get("poll_seconds") or POLL_SECONDS))
        only_when_animate = bool(cfg.get("only_when_animate_runs", True))
        guard = Guard()
        was_running = True  # açılışta bir kez tara
        while True:
            try:
                running = is_adobe_animate_running() if only_when_animate else True
                if running or was_running:
                    events = guard.scan(folders)
                    if events:
                        append_events(events)
                was_running = running
                time.sleep(poll if running else IDLE_POLL_SECONDS)
            except Exception:
                time.sleep(IDLE_POLL_SECONDS)
    finally:
        release_lock(lock)


def spawn_headless_guard() -> bool:
    """Arka planda bağımsız gözcü başlat (zaten çalışıyorsa tekrar başlatma)."""
    if guard_running():
        return True
    try:
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        else:
            kwargs["start_new_session"] = True
        subprocess.Popen(guard_command(), stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, **kwargs)
        return True
    except Exception:
        return False


def stop_guard() -> bool:
    """Çalışan arka plan gözcüsünü durdur."""
    import signal
    pid = guard_running()
    if not pid:
        return False
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=0x08000000, timeout=8)
        else:
            os.kill(pid, signal.SIGTERM)
        try:
            os.remove(LOCK_FILE)
        except OSError:
            pass
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------- otomatik başlatma
def _autostart_file() -> Optional[str]:
    if os.name == "nt":
        return None
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents",
                            "com.animfixer.guard.plist")
    cfg_home = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(cfg_home, "autostart", "animfixer-guard.desktop")


def install_autostart() -> bool:
    """Oturum açılışında gözcüyü otomatik başlatmayı kur."""
    cmd = guard_command()
    try:
        if os.name == "nt":
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"Software\Microsoft\Windows\CurrentVersion\Run",
                                 0, winreg.KEY_SET_VALUE)
            winreg.SetValueEx(key, "AnimFixerGuard", 0, winreg.REG_SZ,
                              f'"{cmd[0]}" ' + " ".join(f'"{c}"' for c in cmd[1:]))
            winreg.CloseKey(key)
            return True
        if sys.platform == "darwin":
            import plistlib
            path = _autostart_file()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                plistlib.dump({"Label": "com.animfixer.guard",
                               "ProgramArguments": cmd,
                               "RunAtLoad": True}, fh)
            return True
        path = _autostart_file()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        quoted = " ".join(f'"{c}"' if " " in c else c for c in cmd)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("[Desktop Entry]\n"
                     "Type=Application\n"
                     "Name=AnimFixer Guard\n"
                     "Comment=AnimFixer proje koruma gozcusu\n"
                     f"Exec={quoted}\n"
                     "Terminal=false\n"
                     "X-GNOME-Autostart-enabled=true\n")
        return True
    except Exception:
        return False


def remove_autostart() -> bool:
    try:
        if os.name == "nt":
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"Software\Microsoft\Windows\CurrentVersion\Run",
                                 0, winreg.KEY_SET_VALUE)
            try:
                winreg.DeleteValue(key, "AnimFixerGuard")
            except FileNotFoundError:
                pass
            winreg.CloseKey(key)
            return True
        path = _autostart_file()
        if path and os.path.exists(path):
            os.remove(path)
        return True
    except Exception:
        return False


def is_autostart_installed() -> bool:
    try:
        if os.name == "nt":
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"Software\Microsoft\Windows\CurrentVersion\Run",
                                 0, winreg.KEY_READ)
            try:
                winreg.QueryValueEx(key, "AnimFixerGuard")
                return True
            except FileNotFoundError:
                return False
            finally:
                winreg.CloseKey(key)
        path = _autostart_file()
        return bool(path and os.path.exists(path))
    except Exception:
        return False


