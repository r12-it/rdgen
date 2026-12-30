"""Wydanie w forku: dodaje pliki z tej budowy do wydania vX.Y.Z i podpisuje dane autoupdate dla wszystkich plikow.

  python r12/publish_release.py --version 1.5.5 --files KATALOG

Uruchamia go workflow po budowie. Windows i macOS budujemy osobno, wiec wydanie zbiera pliki z obu.
Wejscie (zmienne srodowiska): RDGEN_CONFIG, GH_TOKEN, GH_REPO, GITHUB_SHA,
RDGEN_SIGNING_KEY (opcjonalnie; bez niego wydanie nie ma danych autoupdate).
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
META = ("rustdesk-update.json", "rustdesk-update.json.sig")


def fail(message):
    sys.exit(f"BLAD: {message}")


def gh(*args, check=True):
    result = subprocess.run(["gh", *args], text=True, capture_output=True)
    if check and result.returncode:
        fail(f"gh {' '.join(args[:3])}: {result.stderr.strip()}")
    return result


def checked_clients(source):
    """Pliki klienta z artefaktow, zgodne z sumami zapisanymi przez zadanie budowy."""
    sums = {}
    for path in source.glob("SHA256SUMS*.txt"):
        sums.update((name, digest) for digest, name in re.findall(r"^([0-9a-f]{64}) [ *](.+?)\r?$", path.read_text(), re.M))
    clients = sorted(p for p in source.iterdir() if p.suffix in (".exe", ".msi", ".dmg"))
    if not clients:
        fail(f"brak plikow klienta w {source}")
    for path in clients:
        if sums.get(path.name) != hashlib.sha256(path.read_bytes()).hexdigest():
            fail(f"suma SHA-256 nie zgadza sie: {path.name}")
    return clients


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--files", required=True, type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"\d+\.\d+\.\d+(\+[1-9])?", args.version):
        fail("wersja musi miec postac X.Y.Z albo X.Y.Z+N, gdzie N to 1-9.")
    tag = f"v{args.version}"
    clients = checked_clients(args.files)
    config = json.loads(os.environ["RDGEN_CONFIG"])

    if gh("release", "view", tag, check=False).returncode:
        gh("release", "create", tag, "--target", os.environ["GITHUB_SHA"], "--title", f"{config['appname']} {args.version}",
           "--notes", "Klient zbudowany w tym forku. Na strone trafia dopiero po deploy.")
    # Stare dane autoupdate nie pasowalyby do podmienionych plikow.
    for name in META:
        gh("release", "delete-asset", tag, name, "--yes", check=False)
    gh("release", "upload", tag, *map(str, clients), "--clobber")
    print("Wydanie:", tag, *(p.name for p in clients))

    if not config.get("update_public_key"):
        return print("Bez autoupdate: brak update_public_key w RDGEN_CONFIG.")
    if not os.environ.get("RDGEN_SIGNING_KEY"):
        return print("::warning::Brak sekretu RDGEN_SIGNING_KEY: wydanie bez danych autoupdate.")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        gh("release", "download", tag, "--dir", str(tmp / "in"), "--pattern", "*.exe", "--pattern", "*.dmg")
        subprocess.run([sys.executable, str(HERE / "release.py"), "build", "--version", args.version, "--base-url", config["downloadLink"],
                        "--files", str(tmp / "in"), "--out", str(tmp / "out"), "--public-key", config["update_public_key"]], check=True)
        folder = tmp / "out/rustdesk/rustdesk/releases/download" / tag
        gh("release", "upload", tag, *(str(folder / name) for name in META), "--clobber")
    print("Autoupdate podpisany.")


if __name__ == "__main__":
    main()
