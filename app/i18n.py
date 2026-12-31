"""Çoklu dil metinleri (Türkçe varsayılan)."""
from __future__ import annotations

_STRINGS = {
    "tr": {
        "app_title": "AnimFixer - Animasyon Dosyası Onarıcı",
        "tab_fla": "FLA / XFL Onar",
        "tab_aep": "AEP / AEPX Onar",
        "tab_archive": "Arşiv Kurtar (ZIP/RAR)",
        "tab_header": "Başlık / Uzantı Düzelt",
        "tab_clean": "Metin Dosyası Temizle",
        "tab_backup": "Yedek Bul",
        "btn_select": "Dosya Seç",
        "btn_select_folder": "Klasör Seç",
        "btn_repair": "Onarla / Kurtar",
        "btn_save": "Sonucu Kaydet",
        "btn_copy": "Raporu Kopyala",
        "btn_clear": "Temizle",
        "lbl_status": "Hazır",
        "msg_select_first": "Önce bir dosya seçin.",
        "msg_done": "İşlem tamamlandı.",
        "msg_error": "Hata: {error}",
        "msg_no_file": "Dosya bulunamadı: {path}",
        "msg_repaired": "Dosya onarıldı: {path}",
        "msg_recovered": "Kurtarılan dosya sayısı: {count}",
        "msg_no_recoverable": "Kurtarılabilir dosya bulunamadı.",
        "log_repair_start": "{dosya} onarılmaya başlandı.",
        "log_repair_done": "{dosya} onarıldı. ({adet} işlem)",
        "log_backup_created": "Yedek oluşturuldu: {yedek}",
        "log_skip": "Atlandı: {dosya} ({sebep})",
        "menu_file": "Dosya",
        "menu_exit": "Çıkış",
        "menu_help": "Yardım",
        "menu_about": "Hakkında",
        "about": "AnimFixer v{version}\nAçık kaynak animasyon dosyası onarıcı.\nLinux / macOS / Windows",
        "warning_title": "Uyarı",
        "result_title": "Sonuç",
        "warning_overwrite": "Bu dosyanın üzerine yazmak ister misiniz? Önce bir yedek oluşturulacaktır.",
    },
    "en": {
        "app_title": "AnimFixer - Animation File Fixer",
        "tab_fla": "FLA / XFL Repair",
        "tab_aep": "AEP / AEPX Repair",
        "tab_archive": "Archive Recovery (ZIP/RAR)",
        "tab_header": "Header / Extension Fix",
        "tab_clean": "Clean Text File",
        "tab_backup": "Find Backups",
        "btn_select": "Select File",
        "btn_select_folder": "Select Folder",
        "btn_repair": "Repair / Recover",
        "btn_save": "Save Result",
        "btn_copy": "Copy Report",
        "btn_clear": "Clear",
        "lbl_status": "Ready",
        "msg_select_first": "Please select a file first.",
        "msg_done": "Operation completed.",
        "msg_error": "Error: {error}",
        "msg_no_file": "File not found: {path}",
        "msg_repaired": "File repaired: {path}",
        "msg_recovered": "Recovered file count: {count}",
        "msg_no_recoverable": "No recoverable files found.",
        "log_repair_start": "Repair started: {dosya}.",
        "log_repair_done": "{dosya} repaired. ({adet} operations)",
        "log_backup_created": "Backup created: {yedek}",
        "log_skip": "Skipped: {dosya} ({sebep})",
        "menu_file": "File",
        "menu_exit": "Exit",
        "menu_help": "Help",
        "menu_about": "About",
        "about": "AnimFixer v{version}\nOpen source animation file fixer.\nLinux / macOS / Windows",
        "warning_title": "Warning",
        "result_title": "Result",
        "warning_overwrite": "Overwrite this file? A backup will be created first.",
    },
}

DEFAULT_LANG = "tr"


def t(key: str, lang: str = DEFAULT_LANG, **kwargs) -> str:
    """Anahtara göre çevrilmiş metni döndür."""
    strings = _STRINGS.get(lang, _STRINGS[DEFAULT_LANG])
    text = strings.get(key, key)
    if kwargs:
        try:
            text = text.format(**kwargs)
        except (KeyError, IndexError):
            pass
    return text