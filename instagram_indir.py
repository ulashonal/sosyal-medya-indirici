"""Instagram profil indirici.

Linki verilen Instagram profilindeki gönderileri (fotoğraflar, kaydırmalı
gönderiler, videolar) ve Reels'leri bir klasöre indirir. Reels'ler 'reels',
diğer gönderiler 'gonderiler' alt klasörüne iner. İndirme işini açık kaynaklı
gallery-dl aracı yapar; bu script onu doğru ayarlarla çalıştıran kolay bir
arayüzdür.

Instagram profilleri sadece giriş yapmış kullanıcılara gösterdiği için,
Instagram'a giriş yaptığın tarayıcının çerezleri kullanılır (şifre istenmez,
okunmaz).

Örnek:
    python instagram_indir.py https://www.instagram.com/kullanici/
    python instagram_indir.py https://www.instagram.com/kullanici/ --limit 20
    python instagram_indir.py https://instagram.com/ad1 https://instagram.com/ad2
    python instagram_indir.py --liste linkler.txt --tarayici chrome
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

SUPPORTED_BROWSERS = ("firefox", "chrome", "edge", "brave", "opera", "vivaldi", "chromium")
INSTAGRAM_HOSTS = {"instagram.com", "www.instagram.com", "m.instagram.com"}
# Kullanıcı adı olamayacak Instagram sayfaları (gönderi, keşfet, hikaye vb.)
RESERVED_PATHS = {
    "p", "reel", "reels", "tv", "explore", "stories", "accounts", "direct",
    "about", "developer", "legal", "web", "challenge", "emails", "session",
}
# Profil linkinin sonunda olabilecek sekmeler (yine de profilin tamamı indirilir)
PROFILE_TABS = {"posts", "reels", "tagged"}
# Instagram kullanıcı adı: harf, rakam, nokta ve alt çizgi; en fazla 30 karakter,
# nokta ile başlayamaz/bitemez, art arda iki nokta olamaz
USERNAME_RE = re.compile(r"^(?!.*\.\.)[A-Za-z0-9_](?:[A-Za-z0-9._]{0,28}[A-Za-z0-9_])?$")

DEFAULT_TARGET = Path.home() / "Downloads" / "Instagram"
# Instagram çok sık istek atan hesabı kilitleyebilir; istekler arasında
# rastgele 6-12 sn bekle (gallery-dl'in kendi Instagram varsayılanıyla aynı,
# ileride değişse de etkilenmemek için açıkça yazıldı)
SLEEP_REQUEST = "6.0-12.0"


def parse_username(link: str) -> str:
    """Instagram profil linkinden kullanıcı adını çıkarır.

    Sadece profil linki kabul edilir; düz kullanıcı adı, '@ad' ya da gönderi
    linki verilirse ValueError fırlatır.
    """
    text = link.strip()
    if not text:
        raise ValueError("Link boş.")

    if "/" not in text and not text.lower().startswith(("instagram.com", "www.instagram.com")):
        raise ValueError(f"Profil linki ver (ör. https://www.instagram.com/{text.lstrip('@')}/): {link}")

    if not re.match(r"^https?://", text):
        text = "https://" + text
    parsed = urlparse(text)
    if parsed.hostname not in INSTAGRAM_HOSTS:
        raise ValueError(f"Bu bir Instagram linki değil: {link}")

    parts = [p for p in parsed.path.split("/") if p]
    if not parts:
        raise ValueError(f"Linkte kullanıcı adı yok: {link}")
    if parts[0].lower() in RESERVED_PATHS or (len(parts) > 1 and parts[1].lower() not in PROFILE_TABS):
        raise ValueError(f"Bu bir profil linki değil (gönderi ya da başka bir sayfa): {link}")

    candidate = parts[0]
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
    """gallery-dl için komut satırını hazırlar."""
    user_dir = target / username
    # gallery-dl her gönderiye type='reel' (tek videolu gönderi) ya da
    # type='post' bilgisini ekler; buna göre alt klasör seçilir
    directory = {
        "type == 'reel'": [username, "reels"],
        "": [username, "gonderiler"],
    }

    cmd = [
        sys.executable, "-m", "gallery_dl",
        # 'posts' profil ızgarasındaki her şeyi (Reels dahil) getirir
        f"https://www.instagram.com/{username}/posts/",
        "-d", str(target),
        "-o", "directory=" + json.dumps(directory, ensure_ascii=False),
        # Dosya adı: tarih_gönderiKodu_sıra.uzantı (aynı ada çakışmaz)
        "-f", "{date:%Y%m%d}_{post_shortcode}_{num}.{extension}",
        # Var olan dosyanın üzerine asla yazma
        "-o", "skip=true",
        "--sleep-request", SLEEP_REQUEST,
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
        # Dosya değil gönderi sayar: kaydırmalı gönderi 1 sayılır.
        # Sabitlenmiş gönderiler listenin başında geldiği için onlar da sayılır.
        cmd += ["-o", f"max-posts={limit}"]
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
        description=(
            "Bir ya da birden fazla Instagram profilindeki gönderileri ve Reels'leri "
            "klasöre indirir (hikayeler ve öne çıkanlar hariç)."
        )
    )
    parser.add_argument(
        "linkler",
        nargs="*",
        metavar="link",
        help="Profil linkleri (https://www.instagram.com/ad/); birden fazla verilebilir",
    )
    parser.add_argument("--liste", type=Path, help="Her satırında bir profil linki olan metin dosyası")
    parser.add_argument(
        "--tarayici",
        choices=SUPPORTED_BROWSERS,
        default="firefox",
        help="Instagram'a giriş yaptığın tarayıcı (varsayılan: firefox)",
    )
    parser.add_argument("--cookie-dosyasi", type=Path, help="Tarayıcı yerine cookies.txt dosyası kullan")
    parser.add_argument(
        "--hedef",
        type=Path,
        default=DEFAULT_TARGET,
        help=f"İndirilenlerin kaydedileceği ana klasör (varsayılan: {DEFAULT_TARGET})",
    )
    parser.add_argument(
        "--limit",
        type=int,
        help=(
            "Profil başına en fazla bu kadar (en yeni) gönderi indir; "
            "profile sabitlenmiş gönderiler de sayılır"
        ),
    )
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

    for index, username in enumerate(usernames, start=1):
        cmd = build_command(
            username,
            target,
            browser=None if args.cookie_dosyasi else args.tarayici,
            cookie_file=args.cookie_dosyasi,
            limit=args.limit,
            simulate=args.deneme,
        )

        print(f"\n[{index}/{len(usernames)}] Profil : @{username}")
        print(f"Klasör : {target / username}")
        print("Başlıyor... (her istek arası 6-12 sn beklenir; durdurmak için Ctrl+C)\n", flush=True)

        try:
            result = subprocess.run(cmd)
        except KeyboardInterrupt:
            print("\nDurduruldu. Tekrar çalıştırınca kaldığı yerden devam eder.")
            return 130

        if result.returncode != 0:
            failed.append(username)

    print("\n" + "=" * 40)
    print(f"Sorunsuz biten: {len(usernames) - len(failed)}/{len(usernames)} profil")
    if failed:
        print("Sorun çıkanlar: " + ", ".join(f"@{u}" for u in failed), file=sys.stderr)
        print(
            "Olası nedenler:\n"
            "- Profil gizli (takip etmiyorsun), silinmiş ya da kullanıcı adı değişmiş olabilir.\n"
            "- Giriş gerekiyor: seçtiğin tarayıcıda Instagram'a giriş yapmış olduğundan emin ol.\n"
            "- Chrome/Edge/Brave çerezleri okunamıyorsa --tarayici firefox ya da --cookie-dosyasi kullan.\n"
            "- Instagram geçici olarak engellemiş olabilir; bir süre bekleyip tekrar dene.\n"
            "- gallery-dl'yi güncelle: python -m pip install --user -U gallery-dl\n"
            "Bazı gönderiler indirilmiş olabilir; tekrar çalıştırınca sadece eksikler denenir.",
            file=sys.stderr,
        )
        return 2
    if errors:
        return 1
    print("Bitti.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
