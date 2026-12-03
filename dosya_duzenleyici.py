"""Dosya düzenleyici: bir klasördeki dosyaları türlerine göre alt klasörlere taşır.

Varsayılan olarak sadece ne yapılacağını gösterir (deneme modu).
Gerçekten taşımak için --uygula bayrağını kullan.

Örnek:
    python dosya_duzenleyici.py "C:/Users/Ben/Downloads"
    python dosya_duzenleyici.py "C:/Users/Ben/Downloads" --uygula
"""

from __future__ import annotations

import argparse
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

# Kategori adı -> o kategoriye giren uzantılar (küçük harf, noktasız)
CATEGORIES: dict[str, set[str]] = {
    "Resimler": {"jpg", "jpeg", "png", "gif", "bmp", "webp", "svg", "heic", "ico", "tiff"},
    "Videolar": {"mp4", "mkv", "avi", "mov", "wmv", "webm", "flv"},
    "Muzik": {"mp3", "wav", "flac", "aac", "ogg", "m4a", "wma"},
    "Belgeler": {"pdf", "doc", "docx", "odt", "rtf", "txt", "md", "epub"},
    "Tablolar": {"xls", "xlsx", "ods", "csv"},
    "Sunumlar": {"ppt", "pptx", "odp"},
    "Arsivler": {"zip", "rar", "7z", "tar", "gz", "bz2", "xz"},
    "Programlar": {"exe", "msi", "bat", "cmd", "ps1", "apk"},
    "Kod": {"py", "js", "ts", "html", "css", "json", "xml", "yaml", "yml", "java", "c", "cpp", "cs"},
}
OTHER_CATEGORY = "Diger"

# Uzantı -> kategori hızlı arama tablosu
_EXTENSION_MAP: dict[str, str] = {
    ext: category for category, exts in CATEGORIES.items() for ext in exts
}


@dataclass
class Move:
    source: Path
    target: Path


def category_for(path: Path) -> str:
    """Dosyanın uzantısına göre kategori adını döndürür."""
    ext = path.suffix.lower().lstrip(".")
    return _EXTENSION_MAP.get(ext, OTHER_CATEGORY)


def unique_target(target: Path, taken: set[Path]) -> Path:
    """Hedefte aynı adlı dosya varsa 'ad (1).uzanti' gibi boş bir ad bulur."""
    candidate = target
    counter = 1
    while candidate.exists() or candidate in taken:
        candidate = target.with_name(f"{target.stem} ({counter}){target.suffix}")
        counter += 1
    return candidate


def plan_moves(folder: Path) -> list[Move]:
    """Klasördeki dosyalar için taşıma planı çıkarır; hiçbir şeyi taşımaz.

    Sadece klasörün en üst seviyesindeki dosyalara bakar; alt klasörlere,
    gizli dosyalara (nokta ile başlayan) ve bu scriptin kendisine dokunmaz.
    """
    this_script = Path(__file__).resolve()
    taken: set[Path] = set()
    moves: list[Move] = []

    for item in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if not item.is_file() or item.name.startswith("."):
            continue
        if item.resolve() == this_script:
            continue
        target = unique_target(folder / category_for(item) / item.name, taken)
        taken.add(target)
        moves.append(Move(item, target))

    return moves


def apply_moves(moves: list[Move]) -> int:
    """Planı uygular; başarıyla taşınan dosya sayısını döndürür."""
    done = 0
    for move in moves:
        try:
            move.target.parent.mkdir(exist_ok=True)
            shutil.move(str(move.source), str(move.target))
            done += 1
        except OSError as error:
            print(f"  HATA: {move.source.name} taşınamadı: {error}", file=sys.stderr)
    return done


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bir klasördeki dosyaları türlerine göre alt klasörlere ayırır."
    )
    parser.add_argument("klasor", type=Path, help="Düzenlenecek klasörün yolu")
    parser.add_argument(
        "--uygula",
        action="store_true",
        help="Dosyaları gerçekten taşı (verilmezse sadece plan gösterilir)",
    )
    args = parser.parse_args(argv)

    folder: Path = args.klasor.expanduser()
    if not folder.is_dir():
        print(f"Klasör bulunamadı: {folder}", file=sys.stderr)
        return 1

    moves = plan_moves(folder)
    if not moves:
        print("Düzenlenecek dosya yok.")
        return 0

    for move in moves:
        print(f"  {move.source.name}  ->  {move.target.parent.name}/{move.target.name}")

    if not args.uygula:
        print(f"\nDENEME MODU: {len(moves)} dosya taşınacaktı. Uygulamak için --uygula ekle.")
        return 0

    done = apply_moves(moves)
    print(f"\n{done}/{len(moves)} dosya taşındı.")
    return 0 if done == len(moves) else 2


if __name__ == "__main__":
    sys.exit(main())
