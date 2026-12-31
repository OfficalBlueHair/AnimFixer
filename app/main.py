"""AnimFixer ana GUI uygulaması (tkinter)."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

from app import __version__
from app.config import APP_NAME, DEFAULT_LANG, LOG_FILE
from app.i18n import t
from app.modules import (
    BackupFinderModule,
    CleanTextModule,
    DiagnoseModule,
    FlaModule,
    AepModule,
    ArchiveModule,
    HeaderModule,
)


class AnimFixerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.lang = DEFAULT_LANG
        self.root.title(t("app_title", self.lang))
        self.root.geometry("900x650")
        self.root.minsize(700, 500)

        self.current_module = None
        self.current_path = tk.StringVar(value="")
        self.last_result = None

        self._build_menu()
        self._build_ui()
        self._bind_shortcuts()

        self.log("Hazır.", clear=True)

    # ------------------------------------------------------------------ UI
    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label=t("menu_exit", self.lang), command=self.root.quit)
        menubar.add_cascade(label=t("menu_file", self.lang), menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(
            label=t("menu_about", self.lang), command=self._show_about
        )
        menubar.add_cascade(label=t("menu_help", self.lang), menu=help_menu)

        self.root.config(menu=menubar)

    def _build_ui(self) -> None:
        # Üst bilgi çubuğu
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill=tk.X)

        self.lbl_title = ttk.Label(
            top, text=t("app_title", self.lang), font=("Segoe UI", 13, "bold")
        )
        self.lbl_title.pack(side=tk.LEFT)

        self.btn_lang = ttk.Button(
            top, text="EN / TR", command=self._toggle_lang, width=8
        )
        self.btn_lang.pack(side=tk.RIGHT)

        # Sekmeler
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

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

        # Durum çubuğu
        status = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        status.pack(fill=tk.X)
        self.lbl_status = ttk.Label(status, text=t("lbl_status", self.lang))
        self.lbl_status.pack(side=tk.LEFT)

        # Günlük alanı (altta)
        log_frame = ttk.LabelFrame(self.root, text="İşlem Günlüğü", padding=10)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))
        self.log_text = scrolledtext.ScrolledText(
            log_frame, height=10, wrap=tk.WORD, font=("Consolas", 10)
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

    def _make_tab(self, mod) -> ttk.Frame:
        frame = ttk.Frame(self.notebook, padding=15)

        # Dosya seçimi satırı
        sel = ttk.Frame(frame)
        sel.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(sel, text="Dosya / Klasör:").pack(side=tk.LEFT)
        ent = ttk.Entry(sel, textvariable=self.current_path, width=60)
        ent.pack(side=tk.LEFT, padx=(8, 8), fill=tk.X, expand=True)

        btn_sel = ttk.Button(sel, text=t("btn_select", self.lang), command=self._select)
        btn_sel.pack(side=tk.LEFT)

        # İşlem satırı
        act = ttk.Frame(frame)
        act.pack(fill=tk.X, pady=(0, 10))

        btn_repair = ttk.Button(
            act, text=t("btn_repair", self.lang), command=self._run_repair
        )
        btn_repair.pack(side=tk.LEFT, padx=(0, 8))

        btn_save = ttk.Button(
            act, text=t("btn_save", self.lang), command=self._save_result, state="disabled"
        )
        btn_save.pack(side=tk.LEFT, padx=(0, 8))

        btn_copy = ttk.Button(
            act, text=t("btn_copy", self.lang), command=self._copy_report, state="disabled"
        )
        btn_copy.pack(side=tk.LEFT, padx=(0, 8))

        btn_clear = ttk.Button(
            act, text=t("btn_clear", self.lang), command=self._clear_tab
        )
        btn_clear.pack(side=tk.LEFT)

        # Sonuç alanı
        res_frame = ttk.LabelFrame(frame, text="Sonuç", padding=10)
        res_frame.pack(fill=tk.BOTH, expand=True)
        txt = scrolledtext.ScrolledText(res_frame, height=14, wrap=tk.WORD, font=("Consolas", 10))
        txt.pack(fill=tk.BOTH, expand=True)

        # Referansları sakla
        frame.mod = mod
        frame.entry = ent
        frame.btn_save = btn_save
        frame.btn_copy = btn_copy
        frame.result_text = txt
        self.tab_frames[mod.name] = frame

        # Modül klasör tabanlıysa klasör seçici göster
        if isinstance(mod, BackupFinderModule):
            btn_sel.configure(text=t("btn_select_folder", self.lang))

        return frame

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-o>", lambda e: self._select())
        self.root.bind("<Control-r>", lambda e: self._run_repair())
        self.root.bind("<Control-s>", lambda e: self._save_result())
        self.root.bind("<Control-l>", lambda e: self._clear_log())

    # ------------------------------------------------------------------ Eylemler
    def _select(self) -> None:
        frame = self.notebook.select()
        if not frame:
            return
        mod_frame = self.root.nametowidget(frame)
        mod = mod_frame.mod

        if isinstance(mod, BackupFinderModule):
            path = filedialog.askdirectory(title="Klasör seçin")
        else:
            path = filedialog.askopenfilename(title="Dosya seçin")

        if path:
            self.current_path.set(path)
            mod_frame.entry.delete(0, tk.END)
            mod_frame.entry.insert(0, path)
            self.log(f"Seçildi: {path}")
            self.lbl_status.configure(text=f"Seçili: {path}")

    def _run_repair(self) -> None:
        path = self.current_path.get().strip()
        if not path:
            messagebox.showwarning(t("warning_title", self.lang), t("msg_select_first", self.lang))
            return

        frame = self.root.nametowidget(self.notebook.select())
        mod = frame.mod

        self.log(f">>> {mod.label} başlatılıyor: {path}")
        try:
            result = mod.repair(path)
        except Exception as exc:  # pragma: no cover - kullanıcıya göster
            self.log(t("msg_error", self.lang, error=exc))
            messagebox.showerror(t("warning_title", self.lang), t("msg_error", self.lang, error=exc))
            return

        self.last_result = result
        frame.result_text.delete("1.0", tk.END)
        for op in result.operations:
            frame.result_text.insert(tk.END, f"- {op}\n")
        self.log(result.message)
        self.lbl_status.configure(text=result.message)

        frame.btn_copy.configure(state="normal")
        if result.success and result.output_path:
            frame.btn_save.configure(state="normal")
        else:
            frame.btn_save.configure(state="disabled")
        title = t("result_title", self.lang)
        if result.success:
            messagebox.showinfo(title, result.message or t("msg_done", self.lang))
        else:
            messagebox.showwarning(title, result.message or t("msg_done", self.lang))

    def _save_result(self) -> None:
        if not self.last_result or not self.last_result.output_path:
            return
        src = self.last_result.output_path
        dst = filedialog.asksaveasfilename(
            title="Sonucu kaydet",
            defaultextension="",
            initialfile=os.path.basename(src),
        )
        if not dst:
            return
        try:
            import shutil
            if os.path.isdir(src):
                if os.path.exists(dst):
                    shutil.rmtree(dst, ignore_errors=True)
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
            self.log(f"Kaydedildi: {dst}")
            messagebox.showinfo(t("warning_title", self.lang), t("msg_repaired", self.lang, path=dst))
        except Exception as exc:
            self.log(t("msg_error", self.lang, error=exc))
            messagebox.showerror(t("warning_title", self.lang), t("msg_error", self.lang, error=exc))

    def _copy_report(self) -> None:
        if not self.last_result:
            return
        report = "\n".join(self.last_result.operations)
        self.root.clipboard_clear()
        self.root.clipboard_append(report)
        self.log("Rapor panoya kopyalandı.")

    def _clear_tab(self) -> None:
        frame = self.root.nametowidget(self.notebook.select())
        frame.result_text.delete("1.0", tk.END)
        frame.btn_save.configure(state="disabled")
        frame.btn_copy.configure(state="disabled")
        self.last_result = None
        self.current_path.set("")
        frame.entry.delete(0, tk.END)
        self.log("Sekme temizlendi.")

    def _clear_log(self) -> None:
        self.log_text.delete("1.0", tk.END)

    def log(self, message: str, clear: bool = False) -> None:
        if clear:
            self.log_text.delete("1.0", tk.END)
        self.log_text.insert(tk.END, f"{message}\n")
        self.log_text.see(tk.END)
        # Aynıraya dosyaya da yaz.
        try:
            import os
            os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
            with open(LOG_FILE, "a", encoding="utf-8") as fh:
                fh.write(f"{message}\n")
        except Exception:
            pass

    # ------------------------------------------------------------------ Dil / Hakkında
    def _toggle_lang(self) -> None:
        self.lang = "en" if self.lang == "tr" else "tr"
        self.lbl_title.configure(text=t("app_title", self.lang))
        self.btn_lang.configure(text="TR / EN" if self.lang == "tr" else "EN / TR")
        for i, mod in enumerate(self.modules):
            self.notebook.tab(i, text=mod.label)
        # Buton metinlerini yenile
        for frame in self.tab_frames.values():
            # sekme içindeki butonları güncellemek için kısıtlı yenileme
            pass
        self.log(f"Dil değişti: {self.lang}")

    def _show_about(self) -> None:
        messagebox.showinfo(
            t("menu_about", self.lang),
            t("about", self.lang, version=__version__),
        )


def main() -> None:
    root = tk.Tk()
    try:
        root.call("tk", "scaling", 1.2)
    except Exception:
        pass
    app = AnimFixerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()