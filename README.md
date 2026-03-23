# Rental Cleaning Scheduler

Automaticky načítá rezervace z iCal kalendářů (Airbnb, Matevolno, …) a vytváří události **Úklid apartmánu** v Google Kalendáři na každý den odjezdu hostů. Uklízečka je pozvána na každou událost a dostane e-mailové upozornění.

Spouštěno každý den automaticky přes **GitHub Actions** – nepotřebuje žádný vlastní server.

---

## Jak to funguje

```
iCal Airbnb ──┐
              ├─► Python script ──► Google Kalendář ──► Pozvánka uklízečce
iCal Matevolno┘
```

1. Script stáhne iCal z každého zdroje.
2. Najde všechna budoucí data odjezdu (DTEND v kalendáři = den úklidu).
3. Pokud v Google Kalendáři ještě neexistuje událost „Úklid apartmánu" na daný den, vytvoří ji.
4. Uklízečka dostane e-mail s pozvánkou + připomínku den předem.

---

## Nastavení (jednorázové)

### 1. Google Cloud – Service Account

1. Jdi na [console.cloud.google.com](https://console.cloud.google.com) a vytvoř nový projekt (např. `rental-scheduler`).
2. V menu **APIs & Services → Library** vyhledej **Google Calendar API** a povol ho.
3. V menu **APIs & Services → Credentials** klikni **Create Credentials → Service account**.
   - Jméno: `rental-scheduler`
   - Pokračuj, roli není třeba přidávat.
4. Po vytvoření klikni na service account → záložka **Keys → Add Key → JSON**.
5. Stáhne se soubor `*.json` – jeho **celý obsah** budeš potřebovat.

### 2. Google Kalendář – sdílení s Service Accountem

1. Otevři [Google Calendar](https://calendar.google.com) a vytvoř nový kalendář (např. „Úklid apartmánu").
2. V nastavení kalendáře → **Sdílet s konkrétními osobami** → přidej e-mail service accountu (vypadá jako `rental-scheduler@projekt.iam.gserviceaccount.com`) s právy **Provádět změny v událostech**.
3. V nastavení kalendáře najdi **Calendar ID** (formát `abc123@group.calendar.google.com`).
4. Volitelně: sdílej kalendář i s uklízečkou, ať ho vidí v svém Google Kalendáři.

### 3. GitHub Secrets

V repozitáři jdi na **Settings → Secrets and variables → Actions → New repository secret** a přidej:

| Secret | Hodnota |
|---|---|
| `ICAL_URLS` | Obě iCal URL oddělené čárkou |
| `GOOGLE_CALENDAR_ID` | Calendar ID z kroku 2 |
| `CLEANER_EMAIL` | E-mail uklízečky |
| `GOOGLE_CREDENTIALS_JSON` | Celý obsah JSON souboru ze Service Accountu (jako jeden řádek) |

> **Tip pro GOOGLE_CREDENTIALS_JSON:** Obsah JSON souboru zkopíruj celý – včetně `{` a `}`.

---

## Spuštění

### Automaticky
GitHub Actions spouští script každý den v **7:00 SEČ**. Najdeš ho v záložce **Actions** v repozitáři.

### Ručně
V záložce **Actions → Sync Cleaning Calendar → Run workflow**.

### Lokálně (pro testování)
```bash
# Zkopíruj .env.example do .env a vyplň hodnoty
cp .env.example .env

pip install -r requirements.txt

# Načti proměnné z .env a spusť
export $(grep -v '^#' .env | xargs)
python sync_calendar.py
```

---

## Příklad výstupu

```
=== Rental Cleaning Scheduler ===
Date: 2026-03-23

Fetching iCal feeds…
  ✓ https://www.airbnb.cz/calendar/ical/…  →  3 checkout date(s)
  ✓ https://ical.matevolno.cz/…            →  2 checkout date(s)
Total unique checkout dates: 4

Connecting to Google Calendar…
Existing cleaning events already in calendar: 1

  SKIP     2026-03-28  (event already exists)
  CREATED  2026-04-05  →  https://calendar.google.com/…
  CREATED  2026-04-12  →  https://calendar.google.com/…
  CREATED  2026-04-19  →  https://calendar.google.com/…

Done. Created 3 new cleaning event(s).
```
