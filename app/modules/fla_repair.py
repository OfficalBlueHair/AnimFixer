"""Adobe Animate FLA / XFL dosya onarımı.

FLA (CS5+) bir ZIP arşividir: DOMDocument.xml, LIBRARY/, META-INF/,
PublishSettings.xml ve adı ne olursa olsun "PROXY-CS5" içeren bir .xfl
işaretçisi barındırır. XFL ise aynı yapının klasör halidir.

Akış: Tanıla -> kurtar -> XML temizle -> yeni ZIP yaz -> doğrula (0 hata).
"""
from __future__ import annotations

import os
import shutil
import xml.etree.ElementTree as ET
import zipfile
from typing import List, Optional

from app.modules.base import BaseModule, RepairResult
from app.utils.diagnose import diagnose_file, format_diagnosis
from app.utils.fileio import backup, read_bytes, write_bytes
from app.utils.verify import verify_fla_file


class FlaModule(BaseModule):
    name = "fla"
    label = "FLA / XFL Onar"
    extensions = (".fla", ".xfl")

    def repair(self, path: str, out_path: Optional[str] = None) -> RepairResult:
        result = RepairResult()
        if not os.path.exists(path):
            result.message = f"Dosya bulunamadı: {path}"
            return result
        if os.path.isdir(path):
            return self._repair_xfl_folder(path, out_path, result)

        # 1) TANI: neden bozuk, ne kadarı kurtarılabilir?
        diag = diagnose_file(path)
        result.diagnosis = diag
        for line in format_diagnosis(diag):
            result.add(line)

        if "OLE" in diag.container:
            result.success = False
            result.message = ("Eski ikili FLA (CS4 veya öncesi) — bu araç ZIP tabanlı FLA/XFL "
                              "onarır. Dosyayı Animate'te açıp yeni FLA olarak kaydetmeyi deneyin.")
            return result

        if diag.verdict == "kurtarilamaz":
            result.success = False
            result.message = diag.summary
            return result

        if out_path is None:
            out_path = self._default_output(path, "_fixed")

        try:
            backup(path)
            result.add("Yedek oluşturuldu.")
        except Exception as exc:
            result.add(f"Yedek oluşturulamadı: {exc}")

        # 2) Kurtarma + XML temizliği: kurtarılabilen tüm üyeleri yeni FLA'ya yaz.
        written = 0
        cleaned_count = 0
        try:
            with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zout:
                seen = set()
                for m in diag.members:
                    if m.content is None or m.state == "fail" or m.name in seen:
                        continue
                    seen.add(m.name)
                    content = m.content
                    if m.name.lower().endswith(".xml") and content:
                        cleaned = self._clean_text_bytes(content)
                        if cleaned != content:
                            cleaned_count += 1
                        content = cleaned
                    zout.writestr(m.name, content)
                    written += 1
            extra = f", {cleaned_count} XML temizlendi" if cleaned_count else ""
            result.add(f"{written} üye yeni FLA'ya yazıldı{extra}.")
        except Exception as exc:
            result.success = False
            result.message = f"Çıktı yazılamadı: {exc}"
            return result

        # 3) DOĞRULAMA: 0 hata değilse "onarıldı" denmez.
        ok, errors = verify_fla_file(out_path)
        result.verified = ok
        result.verify_errors = errors
        if ok:
            result.add("Doğrulama: 0 hata — ZIP geçerli, tüm üyeler okunabilir, "
                       "tüm XML'ler geçerli, DOMDocument.xml yerinde.")
        else:
            result.add(f"Doğrulama: {len(errors)} hata kaldı:")
            for err in errors[:20]:
                result.add(f"  - {err}")

        result.output_path = out_path
        result.success = ok
        if ok and diag.verdict == "saglam":
            result.message = (f"Dosya zaten sağlamdı; XML temizliği sonrası doğrulandı: "
                              f"0 hata. Çıktı: {out_path}")
        elif ok:
            result.message = f"Onarıldı ve doğrulandı: 0 hata. Çıktı: {out_path}"
        else:
            result.message = (f"Kısmen kurtarıldı ama {len(errors)} hata kaldı "
                              f"(Animate'te açılmayabilir). Çıktı: {out_path}")
        return result

    def _repair_xfl_folder(self, path: str, out_path: Optional[str],
                           result: RepairResult) -> RepairResult:
        """XFL klasörü: kopyala, XML'leri temizle, doğrula."""
        if out_path is None:
            out_path = self._default_output(path, "_fixed")

        if os.path.exists(out_path):
            shutil.rmtree(out_path, ignore_errors=True)
        try:
            shutil.copytree(path, out_path)
        except Exception as exc:
            result.message = f"Klasör kopyalanamadı: {exc}"
            return result

        cleaned = 0
        for root, _dirs, files in os.walk(out_path):
            for fname in files:
                if fname.lower().endswith(".xml"):
                    fpath = os.path.join(root, fname)
                    raw = read_bytes(fpath)
                    new = self._clean_text_bytes(raw)
                    if new != raw:
                        write_bytes(fpath, new)
                        cleaned += 1

        errors: List[str] = []
        for root, _dirs, files in os.walk(out_path):
            for fname in files:
                if fname.lower().endswith(".xml"):
                    fpath = os.path.join(root, fname)
                    try:
                        ET.fromstring(read_bytes(fpath))
                    except Exception as exc:
                        errors.append(f"XML geçersiz: {fname} ({exc})")
        if not os.path.isfile(os.path.join(out_path, "DOMDocument.xml")):
            errors.append("Zorunlu DOMDocument.xml eksik (Animate projeyi açamaz).")

        result.add("XFL klasörü kopyalandı" + (f", {cleaned} XML temizlendi." if cleaned else "."))
        result.verified = not errors
        result.verify_errors = errors
        result.output_path = out_path
        result.success = not errors
        if errors:
            result.add(f"Doğrulama: {len(errors)} hata kaldı:")
            for err in errors[:20]:
                result.add(f"  - {err}")
            result.message = f"Kısmen onarıldı: {len(errors)} hata kaldı. Çıktı: {out_path}"
        else:
            result.add("Doğrulama: 0 hata.")
            result.message = f"Onarıldı ve doğrulandı: 0 hata. Çıktı: {out_path}"
        return result

    @staticmethod
    def _clean_text_bytes(data: bytes) -> bytes:
        """Null baytları kaldır ve satır sonlarını düzenle."""
        data = data.replace(b"\x00", b"")
        data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        return data
