#!/usr/bin/env python3
"""
Rental Cleaning Scheduler
-------------------------
Reads iCal feeds (Airbnb, Matevolno, …) and creates Google Calendar events
for the cleaner on every checkout day.

Required environment variables (see .env.example):
  ICAL_URLS            - comma-separated list of iCal URLs
  GOOGLE_CALENDAR_ID   - target Google Calendar ID
  CLEANER_EMAIL        - cleaner's email (invited to each event)
  GOOGLE_CREDENTIALS_JSON - service-account JSON (as a string)
"""

import json
import os
import sys
from datetime import date, datetime

import requests
from google.oauth2 import service_account
from googleapiclient.discovery import build
from icalendar import Calendar

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ICAL_URLS = [u.strip() for u in os.environ.get("ICAL_URLS", "").split(",") if u.strip()]
GOOGLE_CALENDAR_ID = os.environ.get("GOOGLE_CALENDAR_ID", "")
CLEANER_EMAIL = os.environ.get("CLEANER_EMAIL", "")
GOOGLE_CREDENTIALS_JSON = os.environ.get("GOOGLE_CREDENTIALS_JSON", "")

# Cleaning event label (Czech)
EVENT_TITLE = "Úklid apartmánu"
EVENT_DESCRIPTION = "Úklid po odjezdu hostů. Generováno automaticky."

# ---------------------------------------------------------------------------
# iCal helpers
# ---------------------------------------------------------------------------

def fetch_checkout_dates(ical_url: str) -> set[date]:
    """Return set of checkout dates from a single iCal feed."""
    response = requests.get(ical_url, timeout=30)
    response.raise_for_status()

    cal = Calendar.from_ical(response.text)
    checkouts: set[date] = set()

    for component in cal.walk():
        if component.name != "VEVENT":
            continue

        dtend = component.get("DTEND")
        if dtend is None:
            continue

        val = dtend.dt
        # Normalize datetime → date
        if isinstance(val, datetime):
            val = val.date()

        # Only future / today dates
        if val >= date.today():
            checkouts.add(val)

    return checkouts


def collect_all_checkout_dates() -> set[date]:
    """Merge checkout dates from every configured iCal feed."""
    all_dates: set[date] = set()
    for url in ICAL_URLS:
        label = url[:60] + "…" if len(url) > 60 else url
        try:
            dates = fetch_checkout_dates(url)
            print(f"  ✓ {label}  →  {len(dates)} checkout date(s)")
            all_dates.update(dates)
        except Exception as exc:
            print(f"  ✗ {label}  →  ERROR: {exc}", file=sys.stderr)
    return all_dates


# ---------------------------------------------------------------------------
# Google Calendar helpers
# ---------------------------------------------------------------------------

def build_google_service():
    """Return an authenticated Google Calendar service."""
    creds_info = json.loads(GOOGLE_CREDENTIALS_JSON)
    creds = service_account.Credentials.from_service_account_info(
        creds_info,
        scopes=["https://www.googleapis.com/auth/calendar"],
    )
    return build("calendar", "v3", credentials=creds)


def get_existing_cleaning_dates(service, calendar_id: str) -> set[str]:
    """Return ISO date strings of already-scheduled cleaning events."""
    now_utc = datetime.utcnow().isoformat() + "Z"
    existing: set[str] = set()
    page_token = None

    while True:
        result = (
            service.events()
            .list(
                calendarId=calendar_id,
                timeMin=now_utc,
                maxResults=250,
                singleEvents=True,
                orderBy="startTime",
                q=EVENT_TITLE,
                pageToken=page_token,
            )
            .execute()
        )
        for event in result.get("items", []):
            start = event["start"].get("date") or event["start"].get("dateTime", "")[:10]
            if start:
                existing.add(start)
        page_token = result.get("nextPageToken")
        if not page_token:
            break

    return existing


def create_cleaning_event(service, calendar_id: str, clean_date: date) -> str:
    """Insert a cleaning event and return its HTML link."""
    date_str = clean_date.isoformat()
    attendees = [{"email": CLEANER_EMAIL}] if CLEANER_EMAIL else []

    body = {
        "summary": EVENT_TITLE,
        "description": EVENT_DESCRIPTION,
        "start": {"date": date_str, "timeZone": "Europe/Prague"},
        "end":   {"date": date_str, "timeZone": "Europe/Prague"},
        "attendees": attendees,
        "reminders": {
            "useDefault": False,
            "overrides": [
                {"method": "email",  "minutes": 24 * 60},   # den předem
                {"method": "popup",  "minutes": 60},         # hodinu předem
            ],
        },
    }

    event = (
        service.events()
        .insert(calendarId=calendar_id, body=body, sendNotifications=True)
        .execute()
    )
    return event.get("htmlLink", "")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def validate_config():
    missing = []
    if not ICAL_URLS:
        missing.append("ICAL_URLS")
    if not GOOGLE_CALENDAR_ID:
        missing.append("GOOGLE_CALENDAR_ID")
    if not GOOGLE_CREDENTIALS_JSON:
        missing.append("GOOGLE_CREDENTIALS_JSON")
    if missing:
        print(f"ERROR: Missing required environment variables: {', '.join(missing)}", file=sys.stderr)
        sys.exit(1)


def main():
    validate_config()

    print("=== Rental Cleaning Scheduler ===")
    print(f"Date: {date.today()}")
    print()

    # 1. Collect checkout dates
    print("Fetching iCal feeds…")
    checkout_dates = collect_all_checkout_dates()
    print(f"Total unique checkout dates: {len(checkout_dates)}\n")

    if not checkout_dates:
        print("No upcoming checkouts found. Nothing to do.")
        return

    # 2. Connect to Google Calendar
    print("Connecting to Google Calendar…")
    service = build_google_service()
    existing = get_existing_cleaning_dates(service, GOOGLE_CALENDAR_ID)
    print(f"Existing cleaning events already in calendar: {len(existing)}\n")

    # 3. Create missing events
    created = 0
    for d in sorted(checkout_dates):
        if d.isoformat() in existing:
            print(f"  SKIP  {d}  (event already exists)")
        else:
            link = create_cleaning_event(service, GOOGLE_CALENDAR_ID, d)
            print(f"  CREATED  {d}  →  {link}")
            created += 1

    print(f"\nDone. Created {created} new cleaning event(s).")


if __name__ == "__main__":
    main()
