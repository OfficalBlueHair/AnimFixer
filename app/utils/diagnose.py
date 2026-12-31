"""Dosya bozulma tanısı: neden bozuk, ne kadarı kurtarılabilir?

ZIP/FLA tabanlı dosyaları yerel başlık (PK\\x03\\x04) taramasıyla inceler,
sıfır-bayt oranını ölçer, üyeleri çıkarmayı dener ve insan diliyle
bir teşhis raporu üretir.
"""
from __future__ import annotations

import os
import struct
import zipfile
import zlib
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

LOCAL_SIG = b"PK\x03\x04"
CD_SIG = b"PK\x01\x02"
EOCD_SIG = b"PK\x05\x06"
DD_SIG = b"PK\x07\x08"
OLE_MAGIC = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"
XFL_STUB = b"PROXY-CS5"

# FLA/XFL paketinde bulunması zorunlu parçalar
FLA_REQUIRED = ("DOMDocument.xml",)

_STATE_LABEL = {"ok": "OK", "partial": "KISMI", "crc": "CRC?", "fail": "HATA"}


def human_size(n: int) -> str:
    """Bayt sayısını okunur biçime çevir."""
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(n)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.2f} {unit}"
        size /= 1024
    return f"{n} B"


@dataclass
class Member:
    """ZIP içindeki tek bir üye (dosya/klasör) ve çıkarılan içeriği."""
    name: str
    method: int = 0
    flags: int = 0
    crc: int = 0
    csize: int = 0
    usize: int = 0
    offset: int = 0
    data_start: int = 0
    data_end: int = 0
    content: Optional[bytes] = None
    state: str = "ok"  # ok | partial | crc | fail
    detail: str = ""

    @property
    def is_dir(self) -> bool:
        return self.name.endswith("/")


@dataclass
class Diagnosis:
    """Bir dosyanın bozulma teşhisi."""
    path: str
    size: int
    container: str
    is_fla: bool
    zero_bytes: int
    zero_ratio: float
    local_headers: int
    central_dirs: int
    has_eocd: bool
    zip_open_ok: bool
    members: List[Member] = field(default_factory=list)
    missing_required: List[str] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)
    actions: List[str] = field(default_factory=list)
    verdict: str = "kurtarilamaz"  # saglam | kismen | kurtarilamaz
    summary: str = ""
    error_count: int = 0

    @property
    def repairable(self) -> bool:
        return self.verdict in ("saglam", "kismen")

    @property
    def useful_members(self) -> List[Member]:
        return [m for m in self.members if _is_useful(m)]


def _is_useful(m: Member) -> bool:
    """İçinde gerçek veri olan üye mi? (boş klasör ve PROXY-CS5 işaretçisi sayılmaz)"""
    if m.is_dir or not m.content:
        return False
    if m.name.lower().endswith(".xfl") and m.content.strip() == XFL_STUB:
        return False
    return True


def _find_next_sig(data: bytes, pos: int) -> int:
    """pos'tan sonraki ilk ZIP imzasının konumu (yoksa dosya sonu)."""
    best = len(data)
    for sig in (LOCAL_SIG, CD_SIG, EOCD_SIG, DD_SIG):
        i = data.find(sig, pos)
        if i != -1 and i < best:
            best = i
    return best


def _inflate(raw: bytes) -> Tuple[bytes, int, bool]:
    """Deflate akışını aç. Döndür: (çıktı, tüketilen bayt, akış tamam mı)."""
    d = zlib.decompressobj(-15)
    out = bytearray()
    try:
        step = 1 << 20
        off = 0
        while off < len(raw):
            chunk = raw[off:off + step]
            out += d.decompress(chunk)
            off += len(chunk)
            if d.eof:
                return bytes(out), off - len(d.unused_data), True
        out += d.flush()
        return bytes(out), len(raw), False
    except zlib.error:
        return bytes(out), len(raw), False


def _extract_member(m: Member, data: bytes) -> None:
    """Yerel başlıktaki bilgiye göre üyenin içeriğini çıkar (kesikse kısmen)."""
    n = len(data)
    crc = m.crc & 0xFFFFFFFF

    if m.method == 0:  # stored
        if m.csize > 0:
            avail = max(0, min(m.csize, n - m.data_start))
            m.content = data[m.data_start:m.data_start + avail]
            m.data_end = m.data_start + avail
            if avail < m.csize:
                m.state = "partial"
                m.detail = f"kesik: {avail}/{m.csize} bayt"
            elif crc and (zlib.crc32(m.content) & 0xFFFFFFFF) != crc:
                m.state = "crc"
                m.detail = "CRC uyuşmuyor"
            else:
                m.state = "ok"
        elif m.flags & 0x08:  # data descriptor: boyut sonda
            end = _find_next_sig(data, m.data_start)
            m.content = data[m.data_start:end]
            m.data_end = end
            if crc and (zlib.crc32(m.content) & 0xFFFFFFFF) != crc:
                m.state = "crc"
                m.detail = "CRC uyuşmuyor"
            else:
                m.state = "ok"
        else:
            m.content = b""
            m.data_end = m.data_start
            m.state = "ok"
        return

    if m.method == 8:  # deflate
        declared_full = True
        if m.csize > 0 and m.data_start + m.csize <= n:
            raw = data[m.data_start:m.data_start + m.csize]
        elif m.csize > 0:
            raw = data[m.data_start:n]
            declared_full = False
        elif m.flags & 0x08:
            raw = data[m.data_start:n]
        else:
            raw = b""
            declared_full = False
        content, consumed, stream_ok = _inflate(raw)
        m.content = content
        m.data_end = m.data_start + consumed
        if not declared_full:
            m.state = "partial"
            m.detail = f"kesik: {len(raw)}/{m.csize} bayt"
        elif not stream_ok:
            m.state = "partial"
            m.detail = "deflate akışı yarım (dosya kesik veya bozuk)"
        elif crc and (zlib.crc32(content) & 0xFFFFFFFF) != crc:
            m.state = "crc"
            m.detail = "CRC uyuşmuyor"
        else:
            m.state = "ok"
        return

    m.state = "fail"
    m.detail = f"desteklenmeyen sıkıştırma yöntemi: {m.method}"


def scan_members(data: bytes) -> List[Member]:
    """Dosyadaki tüm yerel ZIP başlıklarını (PK\\x03\\x04) bul ve içeriklerini çıkar."""
    members: List[Member] = []
    n = len(data)
    pos = 0
    while True:
        idx = data.find(LOCAL_SIG, pos)
        if idx == -1 or idx + 30 > n:
            break
        (_ver, flags, method, _mtime, _mdate, crc, csize, usize, name_len, extra_len) = \
            struct.unpack_from("<HHHHHIIIHH", data, idx + 4)
        name_start = idx + 30
        name_end = name_start + name_len
        data_start = name_end + extra_len
        if name_end > n or data_start > n:
            break
        name = data[name_start:name_end].decode("utf-8", errors="replace")
        m = Member(name=name, method=method, flags=flags, crc=crc, csize=csize,
                   usize=usize, offset=idx, data_start=data_start, data_end=data_start)
        _extract_member(m, data)
        members.append(m)
        pos = idx + 4
    return members


def diagnose_file(path: str) -> Diagnosis:
    """Dosyayı derinlemesine incele ve teşhis döndür."""
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        data = fh.read()
    ext = os.path.splitext(path)[1].lower()
    zero_bytes = data.count(0) if data else 0
    zero_ratio = (zero_bytes / size) if size else 0.0
    is_ole = data.startswith(OLE_MAGIC)
    looks_zip = data[:4] in (LOCAL_SIG, CD_SIG, EOCD_SIG)

    # 1) Normal ZIP olarak açılmayı dene
    zip_open_ok = False
    zip_bad = ""
    members: List[Member] = []
    try:
        with zipfile.ZipFile(path, "r") as zf:
            zip_open_ok = True
            for info in zf.infolist():
                m = Member(name=info.filename, method=info.compress_type,
                           flags=info.flag_bits, crc=info.CRC,
                           csize=info.compress_size, usize=info.file_size)
                if info.is_dir():
                    m.content = b""
                else:
                    try:
                        m.content = zf.read(info.filename)
                    except Exception as exc:
                        m.state = "fail"
                        m.detail = f"okunamadı: {exc}"
                members.append(m)
    except Exception as exc:
        zip_bad = str(exc)

    # 2) Açılamıyorsa imza taramasına düş
    if not zip_open_ok:
        members = scan_members(data)

    names = [m.name for m in members]
    local_headers = data.count(LOCAL_SIG)
    central_dirs = data.count(CD_SIG)
    has_eocd = EOCD_SIG in data
    is_fla = ext in (".fla", ".xfl") or any(n.lower().endswith(".xfl") for n in names)

    if size == 0:
        container = "Boş dosya (0 bayt)"
    elif is_ole:
        container = "FLA CS4 veya öncesi (OLE ikili biçim)"
    elif looks_zip or zip_open_ok:
        container = ("FLA / XFL (ZIP konteyneri, Flash CS5+ / Animate)"
                     if is_fla else "ZIP arşivi")
    else:
        container = "ZIP değil (tanınmayan başlık: " + data[:8].hex(" ").upper() + ")"

    missing_required: List[str] = []
    if is_fla and not is_ole and (zip_open_ok or members):
        for req in FLA_REQUIRED:
            if req not in names:
                missing_required.append(req)

    useful = [m for m in members if _is_useful(m) and m.state in ("ok", "crc", "partial")]
    partials = [m for m in members if m.state == "partial"]
    crcs = [m for m in members if m.state == "crc"]
    failed = [m for m in members if m.state == "fail" and not m.is_dir]
    file_members = [m for m in members if not m.is_dir]

    reasons: List[str] = []
    actions: List[str] = []

    if size == 0:
        verdict = "kurtarilamaz"
        reasons.append("Dosya 0 bayt (hiç içerik yok).")
    elif is_ole:
        verdict = "kismen"
        reasons.append("Eski ikili FLA (CS4 veya öncesi, OLE). Bu araç yalnızca ZIP tabanlı FLA/XFL onarır.")
        actions.append("Dosyayı Adobe Animate/Flash'ta açıp yeni FLA olarak kaydetmeyi deneyin.")
    else:
        if not zip_open_ok:
            if zero_ratio >= 0.98:
                reasons.append(
                    f"Dosyanın %{zero_ratio * 100:.2f}'i 0x00 (sıfır) bayt — içerik hiç yazılmamış. "
                    "İndirme/kopyalama yarıda kalmış veya disk/cloud senkronizasyonu bozulmuş."
                )
            reasons.append(f"ZIP merkez dizini okunamıyor ({zip_bad}).")
            if central_dirs == 0:
                reasons.append("Merkez dizini kaydı (PK\\x01\\x02) hiç yok.")
            if not has_eocd:
                reasons.append("ZIP bitiş kaydı (PK\\x05\\x06) yok — dosya kesilmiş (truncated).")
        if partials:
            reasons.append(f"{len(partials)} üye kesik/yarım (dosya ortada bitmiş veya bozuk).")
        if crcs:
            reasons.append(f"{len(crcs)} üyenin CRC'si uyuşmuyor (veri bozuk).")
        if failed:
            reasons.append(f"{len(failed)} üye hiç okunamadı.")
        if missing_required:
            reasons.append("Zorunlu parça eksik: " + ", ".join(missing_required) +
                           " — Animate projeyi açamaz.")

        if zip_open_ok and not (failed or crcs or partials or missing_required):
            verdict = "saglam"
        elif useful:
            verdict = "kismen"
        else:
            verdict = "kurtarilamaz"
        if verdict == "kismen" and missing_required and useful:
            reasons.append("Kütüphane parçaları kurtarılabilir ama ana belge (DOMDocument.xml) "
                           "olmadan Animate dosyayı açamaz.")

    if verdict == "kurtarilamaz":
        actions.append("Dosyayı gönderen kişiden yeniden isteyin; mümkünse ZIP'leyip farklı bir "
                       "kanaldan (Drive/Telegram dosya vb.) göndersin.")
        actions.append("İndirdikten sonra dosya boyutunu ve SHA-256'sını gönderenle karşılaştırın.")
        actions.append("Aynı diskte başka dosyalar da bozulduysa disk sağlığını (SMART) kontrol edin.")
    elif verdict == "kismen":
        actions.append("'Onarla / Kurtar' ile kurtarılabilen parçaları yeni bir dosyaya çıkarın.")
        actions.append("Eksik kalan parçalar için dosyayı yeniden indirmeyi deneyin "
                       "(kesik dosyaların başındaki kısım genellikle kurtarılır).")

    if verdict == "saglam":
        summary = f"Dosya sağlam: 0 hata ({len(file_members)} dosya üyesi)."
    elif verdict == "kismen":
        summary = (f"Kısmen kurtarılabilir: {len(useful)}/{len(file_members)} dosya içeriği okunabilir"
                   + (f", {len(missing_required)} zorunlu parça eksik." if missing_required else "."))
    elif zero_ratio >= 0.98 and not zip_open_ok and size > 0:
        summary = (f"KURTARILAMAZ — dosyada içerik yok: {human_size(size)}'ın "
                   f"%{zero_ratio * 100:.2f}'i sıfır bayt. Yalnızca boş bir ZIP başlığı kalmış.")
    else:
        summary = "KURTARILAMAZ — dosyada kurtarılacak içerik yok."

    error_count = ((0 if (zip_open_ok or is_ole) else 1) + len(missing_required)
                   + len(partials) + len(crcs) + len(failed))
    if verdict == "kurtarilamaz" and error_count == 0:
        error_count = 1

    return Diagnosis(
        path=path, size=size, container=container, is_fla=is_fla,
        zero_bytes=zero_bytes, zero_ratio=zero_ratio,
        local_headers=local_headers, central_dirs=central_dirs, has_eocd=has_eocd,
        zip_open_ok=zip_open_ok, members=members, missing_required=missing_required,
        reasons=reasons, actions=actions, verdict=verdict, summary=summary,
        error_count=error_count,
    )


def format_diagnosis(d: Diagnosis) -> List[str]:
    """Teşhisi panelde gösterilecek satırlara çevir."""
    lines: List[str] = []
    lines.append(f"TANI — {os.path.basename(d.path)} ({human_size(d.size)})")
    lines.append(f"Tür: {d.container}")
    lines.append(
        f"ZIP: yerel başlık={d.local_headers}, merkez dizini={d.central_dirs}, "
        f"bitiş kaydı={'var' if d.has_eocd else 'yok'}, "
        f"ZipFile={'açıldı' if d.zip_open_ok else 'AÇILAMADI'}"
    )
    lines.append(f"Sıfır bayt: %{d.zero_ratio * 100:.2f} "
                 f"({human_size(d.zero_bytes)} / {human_size(d.size)})")
    if d.members:
        lines.append(f"Üyeler ({len(d.members)}):")
        for m in d.members[:40]:
            state = _STATE_LABEL.get(m.state, m.state)
            size_txt = human_size(len(m.content)) if m.content is not None else "?"
            detail = f" · {m.detail}" if m.detail else ""
            lines.append(f"  [{state}] {m.name} — {size_txt}{detail}")
        if len(d.members) > 40:
            lines.append(f"  ... +{len(d.members) - 40} üye daha")
    if d.missing_required:
        lines.append("Eksik zorunlu parçalar: " + ", ".join(d.missing_required))
    if d.reasons:
        lines.append("NEDEN BOZUK:")
        for r in d.reasons:
            lines.append(f"  • {r}")
    lines.append("SONUÇ: " + d.summary)
    if d.actions:
        lines.append("NE YAPMALI:")
        for a in d.actions:
            lines.append(f"  • {a}")
    return lines


