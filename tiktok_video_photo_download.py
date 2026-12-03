"""TikTok profil video ve görsel indirici.

Linki verilen TikTok profilindeki videoları ve/veya fotoğraf gönderilerindeki
(slayt) görselleri bir klasöre indirir. Videoları yt-dlp, görselleri gallery-dl
indirir; bu script ikisini doğru ayarlarla çalıştıran kolay bir arayüzdür.

Herkese açık profiller için giriş gerekmez. Gerekirse TikTok'a giriş yaptığın
tarayıcının çerezleri kullanılabilir (şifre istenmez, okunmaz).

Örnek:
    python tiktok_video_photo_download.py https://www.tiktok.com/@kullanici
    python tiktok_video_photo_download.py @kullanici --tur gorsel
    python tiktok_video_photo_download.py @kullanici --tur hepsi --limit 20
    python tiktok_video_photo_download.py @ad1 @ad2 --tarayici firefox
    python tiktok_video_photo_download.py --liste linkler.txt
"""

from __future__ import annotations

import argparse
import re
import subprocess  # noqa: F401 (testler subprocess.run'ı buradan sahteler)
import sys
from pathlib import Path
from urllib.parse import urlparse

import indirici_ortak as ortak

SUPPORTED_BROWSERS = ortak.SUPPORTED_BROWSERS
TIKTOK_HOSTS = {"tiktok.com", "www.tiktok.com", "m.tiktok.com"}
# TikTok kullanıcı adı: harf, rakam, alt çizgi ve nokta; 2-24 karakter, nokta ile bitemez
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.]{1,23}[A-Za-z0-9_]$")

DEFAULT_TARGET = Path.home() / "Downloads" / "TikTok"
MEDIA_TYPES = ("video", "gorsel", "hepsi")


def parse_username(link: str) -> str:
    """Profil linkinden ya da '@ad' biçiminden kullanıcı adını çıkarır.

    Geçersizse ValueError fırlatır.
    """
    text = link.strip()
    if not text:
        raise ValueError("Link boş.")

    if text.startswith("@"):
        candidate = text[1:]
    elif "/" not in text and not text.lower().startswith(("tiktok.com", "www.tiktok.com")):
        candidate = text
    else:
        if not re.match(r"^https?://", text):
            text = "https://" + text
        parsed = urlparse(text)
        if parsed.hostname not in TIKTOK_HOSTS:
            raise ValueError(f"Bu bir TikTok profil linki değil: {link}")
        parts = [p for p in parsed.path.split("/") if p]
        if not parts or not parts[0].startswith("@"):
            raise ValueError(f"Linkte '@kullanici' kısmı yok: {link}")
        candidate = parts[0][1:]

    if not USERNAME_RE.match(candidate):
        raise ValueError(f"Geçerli bir kullanıcı adı değil: {candidate}")
    return candidate


def build_command(
    username: str,
    target: Path,
    browser: str | None = None,
    cookie_file: Path | None = None,
    limit: int | None = None,
    simulate: bool = False,
) -> list[str]:
    """yt-dlp için komut satırını hazırlar."""
    user_dir = target / username

    cmd = [
        sys.executable, "-m", "yt_dlp",
        f"https://www.tiktok.com/@{username}",
        # Dosya adı: tarih_videoID.uzantı (aynı ada çakışmaz)
        "-o", str(user_dir / "%(upload_date)s_%(id)s.%(ext)s"),
        # Var olan dosyanın üzerine asla yazma
        "--no-overwrites",
        # Daha önce indirilenleri tekrar indirme
        "--download-archive", str(user_dir / ".indirilenler.txt"),
        # İndirilemeyen tek bir gönderi yüzünden tümü durmasın
        "--ignore-errors",
        # TikTok'u yormamak (ve engellenmemek) için istekler arasında bekle
        "--sleep-requests", "1",
        "--sleep-interval", "2",
        "--max-sleep-interval", "5",
    ]
    cmd += ortak.cookie_args(browser, cookie_file)
    if limit is not None:
        cmd += ["--playlist-items", f"1:{limit}"]
    if simulate:
        cmd += ["--simulate", "--print", "%(upload_date)s  %(id)s  %(title).60s"]
    return cmd


def build_image_command(
    username: str,
    target: Path,
    browser: str | None = None,
    cookie_file: Path | None = None,
    limit: int | None = None,
    simulate: bool = False,
) -> list[str]:
    """Fotoğraf gönderilerindeki görseller için gallery-dl komut satırını hazırlar."""
    user_dir = target / username / "gorseller"

    cmd = [
        sys.executable, "-m", "gallery_dl",
        f"https://www.tiktok.com/@{username}/posts",
        "-D", str(user_dir),
        # Sadece görseller: video ve müzik indirme
        "-o", "videos=false",
        "-o", "audio=false",
        "-o", "photos=true",
        # Dosya adı: tarih_gönderiID_sıra.uzantı (aynı ada çakışmaz)
        "-f", "{date:%Y%m%d}_{id}_{num}.{extension}",
        # TikTok'u yormamak (ve engellenmemek) için istekler arasında bekle
        "--sleep-request", "1.0-2.5",
    ]
    # Daha önce indirilenleri tekrar indirme (deneme modunda kayıt oluşturulmaz)
    cmd += ortak.archive_args(user_dir / ".indirilenler.sqlite3", simulate)
    cmd += ortak.cookie_args(browser, cookie_file)
    if limit is not None:
        # Profil listesini en yeni N gönderiyle sınırla (videolar dahil sayılır,
        # yt-dlp tarafındaki --limit ile aynı anlam); tüm profili taramaz.
        cmd += ["-o", f"tiktok-range=1-{limit}"]
    if simulate:
        cmd.append("--simulate")
    return cmd


def read_link_file(path: Path) -> list[str]:
    """Liste dosyasındaki linkleri okur; boş satırları ve '#' ile başlayanları atlar."""
    return ortak.read_link_file(path)


def collect_usernames(links: list[str]) -> tuple[list[str], list[str]]:
    """Linklerden kullanıcı adlarını çıkarır (tekrarları atar).

    (geçerli kullanıcı adları, hata mesajları) döndürür.
    """
    return ortak.collect_unique(links, parse_username)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bir ya da birden fazla TikTok profilindeki videoları ve/veya görselleri klasöre indirir."
    )
    ortak.add_common_arguments(
        parser,
        link_help="Profil linkleri (https://www.tiktok.com/@ad) ya da @ad; birden fazla verilebilir",
        default_target=DEFAULT_TARGET,
        target_help="Videoların kaydedileceği ana klasör",
        default_browser=None,
        browser_help="Gerekirse TikTok'a giriş yaptığın tarayıcının çerezlerini kullan",
        limit_help="Profil başına en fazla bu kadar (en yeni) gönderi indir",
    )
    parser.add_argument(
        "--tur",
        choices=MEDIA_TYPES,
        default="video",
        help="Ne indirilsin: video (varsayılan), gorsel (fotoğraf gönderileri) ya da hepsi",
    )
    args = parser.parse_args(argv)

    prepared = ortak.prepare(args, parser, parse_username)
    if isinstance(prepared, int):
        return prepared
    usernames, errors = prepared

    target: Path = args.hedef.expanduser()
    builders = []
    if args.tur in ("video", "hepsi"):
        builders.append(("Videolar", build_command))
    if args.tur in ("gorsel", "hepsi"):
        builders.append(("Görseller", build_image_command))

    jobs = [
        ortak.Job(
            label="Profil",
            title=f"@{username}",
            folder=target / username,
            steps=[
                (label, builder(
                    username,
                    target,
                    browser=ortak.browser_choice(args),
                    cookie_file=args.cookie_dosyasi,
                    limit=args.limit,
                    simulate=args.deneme,
                ))
                for label, builder in builders
            ],
        )
        for username in usernames
    ]
    return ortak.run_and_report(
        jobs,
        errors,
        hints=(
            "- yt-dlp kurulu mu? python -m pip install --user -U \"yt-dlp[default,curl-cffi]\"\n"
            "- Görseller için gallery-dl gerekli: python -m pip install --user -U gallery-dl\n"
            "- TikTok sık değişir; önce yt-dlp ve gallery-dl'yi güncellemeyi dene.\n"
            "- Bazı gönderiler (silinmiş ya da TikTok'un engellediği '403' olanlar) atlanmış olabilir;\n"
            "  geri kalanlar yine de indirildi. Tekrar çalıştırınca sadece eksikler denenir.\n"
            "- Profil gizliyse ya da engel yiyorsan --tarayici firefox ile dene."
        ),
    )


if __name__ == "__main__":
    sys.exit(main())
