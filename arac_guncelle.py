"""İndirme araçlarını (gallery-dl, yt-dlp) güncelleme denetleyicisi.

Bu repodaki indiriciler gallery-dl ve yt-dlp'ye dayanır. Bu araçlar sık
değişir ve bozulmaların en yaygın sebebidir. Script, kurulu sürümleri
PyPI'deki en son sürümlerle karşılaştırır; --uygula verilirse eski olanları
`pip install --user -U` ile günceller ve ardından repodaki testleri çalıştırır.

Varsayılan deneme modudur: hiçbir şey değiştirilmez, sadece tablo gösterilir.

Çıkış kodları:
    0  her şey güncel (ya da güncellendi ve testler geçti)
    1  hata (sürüm kontrol edilemedi, pip başarısız, testler başarısız)
    2  deneme modu ve en az bir güncelleme var (zamanlanmış görev için)

Örnek:
    python arac_guncelle.py
    python arac_guncelle.py --uygula
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple


class Tool(NamedTuple):
    name: str      # tabloda görünen ad
    dist: str      # dağıtım adı: kurulu sürüm ve PyPI sorgusu için
    pip_spec: str  # pip install'a verilecek paket tanımı


TOOLS = (
    Tool("gallery-dl", "gallery-dl", "gallery-dl"),
    Tool("yt-dlp", "yt-dlp", "yt-dlp[default,curl-cffi]"),
)

PYPI_URL = "https://pypi.org/pypi/{name}/json"
USER_AGENT = "arac-guncelle/1.0"
TIMEOUT_SECONDS = 10
REPO_DIR = Path(__file__).resolve().parent

STATUS_CURRENT = "güncel"
STATUS_OUTDATED = "güncelleme var"
STATUS_MISSING = "kurulu değil"
STATUS_UNKNOWN = "kontrol edilemedi"


@dataclass
class ToolStatus:
    tool: Tool
    installed: str | None   # None: kurulu değil
    latest: str | None      # None: PyPI'den öğrenilemedi
    status: str

    @property
    def needs_action(self) -> bool:
        """Güncellenmesi (ya da kurulması) gerekiyor mu?"""
        return self.status in (STATUS_OUTDATED, STATUS_MISSING)


def parse_version(text: str) -> tuple[int, ...]:
    """'2026.11.23' → (2026, 11, 23). Sayı olmayan parça varsa ValueError."""
    return tuple(int(part) for part in text.strip().split("."))


def needs_update(installed: str, latest: str) -> bool:
    """Kurulu sürüm en son sürümden eski mi?

    Sürümler sayısal olarak ayrıştırılamazsa (ör. '1.0rc1') sadece
    farklı olup olmadıklarına bakılır.
    """
    try:
        return parse_version(installed) < parse_version(latest)
    except ValueError:
        return installed.strip() != latest.strip()


def installed_version(dist: str) -> str | None:
    """Kurulu sürümü döndürür; paket kurulu değilse None."""
    try:
        return importlib.metadata.version(dist)
    except importlib.metadata.PackageNotFoundError:
        return None


def fetch_latest_version(name: str) -> str:
    """PyPI JSON API'sinden en son sürümü okur.

    Ağ hatasında OSError, beklenmeyen yanıtta ValueError fırlatır.
    """
    request = urllib.request.Request(
        PYPI_URL.format(name=name), headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        data = json.load(response)
    try:
        version = data["info"]["version"]
    except (KeyError, TypeError) as error:
        raise ValueError("PyPI yanıtında sürüm bilgisi yok") from error
    if not isinstance(version, str) or not version:
        raise ValueError("PyPI yanıtında sürüm bilgisi yok")
    return version


def check_tool(tool: Tool) -> ToolStatus:
    """Bir aracın kurulu ve en son sürümünü bulup durumunu belirler."""
    installed = installed_version(tool.dist)
    try:
        latest = fetch_latest_version(tool.dist)
    except (OSError, ValueError) as error:
        print(f"HATA: {tool.name} için en son sürüm öğrenilemedi: {error}", file=sys.stderr)
        return ToolStatus(tool, installed, None, STATUS_UNKNOWN)

    if installed is None:
        status = STATUS_MISSING
    elif needs_update(installed, latest):
        status = STATUS_OUTDATED
    else:
        status = STATUS_CURRENT
    return ToolStatus(tool, installed, latest, status)


def print_table(statuses: list[ToolStatus]) -> None:
    """Araç / kurulu / en son / durum tablosunu yazdırır."""
    rows = [("araç", "kurulu", "en son", "durum")]
    for item in statuses:
        rows.append((
            item.tool.name,
            item.installed or STATUS_MISSING,
            item.latest or "?",
            item.status,
        ))
    widths = [max(len(row[i]) for row in rows) for i in range(4)]
    for index, row in enumerate(rows):
        print("  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip())
        if index == 0:
            print("  ".join("-" * width for width in widths))


def pip_install_command(tool: Tool) -> list[str]:
    """Aracı kullanıcı dizinine kuran/güncelleyen pip komutu."""
    return [sys.executable, "-m", "pip", "install", "--user", "-U", tool.pip_spec]


def rollback_command(tool: Tool, old_version: str | None) -> str:
    """Güncellemeyi geri almak için kullanıcıya gösterilecek komut."""
    if old_version is None:
        return f"python -m pip uninstall {tool.dist}"
    return f'python -m pip install --user "{tool.pip_spec}=={old_version}"'


def run(cmd: list[str], cwd: str | None = None) -> int:
    """Komutu çalıştırır, çıkış kodunu döndürür (çıktı ekrana akar)."""
    try:
        return subprocess.run(cmd, cwd=cwd).returncode
    except OSError as error:
        print(f"HATA: Komut çalıştırılamadı: {error}", file=sys.stderr)
        return 1


def apply_updates(statuses: list[ToolStatus]) -> bool:
    """Eski/kurulu olmayan araçları günceller, sonra testleri çalıştırır.

    Her şey yolundaysa True döndürür.
    """
    pending = [item for item in statuses if item.needs_action]
    if not pending:
        return True

    ok = True
    updated: list[ToolStatus] = []
    for item in pending:
        print(f"\n{item.tool.name} güncelleniyor...", flush=True)
        if run(pip_install_command(item.tool)) == 0:
            updated.append(item)
        else:
            print(f"HATA: {item.tool.name} güncellenemedi (pip başarısız).", file=sys.stderr)
            ok = False

    if not updated:
        return ok

    print("\nTestler çalıştırılıyor...", flush=True)
    if run([sys.executable, "-m", "unittest"], cwd=str(REPO_DIR)) == 0:
        print("Testler geçti.")
        return ok

    print("HATA: Güncellemeden sonra testler başarısız.", file=sys.stderr)
    print("Önceki sürüme dönmek için:", file=sys.stderr)
    for item in updated:
        print(f"  {rollback_command(item.tool, item.installed)}", file=sys.stderr)
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="gallery-dl ve yt-dlp için PyPI'de yeni sürüm olup olmadığını denetler."
    )
    parser.add_argument(
        "--uygula",
        action="store_true",
        help="Eski araçları pip ile güncelle ve ardından testleri çalıştır "
             "(verilmezse sadece gösterir, hiçbir şey değiştirmez)",
    )
    args = parser.parse_args(argv)

    statuses = [check_tool(tool) for tool in TOOLS]
    print_table(statuses)
    check_failed = any(item.status == STATUS_UNKNOWN for item in statuses)
    has_updates = any(item.needs_action for item in statuses)

    if not args.uygula:
        if has_updates:
            print("\nGüncellemek için: python arac_guncelle.py --uygula")
        if check_failed:
            return 1
        return 2 if has_updates else 0

    ok = apply_updates(statuses)
    if not has_updates:
        print("\nGüncellenecek araç yok.")
    if check_failed or not ok:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
