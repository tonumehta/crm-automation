"""Send email via Gmail API (uses your Google account)."""

from __future__ import annotations

import base64
from email.mime.text import MIMEText

from app.config import get_settings
from app.services.google_auth import get_gmail_service, google_available


class GmailError(Exception):
    pass


def gmail_configured() -> bool:
    return google_available()


def send_email(to: str, subject: str, body: str, *, sender: str | None = None) -> str:
    """Send a plain-text email. Returns Gmail message id."""
    if not gmail_configured():
        raise GmailError(
            "Gmail not configured. Add credentials/oauth_client.json and run "
            "python scripts/setup_google_oauth.py"
        )

    settings = get_settings()
    from_addr = sender or settings.google_sender_email

    message = MIMEText(body)
    message["to"] = to
    message["subject"] = subject
    if from_addr:
        message["from"] = from_addr

    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
    service = get_gmail_service()
    sent = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    return sent.get("id", "")
