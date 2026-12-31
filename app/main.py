"""AnimFixer giriş noktası.

Kullanım:
  AnimFixer [dosya]        — arayüzü aç (isteğe bağlı dosya seçili gelsin)
  AnimFixer --guard        — arayüzsüz arka plan gözcüsü (otomatik başlatma)
"""
from __future__ import annotations

import os
import sys

# Doğrudan betik olarak çalıştırılırsa (otomatik başlatma vb.) proje kökünü ekle.
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main(argv: list | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--guard" in args:
        # tkinter'ı hiç yüklemeden düşük RAM ile arka planda çalış.
        from app.automation import run_headless
        run_headless()
        return
    initial = next((a for a in args if not a.startswith("-")), None)
    from app.gui import run_gui
    run_gui(initial_path=initial)


if __name__ == "__main__":
    main()
