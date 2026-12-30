"""Tworzy workflow r12-*.yml z oryginalnych plikow rdgen.

Uruchom po kazdej synchronizacji forka:  python3 r12/make_workflows.py
Sprawdzenie bez zapisu (DryRun):         python3 r12/make_workflows.py --check
Kazda zamiana musi trafic; gdy autor rdgen zmieni oryginal, skrypt przerwie zamiast wydac zly plik.
"""
import re
import sys
from pathlib import Path

WF = Path(__file__).resolve().parent.parent / ".github" / "workflows"
HEADER = "# PLIK GENEROWANY przez r12/make_workflows.py z {src}. Nie edytowac recznie.\n"
UPSTREAM_RAW = "https://raw.githubusercontent.com/bryangerlach/rdgen/refs/heads/master/"
OWN_RAW = "https://raw.githubusercontent.com/${{ github.repository }}/${{ github.sha }}/"


def sub(text, pattern, repl, count=1, flags=re.M | re.S):
    new, n = re.subn(pattern, lambda m: repl, text, flags=flags)
    if n != count:
        sys.exit(f"BLAD: wzorzec trafil {n} razy zamiast {count}: {pattern[:90]!r}")
    return new


def step(name):
    """Caly krok o podanej nazwie, do nastepnego kroku albo zadania."""
    return rf"^      - name: {re.escape(name)}\n.*?(?=^      - |^      # |^  [a-z]|\Z)"


def job(name):
    return rf"^  {re.escape(name)}:\n.*?(?=^  [A-Za-z]|\Z)"


def config_step(platform):
    return f"""      - name: Konfiguracja klienta
        uses: ./.github/actions/r12-config
        with:
          config: ${{{{ secrets.RDGEN_CONFIG }}}}
          icon: ${{{{ secrets.RDGEN_ICON }}}}
          logo: ${{{{ secrets.RDGEN_LOGO }}}}
          platform: {platform}
          version: ${{{{ inputs.version }}}}

"""


# Kroki rdgen, ktore ustawiaja serwer, maja continue-on-error. Bez tej kontroli nieudana zamiana
# dalaby klienta laczacego sie z publicznymi serwerami RustDesk.
VERIFY = """      - name: Kontrola adresu i klucza serwera
        shell: bash
        env:
          SERVER_DOMAIN: ${{ env.server }}
          SERVER_KEY: ${{ env.key }}
        run: |
          f=./libs/hbb_common/src/config.rs
          grep -qF -- "$SERVER_DOMAIN" "$f" || { echo "BLAD: brak wlasnego serwera w config.rs"; exit 1; }
          grep -qF -- "$SERVER_KEY" "$f" || { echo "BLAD: brak wlasnego klucza w config.rs"; exit 1; }
          if grep -qF 'rs-ny.rustdesk.com' "$f"; then echo "BLAD: zostal publiczny serwer"; exit 1; fi
          echo OK

"""


# Autoupdate z wlasnego serwera. Bledna poprawka przerywa build, zamiast dac klienta bez aktualizacji.
def update_patch():
    return f"""      - name: Autoupdate z wlasnego serwera
        if: ${{{{ env.update_public_key != '' }}}}
        shell: bash
        run: |
          curl -sSfL -o allow_custom_update.py {OWN_RAW}.github/patches/allow_custom_update.py
          curl -sSfL -o patch_update.py {OWN_RAW}r12/patch_update.py
          PY=$(command -v python3 || command -v python)
          export PYTHONUTF8=1
          "$PY" allow_custom_update.py --rustdesk-root . --update-url "${{{{ env.downloadLink }}}}/api/version/latest" --ed25519-public-key "${{{{ env.update_public_key }}}}"
          "$PY" patch_update.py --base-url "${{{{ env.downloadLink }}}}"

"""


CONTACT = f"""      - name: Adres pomocy w oknie klienta
        if: ${{{{ env.r12_contact != '' }}}}
        shell: bash
        run: |
          curl -sSfL -o patch_contact.py {OWN_RAW}r12/patch_contact.py
          PY=$(command -v python3 || command -v python)
          PYTHONUTF8=1 "$PY" patch_contact.py "${{{{ env.r12_contact }}}}"

"""


VERIFY_UPDATE = """      - name: Kontrola autoupdate
        if: ${{ env.update_public_key != '' }}
        shell: bash
        run: |
          PY=$(command -v python3 || command -v python)
          PYTHONUTF8=1 "$PY" patch_update.py --base-url "${{ env.downloadLink }}" --check

"""


def release_job(needs):
    # always(): gdy GitHub nie da maszyny dla jednej wersji macOS, druga i tak trafia do wydania.
    return f"""
  wydanie:
    name: Wydanie
    needs: [{needs}]
    if: ${{{{ always() }}}}
    runs-on: ubuntu-latest
    timeout-minutes: 15
    permissions:
      contents: write
    concurrency:
      group: wydanie-klienta
      cancel-in-progress: false
    steps:
      - uses: actions/checkout@v7

      - name: Pobierz pliki z budowy
        uses: actions/download-artifact@v8
        with:
          pattern: klient-*
          path: pliki
          merge-multiple: true

      - name: Wydanie i podpis
        env:
          RDGEN_CONFIG: ${{{{ secrets.RDGEN_CONFIG }}}}
          RDGEN_SIGNING_KEY: ${{{{ secrets.RDGEN_SIGNING_KEY }}}}
          GH_TOKEN: ${{{{ github.token }}}}
          GH_REPO: ${{{{ github.repository }}}}
          VERSION: ${{{{ inputs.app_version || inputs.version }}}}
        run: |
          python3 -m venv "$RUNNER_TEMP/venv"
          "$RUNNER_TEMP/venv/bin/pip" install --quiet cryptography
          "$RUNNER_TEMP/venv/bin/python" r12/publish_release.py --version "$VERSION" --files pliki
"""


def common(text, platform, title):
    text = sub(text, r"^name: [^\n]*\nrun-name: [^\n]*\n", f"name: {title}\nrun-name: {title} ${{{{ inputs.version }}}}\n")
    text = sub(text, r"^      zip_url:\n.*?(?=^      app_version:)", "")
    text = sub(text, r"^jobs:\n", "permissions:\n  contents: read\n\njobs:\n")
    text = sub(text, job("setup"), "")
    text = sub(text, job("cleanup"), "")
    text = sub(text, r"^ +STATUS_URL: [^\n]*\n", "")
    text = sub(text, r"^      - uses: actions/download-artifact@v8\n        with:\n          name: encrypted-secrets-zip\n\n", "")
    text = sub(text, step("Load Secrets"), config_step(platform))
    text = sub(text, step("Finalize and Cleanup zip/json"), "")
    text = sub(text, step("send file to api server"), "")
    text = sub(text, step("Apply allow_custom_update patch"), update_patch() + CONTACT)
    if UPSTREAM_RAW not in text:
        sys.exit("BLAD: brak odwolan do poprawek rdgen")
    text = text.replace(UPSTREAM_RAW, OWN_RAW)
    text = text.replace("actions/download-artifact@master", "actions/download-artifact@v8")
    marker = "      - name: allow custom.txt\n"
    return sub(text, re.escape(marker), VERIFY + VERIFY_UPDATE + marker)


def windows(text):
    text = common(text, "windows", "R12 klient Windows")
    text = sub(text, step("Set rdgen value"), "", count=2)
    text = sub(text, r"^    needs: setup\n    uses: \./\.github/workflows/third-party-RustDeskTempTopMostWindow\.yml", "    uses: ./.github/workflows/r12-topmost.yml")
    text = sub(text, re.escape("needs: [build-RustDeskTempTopMostWindow, generate-bridge, setup]"), "needs: [build-RustDeskTempTopMostWindow, generate-bridge]")
    text = sub(text, r'Invoke-WebRequest -Uri \$\{\{ env\.iconlink_url \}\}[^\n]*-OutFile (?=\./res/iconx\.png)', 'Copy-Item "$env:RUNNER_TEMP/rdgen/icon.png" ')
    text = sub(text, r'Invoke-WebRequest -Uri \$\{\{ env\.logolink_url \}\}[^\n]*-OutFile (?=\./rustdesk/data)', 'Copy-Item "$env:RUNNER_TEMP/rdgen/logo.png" ')
    text = sub(text, r"repository: bryangerlach/rdgen\n          ref: master", "repository: ${{ github.repository }}\n          ref: ${{ github.sha }}")
    text = sub(text, step("send file to rdgen server"), """      - name: Sumy kontrolne
        shell: bash
        run: |
          cd ./SignOutput
          test -f "${{ env.filename }}.exe"
          rm -f rustdesk-latest.msi
          sha256sum "${{ env.filename }}".* | tee SHA256SUMS.txt >> "$GITHUB_STEP_SUMMARY"

      - name: Wynik
        uses: actions/upload-artifact@v7
        with:
          name: klient-windows-${{ inputs.version }}
          path: |
            ./SignOutput/${{ env.filename }}.exe
            ./SignOutput/${{ env.filename }}.msi
            ./SignOutput/SHA256SUMS.txt
          if-no-files-found: error
          retention-days: 14
""")
    return text.rstrip("\n") + "\n" + release_job("build-for-windows-flutter")


# Homebrew nie ma juz gotowych paczek dla Intela, wiec "brew install llvm" kompiluje LLVM godzinami.
# LLVM sluzy tu tylko jako libclang dla bindgen, a runner ma go juz w obrazie (llvm@N albo Xcode).
MACOS_LLVM = """          export HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK=1 HOMEBREW_NO_INSTALL_CLEANUP=1
          brew install create-dmg
          LIBCLANG=$(ls "$(brew --prefix)"/opt/llvm*/lib/libclang.dylib "$(xcode-select -p)"/Toolchains/XcodeDefault.xctoolchain/usr/lib/libclang.dylib 2>/dev/null | head -1)
          test -n "$LIBCLANG" || { echo "BLAD: brak libclang na runnerze"; exit 1; }
          echo "libclang: $LIBCLANG"
          echo "LIBCLANG_PATH=$(dirname "$LIBCLANG")" >> "$GITHUB_ENV"
"""


def macos(text):
    text = common(text, "macos", "R12 klient macOS")
    text = sub(text, r"^          brew install llvm create-dmg\n", MACOS_LLVM)
    text = sub(text, r"    env:\n(?=\n    steps:)", "")
    # GitHub od 29.12.2026 nie przydziela maszyn macos-26 (arm64): "capacity constraints".
    text = sub(text, r"os: macos-26,$", "os: macos-15,")
    text = sub(text, re.escape("needs: [generate-bridge, setup]"), "needs: [generate-bridge]")
    text = sub(text, r'curl -k -L (?:(?!curl).)*?iconlink_uuid \}\}" \\\n[^\n]*iconlink_uuid \}\}"\n', 'cp "$RUNNER_TEMP/rdgen/icon.png" ./res/icon.png\n')
    text = sub(text, r'curl -k -L (?:(?!curl).)*?logolink_uuid \}\}" \\\n.*?logolink_uuid \}\}"\n', 'cp "$RUNNER_TEMP/rdgen/logo.png" "$ASSETS_DIR/logo.png"\n')
    text = sub(text, step("send file to rdgen server"), """      - name: Sumy kontrolne
        shell: bash
        run: |
          cd "$GITHUB_WORKSPACE"
          shasum -a 256 "${{ env.filename }}-${{ matrix.job.arch }}.dmg" | tee "SHA256SUMS-${{ matrix.job.arch }}.txt" >> "$GITHUB_STEP_SUMMARY"

      - name: Wynik
        uses: actions/upload-artifact@v7
        with:
          name: klient-macos-${{ matrix.job.arch }}-${{ inputs.version }}
          path: |
            ${{ env.filename }}-${{ matrix.job.arch }}.dmg
            SHA256SUMS-${{ matrix.job.arch }}.txt
          if-no-files-found: error
          retention-days: 14
""")
    return text.rstrip("\n") + "\n" + release_job("build-for-macos")


def topmost(text):
    text = sub(text, r"^      - uses: actions/download-artifact@v8\n        with:\n          name: encrypted-secrets-zip\n\n", "")
    text = sub(text, step("Load Secrets"), config_step("windows").replace("inputs.version", "inputs.rustdesk-version"))
    text = sub(text, step("Finalize and Cleanup zip/json"), "")
    return sub(text, r'Invoke-WebRequest -Uri \$\{\{ env\.privacylink_url \}\}[^\n]*-OutFile (?=privacy\.png)', 'Copy-Item "$env:RUNNER_TEMP/rdgen/privacy.png" ')


FILES = {
    "r12-windows.yml": ("generator-windows.yml", windows),
    "r12-macos.yml": ("generator-macos.yml", macos),
    "r12-topmost.yml": ("third-party-RustDeskTempTopMostWindow.yml", topmost),
}
FORBIDDEN = ("bryangerlach/", "secrets.GENURL", "ZIP_PASSWORD", "get_png", "save_custom_client", "encrypted-secrets-zip", "env.token")


def main():
    check = "--check" in sys.argv[1:]
    stale = []
    for name, (src, transform) in FILES.items():
        text = HEADER.format(src=src) + transform((WF / src).read_text(encoding="utf-8"))
        left = [w for w in FORBIDDEN if w in text]
        if left:
            sys.exit(f"BLAD: w {name} zostalo: {', '.join(left)}")
        path = WF / name
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            stale.append(name)
            if not check:
                path.write_text(text, encoding="utf-8", newline="\n")
    print(("Do zmiany: " if check else "Zapisano: ") + (", ".join(stale) or "nic"))
    sys.exit(1 if check and stale else 0)


if __name__ == "__main__":
    main()
