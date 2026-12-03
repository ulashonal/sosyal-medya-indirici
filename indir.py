"""Tek giriş noktası: linke bakıp doğru indiriciyi çalıştırır.

X, TikTok, Instagram ve YouTube linkleri karışık verilebilir; her link kendi
platformunun scriptine (x_foto_indir, tiktok_video_photo_download,
instagram_indir, youtube_indir) gönderilir. Platforma özel seçenekler
(--tur, --zip, --ses gibi) için ilgili scripti doğrudan kullan.

Örnek:
    python indir.py https://x.com/ad https://www.instagram.com/ad/ https://youtu.be/VIDEO
    python indir.py --liste linkler.txt --deneme
    python indir.py --liste linkler.txt --limit 20 --hedef D:\\Arsiv
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from urllib.parse import urlparse

import indirici_ortak as ortak
import instagram_indir
import tiktok_video_photo_download
import x_foto_indir
import youtube_indir


@dataclass(frozen=True)
class Platform:
    name: str  # ekranda ve --hedef altındaki klasör adında kullanılır
    hosts: tuple[str, ...]  # bu alan adları ve alt alan adları
    module: ModuleType


PLATFORMS = (
    Platform("X", ("x.com", "twitter.com"), x_foto_indir),
    Platform("TikTok", ("tiktok.com",), tiktok_video_photo_download),
    Platform("Instagram", ("instagram.com",), instagram_indir),
    Platform("YouTube", ("youtube.com", "youtu.be"), youtube_indir),
)


def detect_platform(link: str) -> Platform:
    """Linkin hangi platforma ait olduğunu bulur; bulamazsa ValueError fırlatır."""
    text = link.strip()
    if not text:
        raise ValueError("Link boş.")
    if "/" not in text:
        raise ValueError(f"Platformu anlamak için tam link ver (ör. https://x.com/{text.lstrip('@')}): {link}")
    if not re.match(r"^https?://", text):
        text = "https://" + text
    host = (urlparse(text).hostname or "").lower()
    for platform in PLATFORMS:
        if any(host == h or host.endswith("." + h) for h in platform.hosts):
            return platform
    raise ValueError(f"Desteklenmeyen site (X, TikTok, Instagram, YouTube destekleniyor): {link}")


def group_links(links: list[str]) -> tuple[dict[Platform, list[str]], list[str]]:
    """Linkleri platformlara ayırır (ilk görülme sırasıyla).

    (platform -> linkler, hata mesajları) döndürür.
    """
    groups: dict[Platform, list[str]] = {}
    errors: list[str] = []
    for link in links:
        try:
            platform = detect_platform(link)
        except ValueError as error:
            errors.append(str(error))
            continue
        groups.setdefault(platform, []).append(link.strip())
    return groups, errors


def forwarded_args(args: argparse.Namespace, platform: Platform) -> list[str]:
    """Platform scriptine aktarılacak ortak seçenekler.

    Verilmeyen seçenekler aktarılmaz; böylece her script kendi varsayılanını
    (tarayıcı, indirme klasörü) kullanır.
    """
    extra: list[str] = []
    if args.deneme:
        extra.append("--deneme")
    if args.limit is not None:
        extra += ["--limit", str(args.limit)]
    if args.tarayici is not None:
        extra += ["--tarayici", args.tarayici]
    if args.cookie_dosyasi is not None:
        extra += ["--cookie-dosyasi", str(args.cookie_dosyasi)]
    if args.hedef is not None:
        extra += ["--hedef", str(args.hedef.expanduser() / platform.name)]
    return extra


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="X, TikTok, Instagram ve YouTube linklerini doğru indiriciye gönderir."
    )
    parser.add_argument("linkler", nargs="*", metavar="link", help="Herhangi bir desteklenen siteden linkler")
    parser.add_argument("--liste", type=Path, help="Her satırında bir link olan metin dosyası")
    parser.add_argument(
        "--tarayici",
        choices=ortak.SUPPORTED_BROWSERS,
        help="Çerezleri kullanılacak tarayıcı (verilmezse her script kendi varsayılanını kullanır)",
    )
    parser.add_argument("--cookie-dosyasi", type=Path, help="Tarayıcı yerine cookies.txt dosyası kullan")
    parser.add_argument(
        "--hedef",
        type=Path,
        help="Ana klasör; her site için altında ayrı klasör açılır (varsayılan: İndirilenler\\<Site>)",
    )
    parser.add_argument("--limit", type=int, help="Profil/kanal başına en fazla bu kadar gönderi ya da video")
    parser.add_argument("--deneme", action="store_true", help="İndirmeden sadece bulunanları listele")
    args = parser.parse_args(argv)

    links: list[str] = list(args.linkler)
    if args.liste is not None:
        if not args.liste.is_file():
            print(f"HATA: Liste dosyası bulunamadı: {args.liste}", file=sys.stderr)
            return 1
        links += ortak.read_link_file(args.liste)
    if not links:
        parser.error("en az bir link ya da --liste gerekli")

    groups, errors = group_links(links)
    for error in errors:
        print(f"HATA: {error}", file=sys.stderr)
    if not groups:
        return 1

    worst = 1 if errors else 0
    for platform, platform_links in groups.items():
        print(f"\n{'#' * 10} {platform.name} ({len(platform_links)} link) {'#' * 10}", flush=True)
        code = platform.module.main(platform_links + forwarded_args(args, platform))
        if code == 130:
            return 130
        worst = max(worst, code)

    print("\n" + "#" * 40)
    print("Tüm siteler bitti." if worst == 0 else "Bitti; bazı linklerde sorun çıktı (yukarıdaki özetlere bak).")
    return worst


if __name__ == "__main__":
    sys.exit(main())
