"""Shared Google OAuth helpers for Sheets, Calendar, and Gmail."""

from __future__ import annotations

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from app.config import get_settings

# All Google permissions the app requests — add new APIs here, then re-run setup_google_oauth.py
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/calendar",
    "https://www.googleapis.com/auth/gmail.send",  # send email as you (not read inbox)
    "https://www.googleapis.com/auth/contacts",  # Phase 2
]


def get_credentials() -> Credentials:
    settings = get_settings()
    creds: Credentials | None = None

    if settings.token_path.exists():
        creds = Credentials.from_authorized_user_file(str(settings.token_path), SCOPES)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        settings.token_path.write_text(creds.to_json(), encoding="utf-8")
        return creds

    if creds and creds.valid:
        return creds

    if not settings.credentials_path.exists():
        raise FileNotFoundError(
            f"Google credentials not found at {settings.credentials_path}. "
            "Download OAuth client JSON from Google Cloud Console."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(settings.credentials_path), SCOPES)
    creds = flow.run_local_server(port=0)
    settings.token_path.parent.mkdir(parents=True, exist_ok=True)
    settings.token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds


def get_sheets_service():
    return build("sheets", "v4", credentials=get_credentials())


def get_calendar_service():
    return build("calendar", "v3", credentials=get_credentials())


def get_gmail_service():
    return build("gmail", "v1", credentials=get_credentials())


def get_people_service():
    return build("people", "v1", credentials=get_credentials(), static_discovery=False)


def google_available() -> bool:
    settings = get_settings()
    return settings.credentials_path.exists()
