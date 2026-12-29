"""Domyka autoupdate z wlasnego serwera po poprawce allow_custom_update.py. Uruchamiac w zrodlach RustDesk.

  python3 patch_update.py --base-url https://it.example.com            zmiany w kodzie
  python3 patch_update.py --base-url https://it.example.com --check    tylko kontrola

Zmiany: sprawdzanie wersji przez GET (wystarcza pliki statyczne, klient nie wysyla danych urzadzenia)
i jeden zaufany klucz (bez klucza RustDesk). Kazde nietrafione miejsce przerywa build.
"""
import argparse
import re
import sys
from pathlib import Path

POST = "client.post(&url).json(&request).send()"
GET = "client.get(&url).send()"
OFFICIAL = re.compile(r'TrustedUpdateKey \{\s*key_id: "2026-ed25519-main",.*?\],\s*\},?\s*', re.S)


def fail(message):
    sys.exit(f"BLAD: {message}")


def patch():
    common = Path("src/common.rs")
    text = common.read_text(encoding="utf-8")
    binding = "let (request, url) =\n        hbb_common::version_check_request("
    if text.count(POST) != 2 or text.count(binding) != 1:
        fail("zmienil sie kod sprawdzania wersji w src/common.rs")
    text = text.replace(POST, GET).replace(binding, binding.replace("(request", "(_request"))
    common.write_text(text, encoding="utf-8", newline="\n")

    metadata = Path("src/update_metadata.rs")
    text, n = OFFICIAL.subn("", metadata.read_text(encoding="utf-8"))
    if n != 1:
        fail("nie znaleziono klucza RustDesk w src/update_metadata.rs")
    metadata.write_text(text, encoding="utf-8", newline="\n")


def check(base):
    def need(path, *wanted, absent=()):
        text = Path(path).read_text(encoding="utf-8")
        for item in wanted:
            if item not in text:
                fail(f"{path}: brak {item!r}")
        for item in absent:
            if item in text:
                fail(f"{path}: zostalo {item!r}")

    need("libs/hbb_common/src/lib.rs", f'"{base}/api/version/latest"', absent=["api.rustdesk.com/version/latest"])
    need("src/common.rs", GET, absent=[POST, "pub fn check_software_update() {\n    if is_custom_client()"])
    need("src/updater/artifact.rs", f'format!("{base}/rustdesk/rustdesk/releases/download/{{release_id}}/")',
         absent=['format!("https://github.com/', 'if !url.starts_with("https://github.com/")'])
    need("src/update_metadata.rs", 'key_id: "custom-update"', absent=["2026-ed25519-main"])
    print("OK: autoupdate z", base)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.check:
        patch()
    check(args.base_url)


if __name__ == "__main__":
    main()
