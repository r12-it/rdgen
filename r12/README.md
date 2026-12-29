# Klient RustDesk budowany we własnym forku

GitHub buduje klienta Windows i macOS. Nie ma serwera rdgen ani publicznego adresu: konfiguracja jest w sekretach repozytorium, a wynik w artefaktach.

## Sekrety (Settings, Secrets and variables, Actions)

| Nazwa | Treść |
|---|---|
| `RDGEN_CONFIG` | JSON z formularza rdgen. Wymagane: `serverIP`, `key`, `exename`, `appname` |
| `RDGEN_ICON` | opcjonalnie: ikona PNG jako data URL, do 48 KB |
| `RDGEN_LOGO` | opcjonalnie: logo PNG jako data URL, do 48 KB |

Repozytorium jest publiczne. Artefakty może pobrać każdy zalogowany użytkownik GitHub, więc nie wbudowuj w klienta stałego hasła.

## Budowa

1. Actions, **R12 klient Windows** albo **R12 klient macOS**, **Run workflow**, wersja np. `1.5.5`.
2. Po zakończeniu pobierz artefakt i porównaj sumę z plikiem `SHA256SUMS`.

## Aktualizacja forka

1. **Sync fork** na GitHub.
2. `python3 r12/make_workflows.py --check`, potem bez `--check`. Skrypt przerwie, jeśli autor rdgen zmienił miejsce, które podmieniamy.
3. Przejrzyj różnice i zatwierdź. Poprawki kodu RustDesk pochodzą z tego forka z tego samego commita, nie z repozytorium autora rdgen.

Plików `r12-*.yml` nie edytuj ręcznie.
