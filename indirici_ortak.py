"""İndirici scriptlerinin (X, TikTok, Instagram, YouTube) ortak parçaları.

Komut satırı seçenekleri, link listesi okuma, girdi doğrulama, indirme
aracını profil/link başına çalıştırma ve sonda özet yazdırma burada.
Her script yalnızca kendi link ayrıştırıcısını ve gallery-dl/yt-dlp komutunu
tanımlar. Sadece standart kütüphane kullanılır.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

SUPPORTED_BROWSERS = ("firefox", "chrome", "edge", "brave", "opera", "vivaldi", "chromium")


def read_link_file(path: Path) -> list[str]:
    """Liste dosyasındaki linkleri okur; boş satırları ve '#' ile başlayanları atlar."""
    links = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            links.append(line)
    return links


def collect_unique(
    links: list[str],
    parse: Callable[[str], str],
    case_sensitive: bool = False,
) -> tuple[list[str], list[str]]:
    """Linkleri 'parse' ile ayrıştırır ve tekrarları atar.

    Kullanıcı adları için tekrar kontrolü büyük/küçük harf duyarsızdır;
    YouTube video kimlikleri gibi duyarlı değerler için case_sensitive=True.
    (geçerli değerler, hata mesajları) döndürür.
    """
    items: list[str] = []
    seen: set[str] = set()
    errors: list[str] = []
    for link in links:
        try:
            item = parse(link)
        except ValueError as error:
            errors.append(str(error))
            continue
        key = item if case_sensitive else item.lower()
        if key not in seen:
            seen.add(key)
            items.append(item)
    return items, errors


def archive_args(archive: Path, simulate: bool) -> list[str]:
    """İndirme kaydı (--download-archive) argümanlarını döndürür.

    Deneme modunda kayıt dosyası yoksa verilmez; yoksa gallery-dl boş kayıt
    ve klasör oluşturur. Varsa okunur ve deneme sadece yenileri listeler.
    """
    if simulate and not archive.exists():
        return []
    return ["--download-archive", str(archive)]


def cookie_args(browser: str | None, cookie_file: Path | None) -> list[str]:
    """Çerez kaynağı argümanlarını döndürür; cookie dosyası tarayıcının yerine geçer."""
    if cookie_file is not None:
        return ["--cookies", str(cookie_file)]
    if browser is not None:
        return ["--cookies-from-browser", browser]
    return []


def add_common_arguments(
    parser: argparse.ArgumentParser,
    *,
    link_help: str,
    default_target: Path,
    target_help: str,
    default_browser: str | None,
    browser_help: str,
    limit_help: str,
    deneme_help: str = "İndirmeden sadece bulunanları listele",
) -> None:
    """Bütün indiricilerde aynı olan seçenekleri ekler."""
    parser.add_argument("linkler", nargs="*", metavar="link", help=link_help)
    parser.add_argument("--liste", type=Path, help="Her satırında bir link olan metin dosyası")
    parser.add_argument("--tarayici", choices=SUPPORTED_BROWSERS, default=default_browser, help=browser_help)
    parser.add_argument("--cookie-dosyasi", type=Path, help="Tarayıcı yerine cookies.txt dosyası kullan")
    parser.add_argument(
        "--hedef",
        type=Path,
        default=default_target,
        help=f"{target_help} (varsayılan: {default_target})",
    )
    parser.add_argument("--limit", type=int, help=limit_help)
    parser.add_argument("--deneme", action="store_true", help=deneme_help)


def browser_choice(args: argparse.Namespace) -> str | None:
    """Cookie dosyası verildiyse tarayıcı çerezleri kullanılmaz."""
    return None if args.cookie_dosyasi else args.tarayici


def prepare(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    parse: Callable[[str], str],
    case_sensitive: bool = False,
) -> tuple[list[str], list[str]] | int:
    """Linkleri toplayıp doğrular.

    Başarılıysa (geçerli değerler, girdi hataları), değilse çıkış kodu döndürür.
    Hiç link yoksa argparse hatasıyla çıkar.
    """
    links: list[str] = list(args.linkler)
    if args.liste is not None:
        if not args.liste.is_file():
            print(f"HATA: Liste dosyası bulunamadı: {args.liste}", file=sys.stderr)
            return 1
        links += read_link_file(args.liste)
    if not links:
        parser.error("en az bir link ya da --liste gerekli")

    items, errors = collect_unique(links, parse, case_sensitive)
    for error in errors:
        print(f"HATA: {error}", file=sys.stderr)
    if not items:
        return 1

    if args.limit is not None and args.limit < 1:
        print("HATA: --limit 1 veya daha büyük olmalı.", file=sys.stderr)
        return 1
    if args.cookie_dosyasi is not None and not args.cookie_dosyasi.is_file():
        print(f"HATA: Cookie dosyası bulunamadı: {args.cookie_dosyasi}", file=sys.stderr)
        return 1
    return items, errors


@dataclass
class Job:
    """Tek bir profil/link için çalıştırılacak komutlar.

    steps: (başlık ya da None, komut) listesi; başlık varsa adımdan önce yazılır.
    """

    label: str
    title: str
    folder: Path
    steps: list[tuple[str | None, list[str]]] = field(default_factory=list)


def run_and_report(
    jobs: list[Job],
    errors: list[str],
    hints: str,
    start_note: str = "Başlıyor... (durdurmak için Ctrl+C)",
) -> int:
    """İşleri sırayla çalıştırır, sonda özet yazar ve çıkış kodunu döndürür.

    Bir iş hata verirse atlanır ve liste devam eder. Çıkış kodları:
    0 sorunsuz, 1 girdi hatası vardı, 2 bir iş sorunlu bitti, 130 Ctrl+C.
    """
    failed: list[str] = []
    for index, job in enumerate(jobs, start=1):
        print(f"\n[{index}/{len(jobs)}] {job.label} : {job.title}")
        print(f"Klasör : {job.folder}")
        print(start_note, flush=True)

        ok = True
        for step_label, cmd in job.steps:
            if step_label:
                print(f"\n--- {step_label} ---", flush=True)
            else:
                print(flush=True)
            try:
                result = subprocess.run(cmd)
            except KeyboardInterrupt:
                print("\nDurduruldu. Tekrar çalıştırınca kaldığı yerden devam eder.")
                return 130
            if result.returncode != 0:
                ok = False
        if not ok:
            failed.append(job.title)

    print("\n" + "=" * 40)
    print(f"Sorunsuz biten: {len(jobs) - len(failed)}/{len(jobs)}")
    if failed:
        print("Sorun çıkanlar: " + ", ".join(failed), file=sys.stderr)
        if hints:
            print(hints, file=sys.stderr)
        return 2
    if errors:
        return 1
    print("Bitti.")
    return 0
