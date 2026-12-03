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
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

SUPPORTED_BROWSERS = ("firefox", "chrome", "edge", "brave", "opera", "vivaldi", "chromium")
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
    if cookie_file is not None:
        cmd += ["--cookies", str(cookie_file)]
    elif browser is not None:
        cmd += ["--cookies-from-browser", browser]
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
        # Profil listesini en yeni N gönderiyle sınırla (videolar dahil sayılır,
        # yt-dlp tarafındaki --limit ile aynı anlam); tüm profili taramaz.
        cmd += ["-o", f"tiktok-range=1-{limit}"]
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
        description="Bir ya da birden fazla TikTok profilindeki videoları ve/veya görselleri klasöre indirir."
    )
    parser.add_argument(
        "linkler",
        nargs="*",
        metavar="link",
        help="Profil linkleri (https://www.tiktok.com/@ad) ya da @ad; birden fazla verilebilir",
    )
    parser.add_argument("--liste", type=Path, help="Her satırında bir profil linki olan metin dosyası")
    parser.add_argument(
        "--tarayici",
        choices=SUPPORTED_BROWSERS,
        help="Gerekirse TikTok'a giriş yaptığın tarayıcının çerezlerini kullan",
    )
    parser.add_argument("--cookie-dosyasi", type=Path, help="Tarayıcı yerine cookies.txt dosyası kullan")
    parser.add_argument(
        "--hedef",
        type=Path,
        default=DEFAULT_TARGET,
        help=f"Videoların kaydedileceği ana klasör (varsayılan: {DEFAULT_TARGET})",
    )
    parser.add_argument(
        "--tur",
        choices=MEDIA_TYPES,
        default="video",
        help="Ne indirilsin: video (varsayılan), gorsel (fotoğraf gönderileri) ya da hepsi",
    )
    parser.add_argument("--limit", type=int, help="Profil başına en fazla bu kadar (en yeni) gönderi indir")
    parser.add_argument("--deneme", action="store_true", help="İndirmeden sadece bulunanları listele")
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

    builders = []
    if args.tur in ("video", "hepsi"):
        builders.append(("Videolar", build_command))
    if args.tur in ("gorsel", "hepsi"):
        builders.append(("Görseller", build_image_command))

    for index, username in enumerate(usernames, start=1):
        print(f"\n[{index}/{len(usernames)}] Profil : @{username}")
        print(f"Klasör : {target / username}")
        print("Başlıyor... (durdurmak için Ctrl+C)", flush=True)

        ok = True
        for label, builder in builders:
            cmd = builder(
                username,
                target,
                browser=None if args.cookie_dosyasi else args.tarayici,
                cookie_file=args.cookie_dosyasi,
                limit=args.limit,
                simulate=args.deneme,
            )
            print(f"\n--- {label} ---", flush=True)
            try:
                result = subprocess.run(cmd)
            except KeyboardInterrupt:
                print("\nDurduruldu. Tekrar çalıştırınca kaldığı yerden devam eder.")
                return 130
            if result.returncode != 0:
                ok = False

        if not ok:
            failed.append(username)

    print("\n" + "=" * 40)
    print(f"Sorunsuz biten: {len(usernames) - len(failed)}/{len(usernames)} profil")
    if failed:
        print("Sorun çıkanlar: " + ", ".join(f"@{u}" for u in failed), file=sys.stderr)
        print(
            "- yt-dlp kurulu mu? python -m pip install --user -U \"yt-dlp[default,curl-cffi]\"\n"
            "- Görseller için gallery-dl gerekli: python -m pip install --user -U gallery-dl\n"
            "- TikTok sık değişir; önce yt-dlp ve gallery-dl'yi güncellemeyi dene.\n"
            "- Bazı gönderiler (silinmiş ya da TikTok'un engellediği '403' olanlar) atlanmış olabilir;\n"
            "  geri kalanlar yine de indirildi. Tekrar çalıştırınca sadece eksikler denenir.\n"
            "- Profil gizliyse ya da engel yiyorsan --tarayici firefox ile dene.",
            file=sys.stderr,
        )
        return 2
    if errors:
        return 1
    print("Bitti.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
