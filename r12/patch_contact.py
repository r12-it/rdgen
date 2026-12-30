"""Dodaje adres pomocy do okna klienta. Uruchamiac w zrodlach RustDesk.

  python3 patch_contact.py pomoc@example.com

Miejsca: ekran glowny pod opisem "Twoj pulpit" i karta "O programie". Klikniecie otwiera poczte.
Nietrafione miejsce przerywa build.
"""
import re
import sys
from pathlib import Path

HOME = Path("flutter/lib/desktop/pages/desktop_home_page.dart")
ABOUT = Path("flutter/lib/desktop/pages/desktop_setting_page.dart")
HOME_ANCHOR = """              translate("desk_tip"),
              overflow: TextOverflow.clip,
              style: Theme.of(context).textTheme.bodySmall,
            ),
"""
ABOUT_ANCHOR = """              InkWell(
                  onTap: () {
                    launchUrlString('https://rustdesk.com/privacy.html');
"""


def insert(path, anchor, new, before=False):
    text = path.read_text(encoding="utf-8")
    if text.count(anchor) != 1:
        sys.exit(f"BLAD: zmienil sie kod w {path}")
    path.write_text(text.replace(anchor, new + anchor if before else anchor + new), encoding="utf-8", newline="\n")


def main():
    mail = sys.argv[1] if len(sys.argv) == 2 else ""
    if not re.fullmatch(r"[A-Za-z0-9._-]+@[A-Za-z0-9.-]+", mail):
        sys.exit("BLAD: podaj jeden adres e-mail")
    insert(HOME, HOME_ANCHOR, f"""          if (!isOutgoingOnly)
            InkWell(
              onTap: () => launchUrl(Uri.parse('mailto:{mail}')),
              child: Text(
                '${{translate('Help')}}: {mail}',
                style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    decoration: TextDecoration.underline),
              ),
            ).marginOnly(top: 6),
""")
    insert(ABOUT, ABOUT_ANCHOR, f"""              InkWell(
                  onTap: () => launchUrl(Uri.parse('mailto:{mail}')),
                  child: const Text(
                    '{mail}',
                    style: linkStyle,
                  ).marginSymmetric(vertical: 4.0)),
""", before=True)
    print("OK: kontakt dodany")


if __name__ == "__main__":
    main()
