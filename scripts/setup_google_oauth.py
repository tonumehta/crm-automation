#!/usr/bin/env python3
"""One-time Google OAuth setup — opens browser and saves credentials/token.json."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings


def main() -> None:
    settings = get_settings()
    creds_path = settings.credentials_path

    print("CRM Automation — Google OAuth setup\n")
    if not creds_path.exists():
        print(f"Missing: {creds_path}\n")
        print("Steps:")
        print("  1. Go to https://console.cloud.google.com/")
        print("  2. Create a project (or pick existing)")
        print("  3. Enable APIs: Google Calendar + Sheets + Gmail + **People API** (Contacts)")
        print("  4. APIs & Services → OAuth consent screen → configure (External is fine for personal use)")
        print("  5. Credentials → Create Credentials → OAuth client ID → Desktop app")
        print("  6. Download JSON → save as:")
        print(f"     {creds_path}")
        print("\nThen run this script again.")
        sys.exit(1)

    print(f"Found {creds_path}")
    settings = get_settings()
    print(f"Sender email configured: {settings.google_sender_email}")
    print("Sign in with THIS Gmail account when the browser opens.")
    print("Opening browser to sign in…\n")

    from app.services.google_auth import get_credentials

    get_credentials()
    print(f"Done. Token saved to {settings.token_path}")
    print("Scopes granted: Sheets, Calendar, Gmail (send), Contacts.")
    print("Enable People API: https://console.cloud.google.com/apis/library/people.googleapis.com")
    print("Google Calendar, Sheets, Gmail, and Contacts sync are now available.")


if __name__ == "__main__":
    main()
