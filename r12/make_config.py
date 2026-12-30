"""Zamienia konfiguracje klienta (sekret RDGEN_CONFIG) na zmienne srodowiska dla krokow budowy.

Uzywa bez zmian funkcji generate_custom_client z rdgen, zeby wynik byl taki sam jak z serwera rdgen.
Zapytanie do GitHuba, baza danych i zaszyfrowany ZIP sa podstawione: nic nie wychodzi poza te maszyne.

Wejscie (zmienne srodowiska):
  RDGEN_CONFIG   JSON z formularza rdgen (serverIP, key, exename, appname, direction, ...)
                 Dodatkowe pole r12_contact: adres pomocy pokazywany w oknie klienta
  RDGEN_ICON     opcjonalnie: ikona PNG jako data URL
  RDGEN_LOGO     opcjonalnie: logo PNG jako data URL
  RDGEN_PLATFORM windows | macos
  RDGEN_VERSION  tag RustDesk, np. 1.5.5
Wyjscie: wpisy w pliku GITHUB_ENV, obrazki w RUNNER_TEMP/rdgen/.
"""
import base64
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Te wartosci nie powinny pojawic sie w publicznym logu builda.
MASKED = ("custom", "server", "key", "apiServer")
REQUIRED = ("serverIP", "key", "exename", "appname")


def fail(message):
    sys.exit(f"BLAD: {message}")


def load_params():
    raw = os.environ.get("RDGEN_CONFIG", "").strip()
    if not raw:
        fail("brak sekretu RDGEN_CONFIG w ustawieniach repozytorium.")
    try:
        params = json.loads(raw)
    except ValueError:
        fail("RDGEN_CONFIG nie jest poprawnym JSON.")
    if not isinstance(params, dict):
        fail("RDGEN_CONFIG musi byc obiektem JSON.")
    missing = [k for k in REQUIRED if not params.get(k)]
    if missing:
        fail("w RDGEN_CONFIG brakuje pol: " + ", ".join(missing))
    platform = os.environ.get("RDGEN_PLATFORM", "")
    if platform not in ("windows", "macos"):
        fail(f"nieobslugiwana platforma: {platform!r}")
    version = os.environ.get("RDGEN_VERSION", "").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        fail("wersja musi miec postac X.Y.Z")
    params["platform"], params["version"] = platform, version
    for field, name in (("iconbase64", "RDGEN_ICON"), ("logobase64", "RDGEN_LOGO")):
        value = os.environ.get(name, "").strip()
        if value:
            params[field] = value
    check_update(params)
    contact = params.get("r12_contact", "")
    if contact and not re.fullmatch(r"[A-Za-z0-9._-]+@[A-Za-z0-9.-]+", contact):
        fail("r12_contact musi byc jednym adresem e-mail.")
    return params


def check_update(params):
    """Autoupdate z wlasnego serwera: klucz publiczny i adres musza byc podane razem."""
    public_key = params.get("update_public_key", "")
    if not public_key:
        return
    try:
        valid = len(base64.b64decode(public_key, validate=True)) == 32
    except (ValueError, TypeError):
        valid = False
    if not valid:
        fail("update_public_key musi byc kluczem ed25519 w base64 (32 bajty).")
    if not re.fullmatch(r"https://[a-z0-9.-]+", params.get("downloadLink", "")):
        fail("przy update_public_key pole downloadLink musi miec postac https://nazwa, bez portu i sciezki.")


def build_inputs(params, workdir):
    """Uruchamia generate_custom_client i zwraca slownik, ktory rdgen wlozylby do ZIP-a."""
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "rdgen.settings")
    import django

    django.setup()
    from rdgenerator import views

    captured = {}

    class FakeZip:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def setpassword(self, password):
            pass

        def write(self, path, arcname=None):
            captured.update(json.loads(Path(path).read_text()))

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"workflow_run_id": 0, "html_url": ""}

    views.pyzipper.AESZipFile = FakeZip
    views.requests.post = lambda *args, **kwargs: FakeResponse()
    views.GithubRun.save = lambda self, *args, **kwargs: None

    cwd = os.getcwd()
    os.chdir(workdir)
    try:
        result = views.generate_custom_client(params, "local")
    finally:
        os.chdir(cwd)
    if not result.get("success") or not captured:
        fail(f"rdgen odrzucil konfiguracje: {result.get('error', 'brak danych')}")
    return captured


def main():
    params = load_params()
    out = Path(os.environ["RUNNER_TEMP"]) / "rdgen"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as workdir:
        inputs = build_inputs(params, workdir)
        for kind, name in (("iconlink", "icon.png"), ("logolink", "logo.png"), ("privacylink", "privacy.png")):
            if inputs.get(f"{kind}_url") == "false":
                continue
            shutil.copyfile(Path(workdir) / "png" / inputs[f"{kind}_uuid"] / name, out / name)
    for wanted, kind in (("iconbase64", "iconlink"), ("logobase64", "logolink")):
        if params.get(wanted) and inputs.get(f"{kind}_url") == "false":
            fail(f"nie udalo sie odczytac obrazka {wanted}")

    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env_file:
        for name, value in inputs.items():
            value = str(value)
            if not value:
                continue
            if "\n" in value or "\r" in value:
                fail(f"pole {name} zawiera znak nowej linii")
            if name in MASKED:
                print(f"::add-mask::{value}")
            env_file.write(f"{name}={value}\n")
        if params.get("r12_contact"):
            env_file.write(f"r12_contact={params['r12_contact']}\n")
    print(f"OK: {inputs['filename']} {params['version']} {params['platform']}, "
          f"ikona: {'tak' if inputs['iconlink_url'] != 'false' else 'nie'}, "
          f"logo: {'tak' if inputs['logolink_url'] != 'false' else 'nie'}")


if __name__ == "__main__":
    main()
