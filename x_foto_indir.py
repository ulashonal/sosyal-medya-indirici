"""X (Twitter) profil fotoğraf indirici.

Linki verilen X profilindeki fotoğrafları (videolar hariç) bir klasöre indirir.
İndirme işini açık kaynaklı gallery-dl aracı yapar; bu script onu doğru
ayarlarla çalıştıran kolay bir arayüzdür.

X fotoğrafları sadece giriş yapmış kullanıcılara gösterdiği için, X'e giriş
yaptığın tarayıcının çerezleri kullanılır (şifre istenmez, okunmaz).

Örnek:
    python x_foto_indir.py https://x.com/kullanici
    python x_foto_indir.py @kullanici --tarayici firefox --limit 50
    python x_foto_indir.py https://x.com/kullanici --zip
    python x_foto_indir.py https://x.com/ad1 https://x.com/ad2 @ad3
    python x_foto_indir.py --liste linkler.txt
"""

from __future__ import annotations

import argparse
import re
import subprocess  # noqa: F401 (testler subprocess.run'ı buradan sahteler)
import sys
from pathlib import Path
from urllib.parse import urlparse

import indirici_ortak as ortak

IMAGE_EXTENSIONS = ("jpg", "jpeg", "png", "webp", "gif")
SUPPORTED_BROWSERS = ortak.SUPPORTED_BROWSERS
X_HOSTS = {"x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com", "mobile.x.com"}
# Profil adı olamayacak X sayfaları
RESERVED_PATHS = {"home", "explore", "search", "i", "notifications", "messages", "settings", "login", "intent", "hashtag"}
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{1,15}$")

DEFAULT_TARGET = Path.home() / "Downloads" / "X"


def parse_username(link: str) -> str:
    """Profil linkinden ya da '@ad' biçiminden kullanıcı adını çıkarır.

    Geçersizse ValueError fırlatır.
    """
    text = link.strip()
    if not text:
        raise ValueError("Link boş.")

    if text.startswith("@") or "/" not in text and "." not in text:
        candidate = text.lstrip("@")
    else:
        if not re.match(r"^https?://", text):
            text = "https://" + text
        parsed = urlparse(text)
        if parsed.hostname not in X_HOSTS:
            raise ValueError(f"Bu bir X/Twitter linki değil: {link}")
        parts = [p for p in parsed.path.split("/") if p]
        if not parts:
            raise ValueError("Linkte kullanıcı adı yok.")
        candidate = parts[0]

    if candidate.lower() in RESERVED_PATHS or not USERNAME_RE.match(candidate):
        raise ValueError(f"Geçerli bir kullanıcı adı değil: {candidate}")
    return candidate


def build_command(
    username: str,
    target: Path,
    browser: str | None = None,
    cookie_file: Path | None = None,
    limit: int | None = None,
    as_zip: bool = False,
    simulate: bool = False,
) -> list[str]:
    """gallery-dl için komut satırını hazırlar."""
    user_dir = target / username
    extensions = ", ".join(f"'{ext}'" for ext in IMAGE_EXTENSIONS)

    cmd = [
        sys.executable, "-m", "gallery_dl",
        f"https://x.com/{username}/media",
        "-D", str(user_dir),
        "-o", "videos=false",
        "-o", "retweets=false",
        "--filter", f"extension in ({extensions})",
        # X'i yormamak (ve hesabın kısıtlanmaması) için istekler arasında bekle
        "--sleep-request", "1.0-2.5",
    ]
    # Daha önce indirilenleri tekrar indirme (deneme modunda kayıt oluşturulmaz)
    cmd += ortak.archive_args(user_dir / ".indirilenler.sqlite3", simulate)
    cmd += ortak.cookie_args(browser, cookie_file)
    if limit is not None:
        cmd += ["--range", f"1-{limit}"]
    if as_zip:
        cmd.append("--zip")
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
        description="Bir ya da birden fazla X profilindeki fotoğrafları klasöre indirir."
    )
    ortak.add_common_arguments(
        parser,
        link_help="Profil linkleri (https://x.com/ad) ya da @ad; birden fazla verilebilir",
        default_target=DEFAULT_TARGET,
        target_help="Fotoğrafların kaydedileceği ana klasör",
        default_browser="firefox",
        browser_help="X'e giriş yaptığın tarayıcı (varsayılan: firefox)",
        limit_help="En fazla bu kadar fotoğraf indir",
        deneme_help="İndirmeden sadece neler bulunduğunu göster",
    )
    parser.add_argument("--zip", action="store_true", help="Fotoğrafları tek bir ZIP dosyasına koy")
    args = parser.parse_args(argv)

    prepared = ortak.prepare(args, parser, parse_username)
    if isinstance(prepared, int):
        return prepared
    usernames, errors = prepared

    target: Path = args.hedef.expanduser()
    jobs = [
        ortak.Job(
            label="Profil",
            title=f"@{username}",
            folder=target / username,
            steps=[(None, build_command(
                username,
                target,
                browser=ortak.browser_choice(args),
                cookie_file=args.cookie_dosyasi,
                limit=args.limit,
                as_zip=args.zip,
                simulate=args.deneme,
            ))],
        )
        for username in usernames
    ]
    return ortak.run_and_report(
        jobs,
        errors,
        hints=(
            "- X'e giriş yapılmış çerezleri kullandığından emin ol.\n"
            "- Chrome/Edge/Brave çerezleri okunamıyorsa --cookie-dosyasi kullan.\n"
            "- Hesap gizli, askıya alınmış ya da silinmiş olabilir."
        ),
    )


if __name__ == "__main__":
    sys.exit(main())
