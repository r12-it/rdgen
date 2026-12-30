# Klient RustDesk budowany we własnym forku

GitHub buduje klienta Windows i macOS. Nie ma serwera rdgen ani publicznego adresu: konfiguracja jest w sekretach repozytorium, a wynik w artefaktach.

## Sekrety (Settings, Secrets and variables, Actions)

| Nazwa | Treść |
|---|---|
| `RDGEN_CONFIG` | JSON z formularza rdgen. Wymagane: `serverIP`, `key`, `exename`, `appname` |
| `RDGEN_ICON` | opcjonalnie: ikona PNG jako data URL, do 48 KB |
| `RDGEN_LOGO` | opcjonalnie: logo PNG jako data URL, do 48 KB |
| `RDGEN_SIGNING_KEY` | klucz prywatny autoupdate. Widzi go tylko zadanie „Wydanie”. Bez niego wydanie nie ma autoupdate |

Repozytorium jest publiczne. Pliki może pobrać każdy, więc nie wbudowuj w klienta stałego hasła.

Pole `"r12_contact":"adres@domena"` w `RDGEN_CONFIG` pokazuje adres pomocy na ekranie głównym i w karcie „O programie”.

## Budowa

1. IT Panel, **Generuj**, albo Actions, **R12 klient Windows** / **R12 klient macOS**, **Run workflow**, wersja np. `1.5.5`.
2. Gotowe pliki są w [wydaniach](../../../releases), po jednym wydaniu na wersję.
3. Sprawdź klienta na jednym komputerze, potem zrób deploy strony. Deploy sam pobiera najnowsze wydanie.

## Autoupdate z własnego serwera

Klient sprawdza raz dziennie plik na Twoim serwerze HTTPS. Gdy wersja jest nowsza i podpis się zgadza, zainstalowany klient Windows aktualizuje się sam, jeśli nikt nie jest połączony. Klient ufa tylko Twojemu kluczowi, nie kluczowi RustDesk. Na macOS aktualizacja w tle nie działa dla klienta z własną nazwą, zostaje karta z przyciskiem.

**Raz:** `python r12/release.py keygen` w Windows. Klucz prywatny zapisz w Vaultwarden. Do `RDGEN_CONFIG` dodaj:

```json
"update_public_key":"KLUCZ_PUBLICZNY","downloadLink":"https://NAZWA_SERWERA","overrideManual":"allow-auto-update=Y"
```

Adresu i klucza nie można zmienić u klientów, które już je mają. Utrata klucza oznacza ręczną wymianę klientów.

**Każde wydanie:** workflow podpisuje dane autoupdate i dodaje je do wydania. Klienty dostają nową wersję dopiero po deploy strony.

Wstrzymanie wydania: usuń wydanie w forku i zrób deploy strony jeszcze raz. Klienty już zaktualizowane nie wrócą do starszej wersji.

Kolejny build tej samej wersji RustDesk: pole `app_version` np. `1.5.5+1`. Numer tylko od 1 do 9, bo klient liczy `1.5.5+10` tak samo jak `1.5.6`.

## Aktualizacja forka

1. **Sync fork** na GitHub.
2. `python3 r12/make_workflows.py --check`, potem bez `--check`. Skrypt przerwie, jeśli autor rdgen zmienił miejsce, które podmieniamy.
3. Przejrzyj różnice i zatwierdź. Poprawki kodu RustDesk pochodzą z tego forka z tego samego commita, nie z repozytorium autora rdgen.

Plików `r12-*.yml` nie edytuj ręcznie.
