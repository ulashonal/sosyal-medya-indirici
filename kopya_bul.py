"""Kopya bulucu: klasörlerdeki içeriği birebir aynı dosyaları bulur.

Varsayılan olarak sadece ne bulduğunu gösterir (deneme modu), hiçbir şeyi
değiştirmez. --uygula verilirse her gruptaki en eski dosya saklanır, diğer
kopyalar Windows Geri Dönüşüm Kutusu'na taşınır (kalıcı silme yapılmaz).

Tespit sırası: boyut -> ilk 64 KB'ın SHA-256'sı -> tüm dosyanın SHA-256'sı.
Gizli girdiler (adı nokta ile başlayan dosya/klasörler), sembolik bağlantılar
ve boş dosyalar atlanır.

Örnek:
    python kopya_bul.py "C:/Users/Ben/Pictures"
    python kopya_bul.py "C:/Users/Ben/Pictures" "D:/Yedek" --min-boyut 1024
    python kopya_bul.py "C:/Users/Ben/Pictures" --uygula
"""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

PARTIAL_HASH_SIZE = 64 * 1024  # Ön eleme için okunan baş kısım (bayt)
CHUNK_SIZE = 1024 * 1024  # Tam hash için okuma parçası (bayt)


@dataclass
class DuplicateGroup:
    """İçeriği birebir aynı dosyalar: biri saklanır, diğerleri kopyadır."""

    size: int
    keep: Path
    copies: list[Path] = field(default_factory=list)


class _UsageError(Exception):
    """Komut satırı kullanım hatası (çıkış kodu 1)."""


class _Parser(argparse.ArgumentParser):
    """Hatada sys.exit(2) yerine _UsageError fırlatan argparse ayrıştırıcısı.

    Çıkış kodu 2 'bazı kopyalar taşınamadı' anlamına geldiği için kullanım
    hataları 1 ile bitmeli.
    """

    def error(self, message: str):  # type: ignore[override]
        raise _UsageError(message)


# --- Tarama ---


def _is_hidden(name: str) -> bool:
    return name.startswith(".")


def _is_link_or_junction(entry: os.DirEntry) -> bool:
    """Sembolik bağlantı veya (Windows'ta) junction gibi bir yeniden ayrıştırma noktası mı?"""
    if entry.is_symlink():
        return True
    try:
        attrs = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    except OSError:
        return True
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def find_files(folders: list[Path], min_size: int = 1) -> list[Path]:
    """Klasörleri özyinelemeli tarar; incelenecek dosyaların listesini döndürür.

    Gizli girdiler, sembolik bağlantılar/junction'lar ve min_size'tan küçük
    dosyalar atlanır. Aynı dosya birden çok klasör argümanından gelse bile
    (tekrar eden ya da iç içe klasörler) tek kez listelenir. Yollar mutlak ve
    çözümlenmiş (resolve) hâldedir, sıralı döner.
    """
    min_size = max(min_size, 1)  # Boş dosyalar hiçbir zaman kopya sayılmaz
    seen: set[Path] = set()
    stack: list[Path] = [Path(f).expanduser().resolve() for f in folders]

    while stack:
        current = stack.pop()
        try:
            entries = list(os.scandir(current))
        except OSError as error:
            print(f"UYARI: {current} okunamadı: {error}", file=sys.stderr)
            continue
        for entry in entries:
            if _is_hidden(entry.name) or _is_link_or_junction(entry):
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    stack.append(Path(entry.path))
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
                size = entry.stat(follow_symlinks=False).st_size
            except OSError as error:
                print(f"UYARI: {entry.path} okunamadı: {error}", file=sys.stderr)
                continue
            if size < min_size:
                continue
            seen.add(Path(entry.path).resolve())

    return sorted(seen, key=str)


# --- Hash ---


def partial_hash(path: Path) -> str:
    """Dosyanın ilk 64 KB'ının SHA-256 özeti."""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read(PARTIAL_HASH_SIZE)).hexdigest()


def full_hash(path: Path) -> str:
    """Dosyanın tamamının SHA-256 özeti (parça parça okunur)."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _group_by(paths: list[Path], key_func) -> list[list[Path]]:
    """Yolları key_func sonucuna göre gruplar; 2'den az elemanlı grupları atar.

    Okunamayan dosyalar uyarı verilerek dışarıda bırakılır.
    """
    buckets: dict[object, list[Path]] = defaultdict(list)
    for path in paths:
        try:
            buckets[key_func(path)].append(path)
        except OSError as error:
            print(f"UYARI: {path} okunamadı: {error}", file=sys.stderr)
    return [group for group in buckets.values() if len(group) >= 2]


# --- Gruplama ---


def keep_sort_key(path: Path) -> tuple[float, int, str]:
    """Saklanacak dosya önceliği: en eski değişiklik zamanı, sonra en kısa yol, sonra alfabetik."""
    return (path.stat().st_mtime, len(str(path)), str(path))


def find_duplicates(files: list[Path]) -> list[DuplicateGroup]:
    """Dosyalar arasındaki kopya gruplarını bulur; hiçbir şeyi değiştirmez."""
    groups: list[DuplicateGroup] = []
    for same_size in _group_by(files, lambda p: p.stat().st_size):
        size = same_size[0].stat().st_size
        for same_start in _group_by(same_size, partial_hash):
            if size <= PARTIAL_HASH_SIZE:
                same_content_groups = [same_start]  # Baş kısım zaten dosyanın tamamı
            else:
                same_content_groups = _group_by(same_start, full_hash)
            for members in same_content_groups:
                try:
                    ordered = sorted(members, key=keep_sort_key)
                except OSError as error:
                    print(f"UYARI: grup atlandı, dosya okunamadı: {error}", file=sys.stderr)
                    continue
                groups.append(DuplicateGroup(size=size, keep=ordered[0], copies=ordered[1:]))

    groups.sort(key=lambda g: str(g.keep))
    return groups


# --- Geri Dönüşüm Kutusu ---


def _is_windows() -> bool:
    return sys.platform == "win32"


def send_to_recycle_bin(path: Path) -> None:
    """Dosyayı Windows Geri Dönüşüm Kutusu'na taşır (kalıcı silmez).

    SHFileOperationW + FO_DELETE + FOF_ALLOWUNDO kullanır. Başarısız olursa
    OSError fırlatır.
    """
    if not _is_windows():
        raise OSError("Geri Dönüşüm Kutusu sadece Windows'ta destekleniyor")

    import ctypes
    from ctypes import wintypes

    FO_DELETE = 0x0003
    FOF_SILENT = 0x0004
    FOF_NOCONFIRMATION = 0x0010
    FOF_ALLOWUNDO = 0x0040
    FOF_NOERRORUI = 0x0400

    class SHFILEOPSTRUCTW(ctypes.Structure):
        if ctypes.sizeof(ctypes.c_void_p) == 4:
            _pack_ = 1  # shellapi.h 32 bit'te bu yapıyı 1 bayt hizalar
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", ctypes.c_ushort),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    # FOF_ALLOWUNDO sadece tam (mutlak) yolda çalışır; göreli yol kalıcı silmeye yol açabilir.
    absolute = os.path.abspath(str(path))
    # create_unicode_buffer kendi sonlandırıcı NUL'unu ekler -> çift NUL ile biten liste
    buffer = ctypes.create_unicode_buffer(absolute + "\0")

    operation = SHFILEOPSTRUCTW()
    operation.hwnd = None
    operation.wFunc = FO_DELETE
    operation.pFrom = ctypes.cast(buffer, wintypes.LPCWSTR)
    operation.pTo = None
    operation.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI

    shell32 = ctypes.windll.shell32
    shell32.SHFileOperationW.argtypes = [ctypes.POINTER(SHFILEOPSTRUCTW)]
    shell32.SHFileOperationW.restype = ctypes.c_int
    result = shell32.SHFileOperationW(ctypes.byref(operation))

    if result != 0:
        raise OSError(f"SHFileOperationW hata kodu {result:#x}")
    if operation.fAnyOperationsAborted:
        raise OSError("İşlem iptal edildi")
    if os.path.lexists(absolute):
        raise OSError("Dosya hâlâ yerinde duruyor")


def verify_still_duplicate(keep: Path, copy: Path) -> str | None:
    """Taşımadan hemen önce kontrol: iki dosya hâlâ birebir aynı mı?

    Sorun yoksa None, varsa sorunun açıklamasını döndürür.
    """
    try:
        for path in (keep, copy):
            if not path.is_file() or path.is_symlink():
                return f"{path} artık yok"
        if keep.stat().st_size != copy.stat().st_size:
            return "boyutlar artık farklı"
        if full_hash(keep) != full_hash(copy):
            return "içerik artık farklı"
    except OSError as error:
        return f"kontrol edilemedi: {error}"
    return None


def recycle_copies(groups: list[DuplicateGroup]) -> tuple[int, list[tuple[Path, str]]]:
    """Kopyaları Geri Dönüşüm Kutusu'na taşır.

    (taşınan sayısı, [(taşınamayan dosya, sebep), ...]) döndürür. Bir dosyadaki
    hata diğerlerini durdurmaz.
    """
    done = 0
    problems: list[tuple[Path, str]] = []
    for group in groups:
        for copy in group.copies:
            reason = verify_still_duplicate(group.keep, copy)
            if reason is not None:
                print(f"  ATLANDI: {copy} ({reason})")
                problems.append((copy, f"atlandı: {reason}"))
                continue
            try:
                send_to_recycle_bin(copy)
            except OSError as error:
                print(f"  HATA: {copy} taşınamadı: {error}", file=sys.stderr)
                problems.append((copy, f"taşınamadı: {error}"))
                continue
            print(f"  Geri Dönüşüm Kutusu'na taşındı: {copy}")
            done += 1
    return done, problems


# --- Çıktı ---


def format_size(size: int) -> str:
    """Bayt sayısını okunabilir biçime çevirir (ör. 1,5 MB)."""
    if size < 1024:
        return f"{size} bayt"
    value = float(size)
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024
        if value < 1024 or unit == "TB":
            break
    return f"{value:.1f} {unit}".replace(".", ",")


def print_groups(groups: list[DuplicateGroup]) -> None:
    for number, group in enumerate(groups, start=1):
        count = len(group.copies) + 1
        print(f"Grup {number} ({count} dosya, her biri {format_size(group.size)}):")
        print(f"  SAKLANACAK: {group.keep}")
        for copy in group.copies:
            print(f"  KOPYA:      {copy}")
        print()


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(
        description="Klasörlerdeki içeriği aynı dosyaları bulur; "
        "--uygula ile kopyaları Geri Dönüşüm Kutusu'na taşır."
    )
    parser.add_argument("klasor", type=Path, nargs="+", help="Taranacak klasör(ler)")
    parser.add_argument(
        "--uygula",
        action="store_true",
        help="Kopyaları gerçekten Geri Dönüşüm Kutusu'na taşı "
        "(verilmezse sadece liste gösterilir)",
    )
    parser.add_argument(
        "--min-boyut",
        type=int,
        default=1,
        metavar="BAYT",
        help="Bu boyuttan küçük dosyaları atla (varsayılan: 1, yani boş dosyalar atlanır)",
    )
    try:
        args = parser.parse_args(argv)
    except _UsageError as error:
        print(parser.format_usage().rstrip(), file=sys.stderr)
        print(f"HATA: {error}", file=sys.stderr)
        return 1

    if args.min_boyut < 1:
        print("HATA: --min-boyut en az 1 olmalı (boş dosyalar hiçbir zaman taranmaz).",
              file=sys.stderr)
        return 1

    folders: list[Path] = [f.expanduser() for f in args.klasor]
    for folder in folders:
        if not folder.is_dir():
            print(f"HATA: Klasör bulunamadı: {folder}", file=sys.stderr)
            return 1

    if args.uygula and not _is_windows():
        print("HATA: --uygula sadece Windows'ta çalışır (Geri Dönüşüm Kutusu gerekir); "
              "hiçbir dosya silinmedi.", file=sys.stderr)
        return 1

    files = find_files(folders, min_size=args.min_boyut)
    groups = find_duplicates(files)
    if not groups:
        print(f"Kopya dosya bulunamadı ({len(files)} dosya tarandı).")
        return 0

    print_groups(groups)
    copy_count = sum(len(g.copies) for g in groups)
    reclaimable = sum(g.size * len(g.copies) for g in groups)
    print(f"Özet: {len(files)} dosya tarandı, {len(groups)} kopya grubu, "
          f"{copy_count} kopya dosya, kazanılabilecek alan: {format_size(reclaimable)}")

    if not args.uygula:
        print("DENEME MODU: hiçbir şey değiştirilmedi. Kopyaları Geri Dönüşüm "
              "Kutusu'na taşımak için --uygula ekle.")
        return 0

    print("\nKopyalar Geri Dönüşüm Kutusu'na taşınıyor...")
    done, problems = recycle_copies(groups)
    print(f"\n{done}/{copy_count} kopya Geri Dönüşüm Kutusu'na taşındı.")
    if problems:
        print(f"\n{len(problems)} kopya taşınamadı:", file=sys.stderr)
        for path, reason in problems:
            print(f"  {path}: {reason}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
