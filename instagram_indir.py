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
import subprocess  # noqa: F401 (testler subprocess.run'ı buradan sahteler)
import sys
from pathlib import Path
from urllib.parse import urlparse

import indirici_ortak as ortak

SUPPORTED_BROWSERS = ortak.SUPPORTED_BROWSERS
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
    # Daha önce indirilenleri tekrar indirme (deneme modunda kayıt oluşturulmaz)
    cmd += ortak.archive_args(user_dir / ".indirilenler.sqlite3", simulate)
    cmd += ortak.cookie_args(browser, cookie_file)
    if limit is not None:
        # Dosya değil gönderi sayar: kaydırmalı gönderi 1 sayılır.
        # Sabitlenmiş gönderiler listenin başında geldiği için onlar da sayılır.
        cmd += ["-o", f"max-posts={limit}"]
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
        description=(
            "Bir ya da birden fazla Instagram profilindeki gönderileri ve Reels'leri "
            "klasöre indirir (hikayeler ve öne çıkanlar hariç)."
        )
    )
    ortak.add_common_arguments(
        parser,
        link_help="Profil linkleri (https://www.instagram.com/ad/); birden fazla verilebilir",
        default_target=DEFAULT_TARGET,
        target_help="İndirilenlerin kaydedileceği ana klasör",
        default_browser="firefox",
        browser_help="Instagram'a giriş yaptığın tarayıcı (varsayılan: firefox)",
        limit_help=(
            "Profil başına en fazla bu kadar (en yeni) gönderi indir; "
            "profile sabitlenmiş gönderiler de sayılır"
        ),
    )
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
                simulate=args.deneme,
            ))],
        )
        for username in usernames
    ]
    return ortak.run_and_report(
        jobs,
        errors,
        start_note="Başlıyor... (her istek arası 6-12 sn beklenir; durdurmak için Ctrl+C)",
        hints=(
            "Olası nedenler:\n"
            "- Profil gizli (takip etmiyorsun), silinmiş ya da kullanıcı adı değişmiş olabilir.\n"
            "- Giriş gerekiyor: seçtiğin tarayıcıda Instagram'a giriş yapmış olduğundan emin ol.\n"
            "- Chrome/Edge/Brave çerezleri okunamıyorsa --tarayici firefox ya da --cookie-dosyasi kullan.\n"
            "- Instagram geçici olarak engellemiş olabilir; bir süre bekleyip tekrar dene.\n"
            "- gallery-dl'yi güncelle: python -m pip install --user -U gallery-dl\n"
            "Bazı gönderiler indirilmiş olabilir; tekrar çalıştırınca sadece eksikler denenir."
        ),
    )


if __name__ == "__main__":
    sys.exit(main())
