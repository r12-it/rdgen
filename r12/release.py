"""Podpisuje wydanie klienta i uklada pliki dla serwera aktualizacji. Dziala lokalnie, nic nie wysyla.

  python release.py keygen
      Tworzy klucz. Pokazuje klucz publiczny, prywatny wklada do schowka (Windows). Zapisz go w Vaultwarden.
  python release.py build --version 1.5.5 --base-url https://it.example.com --files KATALOG --out KATALOG
      Pyta o klucz prywatny (nie widac go na ekranie) i tworzy drzewo plikow do skopiowania do katalogu glownego strony.

Wymaga: pip install cryptography
"""
import argparse
import base64
import getpass
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

KEY_ID = "custom-update"
CONTEXT = b"RustDesk update metadata v1\n"
RELEASES = "rustdesk/rustdesk/releases"
# Numer builda tylko 1-9: klient liczy 1.5.5+10 tak samo jak 1.5.6.
VERSION = re.compile(r"\d+\.\d+\.\d+(\+[1-9])?")


def fail(message):
    sys.exit(f"BLAD: {message}")


def public_b64(key):
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64encode(raw).decode()


def keygen():
    if sys.platform != "win32":
        fail("keygen dziala tylko w Windows, bo klucz prywatny trafia do schowka.")
    key = Ed25519PrivateKey.generate()
    seed = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    subprocess.run("clip", input=base64.b64encode(seed), check=True)
    print("Klucz prywatny jest w schowku. Wklej go teraz do Vaultwarden i nigdzie indziej.")
    print("Klucz publiczny (update_public_key):", public_b64(key))


def artifact_kind(name):
    if name.endswith(".exe"):
        return "windows", "x86_64", "exe"
    if name.endswith(".dmg"):
        for arch in ("aarch64", "x86_64"):
            if f"-{arch}." in name:
                return "macos", arch, "dmg"
    return None


def build(args):
    if not VERSION.fullmatch(args.version):
        fail("wersja musi miec postac X.Y.Z albo X.Y.Z+N, gdzie N to 1-9.")
    if not re.fullmatch(r"https://[a-z0-9.-]+", args.base_url):
        fail("base-url musi miec postac https://nazwa, bez portu i sciezki.")
    release_id = f"v{args.version}"
    source, out = Path(args.files), Path(args.out)
    if out.exists():
        fail(f"katalog {out} juz istnieje.")
    found = {}
    for path in sorted(p for p in source.rglob("*") if p.is_file()):
        kind = artifact_kind(path.name)
        if not kind:
            continue
        if kind in found:
            fail(f"dwa pliki dla {' '.join(kind)}: {found[kind].name}, {path.name}")
        if not re.fullmatch(r"[A-Za-z0-9._-]+", path.name):
            fail(f"niedozwolona nazwa pliku: {path.name}")
        found[kind] = path
    if not found:
        fail(f"brak plikow .exe i .dmg w {source}")
    # Dwa pliki o tej samej nazwie nadpisalyby sie w katalogu wydania.
    if len({p.name for p in found.values()}) != len(found):
        fail("powtorzona nazwa pliku")

    try:
        key = Ed25519PrivateKey.from_private_bytes(base64.b64decode((os.environ.get("RDGEN_SIGNING_KEY") or getpass.getpass("Klucz prywatny z Vaultwarden: ")).strip(), validate=True))
    except ValueError:
        fail("to nie jest klucz prywatny z keygen.")
    if args.public_key and public_b64(key) != args.public_key:
        fail("klucz prywatny nie pasuje do --public-key.")

    prefix = f"{args.base_url}/{RELEASES}/download/{release_id}/"
    target = out / RELEASES / "download" / release_id
    target.mkdir(parents=True)
    artifacts = []
    for (platform, arch, fmt), path in found.items():
        data = path.read_bytes()
        shutil.copyfile(path, target / path.name)
        artifacts.append({"platform": platform, "arch": arch, "format": fmt, "url": prefix + path.name,
                          "file_name": path.name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    metadata = json.dumps({
        "schema_version": 1, "app": "rustdesk", "package_id": "rustdesk", "version": args.version, "release_id": release_id,
        "published_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "signature_key_id": KEY_ID, "artifacts": artifacts,
    }, indent=2).encode()
    signature = {"schema_version": 1, "algorithm": "ed25519", "key_id": KEY_ID,
                 "signature": base64.b64encode(key.sign(CONTEXT + metadata)).decode()}
    (target / "rustdesk-update.json").write_bytes(metadata)
    (target / "rustdesk-update.json.sig").write_bytes(json.dumps(signature).encode())

    page = out / RELEASES / "tag" / release_id
    page.mkdir(parents=True)
    links = "".join(f'<li><a href="{a["url"]}">{a["file_name"]}</a></li>' for a in artifacts)
    (page / "index.html").write_text(f'<!doctype html><meta charset="utf-8"><title>{release_id}</title><ul>{links}</ul>\n', encoding="utf-8")
    latest = out / "api" / "version"
    latest.mkdir(parents=True)
    (latest / "latest").write_text(json.dumps({"url": f"{args.base_url}/{RELEASES}/tag/{release_id}"}), encoding="utf-8")

    print("Klucz publiczny:", public_b64(key))
    for a in artifacts:
        print(f'{a["platform"]} {a["arch"]}: {a["file_name"]} {a["size"]} B {a["sha256"]}')
    print(f"OK: {out}. Najpierw skopiuj katalog rustdesk, a api/version/latest na koncu: on wlacza aktualizacje u klientow.")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("keygen")
    b = sub.add_parser("build")
    for name in ("--version", "--base-url", "--files", "--out"):
        b.add_argument(name, required=True)
    b.add_argument("--public-key", default="")
    args = parser.parse_args()
    keygen() if args.command == "keygen" else build(args)


if __name__ == "__main__":
    main()
