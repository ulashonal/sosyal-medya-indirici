"""YouTube video ve ses indirici.

Linki verilen YouTube videosunu, Shorts'u, oynatma listesini ya da kanalı
bir klasöre indirir. İndirme işini yt-dlp yapar; bu script onu doğru
ayarlarla çalıştıran kolay bir arayüzdür.

Videolar en fazla 1080p indirilir; bunun için görüntü ve ses ffmpeg ile
birleştirilir. ffmpeg kurulu değilse tek parça (genelde 360p) indirilir.
--ses ile sadece ses (m4a) indirilir; bunun için ffmpeg gerekmez.

YouTube için yt-dlp bir JavaScript çalışma ortamı ister: deno varsa o,
yoksa Node.js kullanılır; ikisi de yoksa bazı videolar indirilemeyebilir.

Herkese açık videolar için giriş gerekmez. Yaş kısıtlamalı videolar için
YouTube'a giriş yaptığın tarayıcının çerezleri kullanılabilir.

Örnek:
    python youtube_indir.py https://www.youtube.com/watch?v=VIDEO
    python youtube_indir.py https://www.youtube.com/@kanal --limit 10
    python youtube_indir.py https://www.youtube.com/playlist?list=LISTE --ses
    python youtube_indir.py --liste linkler.txt --deneme
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess  # noqa: F401 (testler subprocess.run'ı buradan sahteler)
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import indirici_ortak as ortak

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
SHORT_HOSTS = {"youtu.be", "www.youtu.be"}
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
PLAYLIST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{2,64}$")
CHANNEL_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,100}$")
# Kanal linkinde korunacak sekmeler; diğerleri (ana sayfa vb.) videolar sekmesine çevrilir
CHANNEL_TABS = {"videos", "shorts", "streams"}
CHANNEL_PREFIXES = {"channel", "c", "user"}

DEFAULT_TARGET = Path.home() / "Downloads" / "YouTube"
# Dosya adı: tarih_başlık_[videoID].uzantı; başlık 80 bayta kısaltılır
FILE_NAME = "%(upload_date)s_%(title).80B_[%(id)s].%(ext)s"
CHANNEL_DIR = "%(channel,uploader|Bilinmeyen)s"


def parse_link(link: str) -> str:
    """YouTube linkini yt-dlp'ye verilecek düzgün biçime çevirir.

    Video, Shorts, oynatma listesi ve kanal linkleri kabul edilir; diğerleri
    için ValueError fırlatır.
    """
    text = link.strip()
    if not text:
        raise ValueError("Link boş.")
    if "/" not in text:
        raise ValueError(f"YouTube linki ver (video, oynatma listesi ya da kanal): {link}")
    if not re.match(r"^https?://", text):
        text = "https://" + text

    parsed = urlparse(text)
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]
    query = parse_qs(parsed.query)

    if host in SHORT_HOSTS:
        if parts and VIDEO_ID_RE.match(parts[0]):
            return f"https://www.youtube.com/watch?v={parts[0]}"
        raise ValueError(f"Linkte video kimliği yok: {link}")

    if host not in YOUTUBE_HOSTS:
        raise ValueError(f"Bu bir YouTube linki değil: {link}")
    if not parts:
        raise ValueError(f"Linkte video, liste ya da kanal yok: {link}")

    first = parts[0]
    if first == "watch":
        video_id = (query.get("v") or [""])[0]
        if VIDEO_ID_RE.match(video_id):
            # Linkteki oynatma listesi yok sayılır; sadece bu video indirilir
            return f"https://www.youtube.com/watch?v={video_id}"
        raise ValueError(f"Linkte geçerli bir video kimliği yok: {link}")

    if first == "shorts":
        if len(parts) > 1 and VIDEO_ID_RE.match(parts[1]):
            return f"https://www.youtube.com/shorts/{parts[1]}"
        raise ValueError(f"Linkte geçerli bir Shorts kimliği yok: {link}")

    if first == "playlist":
        list_id = (query.get("list") or [""])[0]
        if PLAYLIST_ID_RE.match(list_id):
            return f"https://www.youtube.com/playlist?list={list_id}"
        raise ValueError(f"Linkte oynatma listesi kimliği yok: {link}")

    if first.startswith("@"):
        channel, rest = first, parts[1:]
        if not CHANNEL_NAME_RE.match(channel[1:]):
            raise ValueError(f"Geçerli bir kanal adı değil: {channel}")
    elif first in CHANNEL_PREFIXES and len(parts) > 1:
        channel, rest = f"{first}/{parts[1]}", parts[2:]
        if not CHANNEL_NAME_RE.match(parts[1]):
            raise ValueError(f"Geçerli bir kanal adı değil: {parts[1]}")
    else:
        raise ValueError(f"Bu bir video, oynatma listesi ya da kanal linki değil: {link}")

    tab = rest[0].lower() if rest and rest[0].lower() in CHANNEL_TABS else "videos"
    return f"https://www.youtube.com/{channel}/{tab}"


def build_command(
    url: str,
    target: Path,
    browser: str | None = None,
    cookie_file: Path | None = None,
    limit: int | None = None,
    audio: bool = False,
    has_ffmpeg: bool = False,
    js_runtime: str | None = None,
    simulate: bool = False,
) -> list[str]:
    """yt-dlp için komut satırını hazırlar."""
    if audio:
        # Sadece ses: m4a olduğu gibi indirilir, dönüştürme (ffmpeg) gerekmez
        fmt = "ba[ext=m4a]/ba"
        output = target / CHANNEL_DIR / "ses" / FILE_NAME
        # Ses ayrı kayıt tutar; aynı videonun görüntülüsü inmiş olsa da ses iner
        archive = target / ".indirilenler_ses.txt"
    else:
        # ffmpeg varsa en fazla 1080p görüntü + ses birleştirilir; yoksa tek parça
        fmt = "bv*[height<=1080]+ba/b[height<=1080]/b" if has_ffmpeg else "b[ext=mp4]/b"
        output = target / CHANNEL_DIR / FILE_NAME
        archive = target / ".indirilenler.txt"

    cmd = [
        sys.executable, "-m", "yt_dlp",
        url,
        "-f", fmt,
        "-o", str(output),
        # Var olan dosyanın üzerine asla yazma
        "--no-overwrites",
        # İndirilemeyen tek bir video yüzünden tümü durmasın
        "--ignore-errors",
        # YouTube'u yormamak (ve engellenmemek) için istekler arasında bekle
        "--sleep-requests", "1",
        "--sleep-interval", "2",
        "--max-sleep-interval", "5",
    ]
    if not audio and has_ffmpeg:
        cmd += ["--merge-output-format", "mp4"]
    if js_runtime is not None and js_runtime != "deno":
        # yt-dlp varsayılan olarak sadece deno'yu kullanır; diğerini açıkça bildir
        cmd += ["--js-runtimes", js_runtime]
    # Daha önce indirilenleri tekrar indirme (deneme modunda kayıt oluşturulmaz)
    cmd += ortak.archive_args(archive, simulate)
    cmd += ortak.cookie_args(browser, cookie_file)
    if limit is not None:
        # Kanal ve listelerde en yeni N video; tek videoda etkisi yok
        cmd += ["--playlist-items", f"1:{limit}"]
    if simulate:
        cmd += ["--simulate", "--print", "%(upload_date)s  %(id)s  %(title).60s"]
    return cmd


def find_js_runtime() -> str | None:
    """yt-dlp'nin YouTube için kullanacağı JavaScript çalışma ortamını bulur."""
    for runtime in ("deno", "node"):
        if shutil.which(runtime) is not None:
            return runtime
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="YouTube videolarını, oynatma listelerini ya da kanalları klasöre indirir."
    )
    ortak.add_common_arguments(
        parser,
        link_help="Video, Shorts, oynatma listesi ya da kanal linkleri; birden fazla verilebilir",
        default_target=DEFAULT_TARGET,
        target_help="İndirilenlerin kaydedileceği ana klasör",
        default_browser=None,
        browser_help="Gerekirse (yaş kısıtlaması vb.) YouTube'a giriş yaptığın tarayıcının çerezlerini kullan",
        limit_help="Kanal ya da liste başına en fazla bu kadar (en yeni) video indir",
    )
    parser.add_argument("--ses", action="store_true", help="Sadece sesi indir (m4a; ffmpeg gerekmez)")
    args = parser.parse_args(argv)

    prepared = ortak.prepare(args, parser, parse_link, case_sensitive=True)
    if isinstance(prepared, int):
        return prepared
    urls, errors = prepared

    has_ffmpeg = shutil.which("ffmpeg") is not None
    if not args.ses and not has_ffmpeg:
        print(
            "UYARI: ffmpeg bulunamadı; videolar tek parça (genelde en fazla 360p) iner.\n"
            "       Yüksek kalite için ffmpeg kur: winget install Gyan.FFmpeg",
            file=sys.stderr,
        )

    js_runtime = find_js_runtime()
    if js_runtime is None:
        print(
            "UYARI: JavaScript çalışma ortamı (deno ya da Node.js) bulunamadı;\n"
            "       YouTube videolarının çoğu indirilemeyebilir. Node.js kur: winget install OpenJS.NodeJS.LTS",
            file=sys.stderr,
        )

    target: Path = args.hedef.expanduser()
    jobs = [
        ortak.Job(
            label="Link",
            title=url,
            folder=target,
            steps=[(None, build_command(
                url,
                target,
                browser=ortak.browser_choice(args),
                cookie_file=args.cookie_dosyasi,
                limit=args.limit,
                audio=args.ses,
                has_ffmpeg=has_ffmpeg,
                js_runtime=js_runtime,
                simulate=args.deneme,
            ))],
        )
        for url in urls
    ]
    return ortak.run_and_report(
        jobs,
        errors,
        hints=(
            "- yt-dlp'yi güncelle: python -m pip install --user -U \"yt-dlp[default,curl-cffi]\"\n"
            "- Yaş kısıtlamalı ya da üyelere özel videolar için --tarayici firefox ile dene.\n"
            "- Silinmiş ya da gizli videolar atlanmış olabilir; geri kalanlar yine de indirildi.\n"
            "  Tekrar çalıştırınca sadece eksikler denenir."
        ),
    )


if __name__ == "__main__":
    sys.exit(main())
