"""AnimFixer grafik arayüzü (tkinter).

Sekmeler: Tanıla, FLA/XFL, AEP, Arşiv, Başlık, Metin, Yedek Bul, Otomasyon.
Otomasyon sekmesi: izin isteyerek arka plan gözcüsünü (düşük RAM'li, yalnızca
Adobe Animate açıkken tarayan) kurar; kurtarmalar açılışta "Projeniz
kurtarıldı!" diye bildirilir.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

from app import __version__
from app import automation as auto
from app.config import BACKUP_DIR, DEFAULT_LANG, LOG_FILE, RECENT_FILE
from app.i18n import t
from app.modules import (
    AepModule,
    ArchiveModule,
    BackupFinderModule,
    CleanTextModule,
    DiagnoseModule,
    FlaModule,
    HeaderModule,
)

MAX_RECENT = 8

_HINTS = {
    "fla": {
        "tr": "Bozuk .fla dosyasını seçin (veya XFL klasörünü). Önce tanılanır, "
              "sonra kurtarılabilen parçalar yeni dosyaya yazılır ve 0 hata doğrulanır.",
        "en": "Pick a broken .fla file (or XFL folder). It is diagnosed first, then "
              "recoverable parts are written to a new file and verified for 0 errors.",
    },
    "diagnose": {
        "tr": "Herhangi bir dosyayı seçin: neden bozuk olduğu ve ne kadarının "
              "kurtarılabileceği ayrıntılı raporlanır.",
        "en": "Pick any file: why it is broken and how much can be recovered.",
    },
    "aep": {
        "tr": "Bozuk .aep / .aepx dosyasını seçin.",
        "en": "Pick a broken .aep / .aepx file.",
    },
    "archive": {
        "tr": "Bozuk .zip veya .rar arşivini seçin; imza taramasıyla içerik kurtarılır.",
        "en": "Pick a broken .zip or .rar archive; contents are recovered by signature scan.",
    },
    "header": {
        "tr": "Uzantısı yanlış olan dosyayı seçin (.dat → .png gibi).",
        "en": "Pick a file with a wrong extension (.dat → .png etc.).",
    },
    "clean": {
        "tr": "Null bayt / bozuk encoding içeren metin tabanlı dosyayı seçin.",
        "en": "Pick a text-based file containing null bytes / bad encoding.",
    },
    "backup": {
        "tr": "Yedek (.bak, .auto, .tmp) dosyalarının aranacağı klasörü seçin.",
        "en": "Pick the folder to search for backup (.bak, .auto, .tmp) files.",
    },
}


def open_path(path: str) -> None:
    """Dosya veya klasörü sistem dosya yöneticisinde aç."""
    try:
        target = path if os.path.isdir(path) else os.path.dirname(path)
        if os.name == "nt":
            os.startfile(target)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", target])
        else:
            subprocess.Popen(["xdg-open", target])
    except Exception:
        pass


def load_recent() -> list:
    try:
        with open(RECENT_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return [p for p in data if isinstance(p, str) and os.path.exists(p)][:MAX_RECENT]
    except Exception:
        return []


def add_recent(path: str) -> list:
    path = os.path.abspath(path)
    items = [p for p in load_recent() if p != path]
    items.insert(0, path)
    items = items[:MAX_RECENT]
    try:
        os.makedirs(os.path.dirname(RECENT_FILE), exist_ok=True)
        with open(RECENT_FILE, "w", encoding="utf-8") as fh:
            json.dump(items, fh, ensure_ascii=False)
    except Exception:
        pass
    return items


class AutomationTab(ttk.Frame):
    """Otomasyon / Proje Koruma sekmesi."""

    def __init__(self, parent, app: "AnimFixerApp") -> None:
        super().__init__(parent, padding=15)
        self.app = app
        self.lang = app.lang
        self._build()
        self.refresh()

    def _build(self) -> None:
        ttk.Label(self, text="Proje Koruma (Otomasyon)", style="Title.TLabel").pack(anchor="w")
        desc = ttk.Label(
            self, style="Sub.TLabel", wraplength=820, justify="left",
            text=("Adobe Animate çalışırken izlenen klasörlerdeki .fla/.xfl dosyalarının her "
                  "kaydında sağlam bir kopyası alınır; bir önceki kopya silinir (yalnızca son "
                  "sağlam hâl tutulur). Dosya bir gün 0x00/bozuk hâle gelirse son sağlam "
                  "kopyadan '<ad>_KurtarıldıAnimFix.fla' oluşturulur ve uygulama açılışta "
                  "\"Projeniz kurtarıldı!\" diye bildirir.\n"
                  "Adobe Animate'in kendisine müdahale edilmez; izin verdiğinizde gözcü her "
                  "PC açılışında otomatik başlar. Animate kapalıyken 5 saniyede bir yalnızca "
                  "süreç kontrolü yapar (minimum RAM/CPU)."))
        desc.pack(anchor="w", pady=(4, 12))

        # Durum
        st = ttk.LabelFrame(self, text="Durum", padding=10)
        st.pack(fill=tk.X, pady=(0, 10))
        self.lbl_guard = ttk.Label(st, text="Durum: Kapalı", style="Off.TLabel")
        self.lbl_guard.pack(anchor="w")
        self.lbl_animate = ttk.Label(st, text="Adobe Animate: kontrol ediliyor…")
        self.lbl_animate.pack(anchor="w", pady=(2, 8))
        btns = ttk.Frame(st)
        btns.pack(fill=tk.X)
        self.btn_start = ttk.Button(
            btns, text="İzin Ver ve Başlat", style="Primary.TButton",
            command=self._start)
        self.btn_start.pack(side=tk.LEFT, padx=(0, 8))
        self.btn_stop = ttk.Button(btns, text="Durdur", command=self._stop)
        self.btn_stop.pack(side=tk.LEFT)
        self.btn_events = ttk.Button(
            btns, text="Bekleyen Kurtarmaları Göster", command=self.app._check_events)
        self.btn_events.pack(side=tk.LEFT, padx=(8, 0))

        # Klasörler
        fr = ttk.LabelFrame(self, text="İzlenen Klasörler", padding=10)
        fr.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        row = ttk.Frame(fr)
        row.pack(fill=tk.BOTH, expand=True)
        self.lst = tk.Listbox(row, height=4, selectmode=tk.EXTENDED)
        self.lst.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb = ttk.Scrollbar(row, orient="vertical", command=self.lst.yview)
        sb.pack(side=tk.LEFT, fill=tk.Y)
        self.lst.configure(yscrollcommand=sb.set)
        side = ttk.Frame(fr)
        side.pack(side=tk.RIGHT, padx=(8, 0), fill=tk.Y)
        ttk.Button(side, text="Klasör Ekle", command=self._add_folder).pack(fill=tk.X, pady=(0, 4))
        ttk.Button(side, text="Kaldır", command=self._remove_folder).pack(fill=tk.X)
        self._fill_folders()

        # Animate + yedek bilgisi
        info = ttk.Frame(self)
        info.pack(fill=tk.X)
        left = ttk.LabelFrame(info, text="Kurulu Adobe Animate", padding=10)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))
        self.lbl_anim_list = ttk.Label(left, text="Taranıyor…", justify="left", wraplength=420)
        self.lbl_anim_list.pack(anchor="w")
        ttk.Button(left, text="Yeniden Tara", command=self._scan_animate).pack(anchor="w", pady=(6, 0))
        right = ttk.LabelFrame(info, text="Yedekler", padding=10)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(6, 0))
        self.lbl_backups = ttk.Label(right, text="", justify="left", wraplength=420)
        self.lbl_backups.pack(anchor="w")
        rbtn = ttk.Frame(right)
        rbtn.pack(anchor="w", pady=(6, 0))
        ttk.Button(rbtn, text="Yedek Klasörünü Aç",
                   command=lambda: open_path(BACKUP_DIR)).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(rbtn, text="Klasörleri Sıfırla",
                   command=self._reset_folders).pack(side=tk.LEFT)

    # ------------------------------------------------------------------ veri
    def _fill_folders(self) -> None:
        self.lst.delete(0, tk.END)
        cfg = auto.load_config()
        folders = cfg.get("folders") or auto.default_folders()
        for f in folders:
            self.lst.insert(tk.END, f)

    def _folders(self) -> list:
        return [self.lst.get(i) for i in range(self.lst.size())]

    def _add_folder(self) -> None:
        folder = filedialog.askdirectory(title="İzlenecek klasör seçin")
        if folder and folder not in self._folders():
            self.lst.insert(tk.END, folder)

    def _remove_folder(self) -> None:
        for idx in reversed(self.lst.curselection()):
            self.lst.delete(idx)

    def _reset_folders(self) -> None:
        self.lst.delete(0, tk.END)
        for f in auto.default_folders():
            self.lst.insert(tk.END, f)

    def _scan_animate(self) -> None:
        found = auto.detect_adobe_animate()
        if found:
            lines = [f"{x['version']} — {x['path']}" for x in found]
            self.lbl_anim_list.configure(text="\n".join(lines))
        else:
            self.lbl_anim_list.configure(
                text=("Kurulu Adobe Animate bulunamadı (veya farklı bir konumda).\n"
                      "Sorun değil: gözcü yine çalışır, sadece Animate'i çalışan "
                      "süreçlerden tespit eder."))

    # ------------------------------------------------------------------ eylem
    def _start(self) -> None:
        folders = self._folders() or auto.default_folders()
        msg = (
            "AnimFixer'ın arka planda projelerinizi korumasına izin veriyor musunuz?\n\n"
            "• İzlenecek klasörler:\n  " + "\n  ".join(folders) + "\n"
            "• Her kayıtta sağlam .fla/.xfl yedeği alınır, önceki silinir.\n"
            "• Dosya bozulursa yanına '_KurtarıldıAnimFix.fla' kopyası çıkarılır.\n"
            "• Her PC açılışında otomatik başlaması için oturum açılış kaydı eklenir.\n"
            "• Adobe Animate'e müdahale edilmez; Animate kapalıyken neredeyse hiç kaynak kullanılmaz.\n\n"
            "Devam edilsin mi?"
        )
        if not messagebox.askyesno("İzin Gerekli", msg):
            return
        cfg = auto.load_config()
        cfg.update({"enabled": True, "folders": folders, "only_when_animate_runs": True})
        auto.save_config(cfg)
        ok_auto = auto.install_autostart()
        ok_spawn = auto.spawn_headless_guard()
        self._scan_animate()
        self.refresh()
        self.app.log("Otomasyon açıldı." + ("" if ok_auto else " (Otomatik başlatma kaydı eklenemedi!)"))
        if ok_spawn:
            messagebox.showinfo(
                "Otomasyon Aktif",
                "Proje koruma aktif.\n\nGözcü arka planda çalışıyor, Animate açıldığında "
                "otomatik taramaya başlayacak.\nOtomatik başlatma: "
                + ("kuruldu" if ok_auto else "kurulamadı"))
        else:
            messagebox.showwarning("Otomasyon", "Gözcü başlatılamadı. Günlüğe bakın.")

    def _stop(self) -> None:
        if not messagebox.askyesno(
                "Durdur", "Proje koruma durdurulsun ve otomatik başlatma kaldırılsın mı?"):
            return
        cfg = auto.load_config()
        cfg["enabled"] = False
        auto.save_config(cfg)
        auto.remove_autostart()
        auto.stop_guard()
        self.refresh()
        self.app.log("Otomasyon durduruldu.")

    # ------------------------------------------------------------------ yenile
    def refresh(self) -> None:
        cfg = auto.load_config()
        running_pid = auto.guard_running()
        enabled = bool(cfg.get("enabled"))
        if running_pid:
            self.lbl_guard.configure(
                text=f"Durum: Aktif — gözcü çalışıyor (PID {running_pid})", style="Ok.TLabel")
        elif enabled:
            self.lbl_guard.configure(
                text="Durum: Açık ama gözcü çalışmıyor (başlatılıyor…)", style="Off.TLabel")
        else:
            self.lbl_guard.configure(text="Durum: Kapalı", style="Off.TLabel")
        self.btn_start.configure(state="disabled" if running_pid else "normal")
        self.btn_stop.configure(state="normal" if (running_pid or enabled) else "disabled")

        try:
            anim_running = auto.is_adobe_animate_running()
        except Exception:
            anim_running = False
        self.lbl_animate.configure(
            text="Adobe Animate: ÇALIŞIYOR — izleme etkin" if anim_running
            else "Adobe Animate: kapalı — yalnızca 5 sn'de bir süreç kontrolü")
        if not hasattr(self, "_anim_scanned"):
            self._anim_scanned = True
            self._scan_animate()

        # Yedek istatistiği
        try:
            files = [f for _r, _d, fs in os.walk(BACKUP_DIR) for f in fs
                     if not f.endswith(".json")]
            total = sum(os.path.getsize(os.path.join(r, f))
                        for r, _d, fs in os.walk(BACKUP_DIR) for f in fs)
            self.lbl_backups.configure(
                text=f"Son sağlam kopya sayısı: {len(files)}\n"
                     f"Toplam boyut: {total / (1024 * 1024):.2f} MB\n"
                     f"Konum: {BACKUP_DIR}")
        except Exception:
            self.lbl_backups.configure(text=f"Konum: {BACKUP_DIR}")


class AnimFixerApp:
    def __init__(self, root: tk.Tk, initial_path: str | None = None) -> None:
        self.root = root
        self.lang = DEFAULT_LANG
        self.root.title(t("app_title", self.lang))
        self.root.geometry("980x740")
        self.root.minsize(820, 620)

        self.current_module = None
        self.current_path = tk.StringVar(value="")
        self.last_result = None
        self.recent_items = load_recent()
        self.automation_tab = None

        self._setup_style()
        self._build_ui()
        self._bind_shortcuts()
        self.log("Hazır.", clear=True)

        self._ensure_guard_on_startup()
        if initial_path:
            self._on_path_selected(initial_path)
        self.root.after(300, self._poll_events)
        self.root.after(1500, self._tick_automation)

    # ------------------------------------------------------------------ stil
    def _setup_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Title.TLabel", font=("TkDefaultFont", 16, "bold"))
        style.configure("Sub.TLabel", foreground="#555555")
        style.configure("Primary.TButton", font=("TkDefaultFont", 10, "bold"))
        style.configure("Ok.TLabel", foreground="#1b7f3b", font=("TkDefaultFont", 10, "bold"))
        style.configure("Off.TLabel", foreground="#a33a3a", font=("TkDefaultFont", 10, "bold"))
        style.configure("Hint.TLabel", foreground="#4a5568")

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        # Menü çubuğu
        menubar = tk.Menu(self.root)
        self.file_menu = tk.Menu(menubar, tearoff=0)
        self.file_menu.add_command(label="Dosya Seç…", accelerator="Ctrl+O",
                                   command=self._select)
        self.recent_menu = tk.Menu(self.file_menu, tearoff=0)
        self.file_menu.add_cascade(label="Son Dosyalar", menu=self.recent_menu)
        self.file_menu.add_separator()
        self.file_menu.add_command(label=t("menu_exit", self.lang), command=self.root.quit)
        menubar.add_cascade(label=t("menu_file", self.lang), menu=self.file_menu)
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label=t("menu_about", self.lang), command=self._show_about)
        menubar.add_cascade(label=t("menu_help", self.lang), menu=help_menu)
        self.root.config(menu=menubar)
        self._refresh_recent_menu()

        # Üst başlık
        top = ttk.Frame(self.root, padding=(12, 10, 12, 4))
        top.pack(fill=tk.X)
        title_box = ttk.Frame(top)
        title_box.pack(side=tk.LEFT)
        self.lbl_title = ttk.Label(title_box, text="AnimFixer", style="Title.TLabel")
        self.lbl_title.pack(anchor="w")
        ttk.Label(title_box, text=f"Animasyon dosyası tanı, onarım ve koruma  ·  v{__version__}",
                  style="Sub.TLabel").pack(anchor="w")

        self.btn_lang = ttk.Button(top, text="EN / TR", command=self._toggle_lang, width=8)
        self.btn_lang.pack(side=tk.RIGHT)
        self.mb_recent = ttk.Menubutton(top, text="Son Dosyalar ▾")
        self.mb_recent["menu"] = self.recent_menu
        self.mb_recent.pack(side=tk.RIGHT, padx=(0, 8))

        # Sekmeler
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=12, pady=(4, 6))

        self.modules = [
            DiagnoseModule(),
            FlaModule(),
            AepModule(),
            ArchiveModule(),
            HeaderModule(),
            CleanTextModule(),
            BackupFinderModule(),
        ]
        self.tab_frames = {}
        for mod in self.modules:
            frame = self._make_tab(mod)
            self.notebook.add(frame, text=mod.label)
            self.tab_frames[mod.name] = frame

        self.automation_tab = AutomationTab(self.notebook, self)
        self.notebook.add(self.automation_tab, text="Otomasyon")

        # Durum çubuğu
        status = ttk.Frame(self.root, padding=(12, 0, 12, 6))
        status.pack(fill=tk.X)
        self.lbl_status = ttk.Label(status, text=t("lbl_status", self.lang))
        self.lbl_status.pack(side=tk.LEFT)

        # Günlük
        log_frame = ttk.LabelFrame(self.root, text="İşlem Günlüğü", padding=8)
        log_frame.pack(fill=tk.BOTH, expand=False, padx=12, pady=(0, 10))
        self.log_text = scrolledtext.ScrolledText(
            log_frame, height=6, wrap=tk.WORD, font=("Monospace", 9))
        self.log_text.pack(fill=tk.BOTH, expand=True)

    def _make_tab(self, mod) -> ttk.Frame:
        frame = ttk.Frame(self.notebook, padding=14)
        frame.mod = mod

        # İpucu
        hint = _HINTS.get(mod.name, {}).get(self.lang, "")
        hint_lbl = ttk.Label(frame, text=hint, style="Hint.TLabel",
                             wraplength=860, justify="left")
        hint_lbl.pack(anchor="w", pady=(0, 8))

        # Dosya seçimi satırı
        sel = ttk.Frame(frame)
        sel.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(sel, text="Dosya / Klasör:").pack(side=tk.LEFT)
        ent = ttk.Entry(sel, textvariable=self.current_path, width=58)
        ent.pack(side=tk.LEFT, padx=(8, 8), fill=tk.X, expand=True)
        btn_select = ttk.Button(sel, text=t(
            "btn_select_folder" if isinstance(mod, BackupFinderModule) else "btn_select",
            self.lang), command=self._select)
        btn_select.pack(side=tk.LEFT)
        if isinstance(mod, FlaModule):
            btn_xfl = ttk.Button(sel, text="XFL Klasörü", command=self._select_xfl_folder)
            btn_xfl.pack(side=tk.LEFT, padx=(6, 0))
            frame.btn_xfl = btn_xfl

        # İşlem düğmeleri
        act = ttk.Frame(frame)
        act.pack(fill=tk.X, pady=(0, 10))
        btn_repair = ttk.Button(
            act, text=t("btn_repair", self.lang), style="Primary.TButton",
            command=self._run_repair)
        btn_repair.pack(side=tk.LEFT, padx=(0, 8))
        btn_save = ttk.Button(
            act, text=t("btn_save", self.lang), command=self._save_result, state="disabled")
        btn_save.pack(side=tk.LEFT, padx=(0, 8))
        btn_open = ttk.Button(
            act, text="Çıktı Klasörünü Aç", command=self._open_output, state="disabled")
        btn_open.pack(side=tk.LEFT, padx=(0, 8))
        btn_copy = ttk.Button(
            act, text=t("btn_copy", self.lang), command=self._copy_report, state="disabled")
        btn_copy.pack(side=tk.LEFT, padx=(0, 8))
        btn_clear = ttk.Button(
            act, text=t("btn_clear", self.lang), command=self._clear_tab)
        btn_clear.pack(side=tk.LEFT)

        # Sonuç alanı
        res_frame = ttk.LabelFrame(frame, text="Sonuç", padding=8)
        res_frame.pack(fill=tk.BOTH, expand=True)
        txt = scrolledtext.ScrolledText(
            res_frame, height=16, wrap=tk.WORD, font=("Monospace", 10))
        txt.pack(fill=tk.BOTH, expand=True)

        frame.entry = ent
        frame.hint_lbl = hint_lbl
        frame.btn_select = btn_select
        frame.btn_repair = btn_repair
        frame.btn_save = btn_save
        frame.btn_open = btn_open
        frame.btn_copy = btn_copy
        frame.btn_clear = btn_clear
        frame.result_text = txt
        return frame

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-o>", lambda e: self._select())
        self.root.bind("<Control-r>", lambda e: self._run_repair())
        self.root.bind("<Control-s>", lambda e: self._save_result())
        self.root.bind("<Control-l>", lambda e: self._clear_log())

    def _refresh_recent_menu(self) -> None:
        self.recent_menu.delete(0, tk.END)
        self.recent_items = load_recent()
        if not self.recent_items:
            self.recent_menu.add_command(label="(boş)", state="disabled")
            return
        for p in self.recent_items:
            label = os.path.basename(p) + "  —  " + os.path.dirname(p)
            self.recent_menu.add_command(label=label[:90],
                                         command=lambda path=p: self._on_path_selected(path))
        self.recent_menu.add_separator()
        self.recent_menu.add_command(label="Listeyi Temizle", command=self._clear_recent)

    def _clear_recent(self) -> None:
        try:
            os.remove(RECENT_FILE)
        except OSError:
            pass
        self._refresh_recent_menu()

    def _filetypes_for(self, mod) -> list:
        if isinstance(mod, FlaModule):
            return [("Adobe Animate (*.fla, *.xfl)", "*.fla *.xfl"),
                    ("FLA", "*.fla"), ("XFL", "*.xfl"), ("Tüm dosyalar", "*.*")]
        if isinstance(mod, AepModule):
            return [("After Effects (*.aep, *.aepx)", "*.aep *.aepx"), ("Tüm dosyalar", "*.*")]
        if isinstance(mod, ArchiveModule):
            return [("Arşiv (*.zip, *.rar)", "*.zip *.rar"), ("Tüm dosyalar", "*.*")]
        if isinstance(mod, CleanTextModule):
            return [("Metin/XML (*.xml, *.json, *.txt, *.as, *.js)", "*.xml *.json *.txt *.as *.js"),
                    ("Tüm dosyalar", "*.*")]
        return [("Tüm dosyalar", "*.*")]

    # ------------------------------------------------------------------ Eylemler
    def _current_frame(self):
        sel = self.notebook.select()
        if not sel:
            return None
        return self.root.nametowidget(sel)

    def _select(self) -> None:
        frame = self._current_frame()
        if frame is None or not hasattr(frame, "mod"):
            return
        mod = frame.mod
        if isinstance(mod, BackupFinderModule):
            path = filedialog.askdirectory(title="Klasör seçin")
        else:
            path = filedialog.askopenfilename(
                title="Dosya seçin", filetypes=self._filetypes_for(mod))
        if path:
            self._on_path_selected(path, keep_tab=True)

    def _select_xfl_folder(self) -> None:
        folder = filedialog.askdirectory(title="XFL klasörünü seçin")
        if folder:
            self._on_path_selected(folder, keep_tab=True)

    def _on_path_selected(self, path: str, keep_tab: bool = False) -> None:
        self.current_path.set(path)
        add_recent(path)
        self._refresh_recent_menu()
        self.log(f"Seçildi: {path}")
        self.lbl_status.configure(text=f"Seçili: {path}")

        # Uygun sekmeye otomatik geç
        if not keep_tab:
            frame = self._current_frame()
            cur_mod = getattr(frame, "mod", None)
            if cur_mod is None or (not isinstance(cur_mod, DiagnoseModule)
                                   and not cur_mod.supports(path)):
                target = None
                if os.path.isdir(path):
                    is_xfl = (path.lower().endswith(".xfl")
                              or os.path.isfile(os.path.join(path, "DOMDocument.xml")))
                    target = "fla" if is_xfl else "backup"
                else:
                    for mod in self.modules:
                        if not isinstance(mod, DiagnoseModule) and mod.supports(path):
                            target = mod.name
                            break
                if target:
                    for i, mod in enumerate(self.modules):
                        if mod.name == target:
                            self.notebook.select(i)
                            break

    def _run_repair(self) -> None:
        frame = self._current_frame()
        if frame is None or not hasattr(frame, "mod"):
            return
        path = self.current_path.get().strip().strip('"')
        if not path:
            messagebox.showwarning(t("warning_title", self.lang),
                                   t("msg_select_first", self.lang))
            return
        if not os.path.exists(path):
            messagebox.showwarning(t("warning_title", self.lang),
                                   t("msg_no_file", self.lang, path=path))
            return

        mod = frame.mod
        self.log(f">>> {mod.label} başlatılıyor: {path}")
        self.lbl_status.configure(text="Çalışıyor…")
        self.root.update_idletasks()
        try:
            result = mod.repair(path)
        except Exception as exc:  # pragma: no cover - kullanıcıya göster
            self.log(t("msg_error", self.lang, error=exc))
            messagebox.showerror(t("warning_title", self.lang),
                                 t("msg_error", self.lang, error=exc))
            return

        self.last_result = result
        frame.result_text.delete("1.0", tk.END)
        frame.result_text.insert(tk.END, result.message + "\n")
        frame.result_text.insert(tk.END, "─" * 60 + "\n")
        for op in result.operations:
            frame.result_text.insert(tk.END, f"{op}\n")
        self.log(result.message)
        self.lbl_status.configure(text=result.message)

        frame.btn_copy.configure(state="normal")
        has_out = bool(result.output_path and os.path.exists(result.output_path))
        state_out = "normal" if has_out else "disabled"
        frame.btn_save.configure(state=state_out)
        frame.btn_open.configure(state=state_out)
        title = t("result_title", self.lang)
        if result.success:
            messagebox.showinfo(title, result.message or t("msg_done", self.lang))
        else:
            messagebox.showwarning(title, result.message or t("msg_done", self.lang))

    def _save_result(self) -> None:
        if not self.last_result or not self.last_result.output_path:
            return
        src = self.last_result.output_path
        if not os.path.exists(src):
            return
        dst = filedialog.asksaveasfilename(
            title="Sonucu kaydet",
            defaultextension=os.path.splitext(src)[1],
            initialfile=os.path.basename(src),
        )
        if not dst:
            return
        try:
            if os.path.isdir(src):
                if os.path.exists(dst):
                    shutil.rmtree(dst, ignore_errors=True)
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
            self.log(f"Kaydedildi: {dst}")
            messagebox.showinfo(t("warning_title", self.lang),
                                t("msg_repaired", self.lang, path=dst))
        except Exception as exc:
            self.log(t("msg_error", self.lang, error=exc))
            messagebox.showerror(t("warning_title", self.lang),
                                 t("msg_error", self.lang, error=exc))

    def _open_output(self) -> None:
        if self.last_result and self.last_result.output_path:
            open_path(self.last_result.output_path)

    def _copy_report(self) -> None:
        if not self.last_result:
            return
        report = self.last_result.message + "\n" + "\n".join(self.last_result.operations)
        self.root.clipboard_clear()
        self.root.clipboard_append(report)
        self.log("Rapor panoya kopyalandı.")

    def _clear_tab(self) -> None:
        frame = self._current_frame()
        if frame is None or not hasattr(frame, "mod"):
            return
        frame.result_text.delete("1.0", tk.END)
        frame.btn_save.configure(state="disabled")
        frame.btn_open.configure(state="disabled")
        frame.btn_copy.configure(state="disabled")
        self.last_result = None
        self.current_path.set("")
        self.log("Sekme temizlendi.")

    def _clear_log(self) -> None:
        self.log_text.delete("1.0", tk.END)

    def log(self, message: str, clear: bool = False) -> None:
        if clear:
            self.log_text.delete("1.0", tk.END)
        self.log_text.insert(tk.END, f"{message}\n")
        self.log_text.see(tk.END)
        try:
            os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
            with open(LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(f"{message}\n")
        except Exception:
            pass

    # ------------------------------------------------------------------ Otomasyon / olaylar
    def _ensure_guard_on_startup(self) -> None:
        cfg = auto.load_config()
        if cfg.get("enabled"):
            if not auto.guard_running():
                auto.spawn_headless_guard()
                self.log("Otomasyon açık: arka plan gözcüsü başlatıldı.")
            else:
                self.log("Otomasyon açık: gözcü zaten çalışıyor.")

    def _tick_automation(self) -> None:
        if self.automation_tab is not None:
            self.automation_tab.refresh()
        self.root.after(3000, self._tick_automation)

    def _poll_events(self) -> None:
        self._drain_events(quiet=True)
        self.root.after(2000, self._poll_events)

    def _check_events(self) -> None:
        if self._drain_events(quiet=False) == 0:
            messagebox.showinfo("Kurtarma", "Bekleyen kurtarma yok.")

    def _drain_events(self, quiet: bool = True) -> int:
        try:
            events = auto.pop_events()
        except Exception:
            events = []
        for ev in events:
            self.log(f"KURTARILDI: {ev.get('restored')} (orijinal: {ev.get('path')})")
            self._show_recovered(ev)
        return len(events)

    def _show_recovered(self, ev: dict) -> None:
        restored = ev.get("restored") or ev.get("path") or ""
        original = ev.get("path") or ""
        summary = ev.get("summary") or ""
        msg = (
            "Projeniz kurtarıldı!\n\n"
            f"Konum: {restored}\n"
            f"Orijinal bozuk dosya: {original}\n"
            f"Sebep: {summary}\n\n"
            "Klasörü açmak ister misiniz?"
        )
        if messagebox.askyesno("Projeniz kurtarıldı!", msg):
            open_path(restored)
        self.lbl_status.configure(text=f"Kurtarıldı: {restored}")

    # ------------------------------------------------------------------ Dil / Hakkında
    def _toggle_lang(self) -> None:
        self.lang = "en" if self.lang == "tr" else "tr"
        self.btn_lang.configure(text="TR / EN" if self.lang == "tr" else "EN / TR")
        self.root.title(t("app_title", self.lang))
        for i, mod in enumerate(self.modules):
            self.notebook.tab(i, text=mod.label)
            frame = self.tab_frames.get(mod.name)
            if frame is None:
                continue
            hint = _HINTS.get(mod.name, {}).get(self.lang, "")
            if hint:
                frame.hint_lbl.configure(text=hint)
            frame.btn_select.configure(text=t(
                "btn_select_folder" if isinstance(mod, BackupFinderModule) else "btn_select",
                self.lang))
            frame.btn_repair.configure(text=t("btn_repair", self.lang))
            frame.btn_save.configure(text=t("btn_save", self.lang))
            frame.btn_copy.configure(text=t("btn_copy", self.lang))
            frame.btn_clear.configure(text=t("btn_clear", self.lang))
        self.lbl_status.configure(text=t("lbl_status", self.lang))
        self.log(f"Dil değişti: {self.lang}")

    def _show_about(self) -> None:
        messagebox.showinfo(
            t("menu_about", self.lang),
            t("about", self.lang, version=__version__),
        )


def run_gui(initial_path: str | None = None) -> None:
    root = tk.Tk()
    try:
        root.call("tk", "scaling", 1.2)
    except Exception:
        pass
    AnimFixerApp(root, initial_path=initial_path)
    root.mainloop()

