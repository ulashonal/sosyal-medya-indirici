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
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

IMAGE_EXTENSIONS = ("jpg", "jpeg", "png", "webp", "gif")
SUPPORTED_BROWSERS = ("firefox", "chrome", "edge", "brave", "opera", "vivaldi", "chromium")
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
    # Daha önce indirilenleri tekrar indirme. Deneme modunda kayıt dosyası
    # yoksa verilmez; yoksa gallery-dl boş kayıt ve klasör oluşturur.
    archive = user_dir / ".indirilenler.sqlite3"
    if not simulate or archive.exists():
        cmd += ["--download-archive", str(archive)]
    if cookie_file is not None:
        cmd += ["--cookies", str(cookie_file)]
    elif browser is not None:
        cmd += ["--cookies-from-browser", browser]
    if limit is not None:
        cmd += ["--range", f"1-{limit}"]
    if as_zip:
        cmd.append("--zip")
    if simulate:
        cmd.append("--simulate")
    return cmd


def read_link_file(path: Path) -> list[str]:
    """Liste dosyasındaki linkleri okur; boş satırları ve '#' ile başlayanları atlar."""
    links = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            links.append(line)
    return links


def collect_usernames(links: list[str]) -> tuple[list[str], list[str]]:
    """Linklerden kullanıcı adlarını çıkarır (tekrarları atar).

    (geçerli kullanıcı adları, hata mesajları) döndürür.
    """
    usernames: list[str] = []
    seen: set[str] = set()
    errors: list[str] = []
    for link in links:
        try:
            username = parse_username(link)
        except ValueError as error:
            errors.append(str(error))
            continue
        if username.lower() not in seen:
            seen.add(username.lower())
            usernames.append(username)
    return usernames, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bir ya da birden fazla X profilindeki fotoğrafları klasöre indirir."
    )
    parser.add_argument(
        "linkler",
        nargs="*",
        metavar="link",
        help="Profil linkleri (https://x.com/ad) ya da @ad; birden fazla verilebilir",
    )
    parser.add_argument(
        "--liste",
        type=Path,
        help="Her satırında bir profil linki olan metin dosyası",
    )
    parser.add_argument(
        "--tarayici",
        choices=SUPPORTED_BROWSERS,
        default="firefox",
        help="X'e giriş yaptığın tarayıcı (varsayılan: firefox)",
    )
    parser.add_argument(
        "--cookie-dosyasi",
        type=Path,
        help="Tarayıcı yerine cookies.txt dosyası kullan",
    )
    parser.add_argument(
        "--hedef",
        type=Path,
        default=DEFAULT_TARGET,
        help=f"Fotoğrafların kaydedileceği ana klasör (varsayılan: {DEFAULT_TARGET})",
    )
    parser.add_argument("--limit", type=int, help="En fazla bu kadar fotoğraf indir")
    parser.add_argument("--zip", action="store_true", help="Fotoğrafları tek bir ZIP dosyasına koy")
    parser.add_argument("--deneme", action="store_true", help="İndirmeden sadece neler bulunduğunu göster")
    args = parser.parse_args(argv)

    links: list[str] = list(args.linkler)
    if args.liste is not None:
        if not args.liste.is_file():
            print(f"HATA: Liste dosyası bulunamadı: {args.liste}", file=sys.stderr)
            return 1
        links += read_link_file(args.liste)
    if not links:
        parser.error("en az bir link ya da --liste gerekli")

    usernames, errors = collect_usernames(links)
    for error in errors:
        print(f"HATA: {error}", file=sys.stderr)
    if not usernames:
        return 1

    if args.limit is not None and args.limit < 1:
        print("HATA: --limit 1 veya daha büyük olmalı.", file=sys.stderr)
        return 1
    if args.cookie_dosyasi is not None and not args.cookie_dosyasi.is_file():
        print(f"HATA: Cookie dosyası bulunamadı: {args.cookie_dosyasi}", file=sys.stderr)
        return 1

    target: Path = args.hedef.expanduser()
    failed: list[str] = []

    for index, username in enumerate(usernames, start=1):
        cmd = build_command(
            username,
            target,
            browser=None if args.cookie_dosyasi else args.tarayici,
            cookie_file=args.cookie_dosyasi,
            limit=args.limit,
            as_zip=args.zip,
            simulate=args.deneme,
        )

        print(f"\n[{index}/{len(usernames)}] Profil : @{username}")
        print(f"Klasör : {target / username}")
        print("Başlıyor... (durdurmak için Ctrl+C)\n", flush=True)

        try:
            result = subprocess.run(cmd)
        except KeyboardInterrupt:
            print("\nDurduruldu. Tekrar çalıştırınca kaldığı yerden devam eder.")
            return 130

        if result.returncode != 0:
            failed.append(username)

    print("\n" + "=" * 40)
    print(f"Tamamlanan: {len(usernames) - len(failed)}/{len(usernames)} profil")
    if failed:
        print("Sorun çıkanlar: " + ", ".join(f"@{u}" for u in failed), file=sys.stderr)
        print(
            "- X'e giriş yapılmış çerezleri kullandığından emin ol.\n"
            "- Chrome/Edge/Brave çerezleri okunamıyorsa --cookie-dosyasi kullan.\n"
            "- Hesap gizli, askıya alınmış ya da silinmiş olabilir.",
            file=sys.stderr,
        )
        return 2
    if errors:
        return 1
    print("Bitti.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
