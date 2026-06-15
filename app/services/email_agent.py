"""Detect and send emails requested in voice notes."""

from __future__ import annotations

import re
from typing import Any

from app.config import get_settings
from app.models.schemas import ExtractedNote
from app.services.crm import CrmStore
from app.services.gmail import GmailError, send_email
from app.services.ollama_client import OllamaError, ollama_generate_json_with_fallback

EMAIL_SYSTEM = """Parse an email send request from a financial advisor voice note.
Return JSON only:
{
  "send_email": true|false,
  "to_email": string|null,
  "to_name": string|null,
  "subject": string,
  "body": string
}

Rules:
- send_email=true when the note asks to email/send/mail someone.
- to_email: copy exactly if an address appears (fix spaces: "name@gmail.com" not "name @gmail.com").
- If the note schedules a meeting AND asks to email, the body should confirm meeting date/time/details.
- subject: infer a short professional subject if not stated.
- body: complete plain-text email ready to send (greeting, content, sign-off as Kapil).
"""

EMAIL_PROMPT = 'Note:\n"""{text}"""'


def is_email_request(text: str) -> bool:
    lower = text.lower()
    phrases = (
        "send email",
        "send an email",
        "send a email",
        "email to",
        "email him",
        "email her",
        "email them",
        "email the",
        "mail to",
        "mail him",
        "mail her",
        "send mail",
        "by email",
        "via email",
        "over email",
        "also send",
    )
    if any(p in lower for p in phrases):
        return True
    return bool(re.search(r"\bemail\s+\w", lower)) or bool(re.search(r"\S+@\S+\.\S+", text))


def _valid_email(addr: str | None) -> str | None:
    if not addr:
        return None
    addr = addr.strip().lower()
    if "@" not in addr:
        return None
    local, domain = addr.rsplit("@", 1)
    local = re.sub(r"\s+", "", local)
    domain = domain.strip()
    if local and domain and "." in domain and re.match(r"^[\w.+-]+@[\w.-]+\.\w+$", f"{local}@{domain}"):
        return f"{local}@{domain}"
    return None


def extract_email_from_note(text: str) -> str | None:
    """Find an email in note text; fixes dictation spaces like 'Key to tech consulting@gmail.com'."""
    prompted = re.search(
        r"(?:email to|send(?: an)? email to|mail to)\s+(.+?@([\w.-]+\.\w+))",
        text,
        flags=re.IGNORECASE,
    )
    if prompted:
        email = _valid_email(prompted.group(1))
        if email:
            return email

    spaced = re.search(r"([\w][\w\s]{1,80})@([\w.-]+\.\w+)", text)
    if spaced:
        email = _valid_email(f"{spaced.group(1)}@{spaced.group(2)}")
        if email:
            return email

    for match in re.finditer(r"[\w.+-]+@[\w.-]+\.\w+", text):
        email = _valid_email(match.group(0))
        if email:
            return email
    return None


def find_client_email(crm: CrmStore, name: str | None) -> str | None:
    if not name or not name.strip():
        return None
    key = name.strip().lower()
    clients = crm.load().get("clients", [])
    for client in clients:
        if client.get("name", "").strip().lower() == key:
            return _valid_email(client.get("email"))
    for client in clients:
        cname = client.get("name", "").strip().lower()
        if key in cname or cname in key:
            return _valid_email(client.get("email"))
    return None


def _resolve_recipient(
    parsed: dict[str, Any],
    extracted: ExtractedNote,
    crm: CrmStore,
    raw_text: str,
) -> tuple[str | None, str]:
    """Return (email, display_name)."""
    from_note = extract_email_from_note(raw_text)
    if from_note:
        name = parsed.get("to_name") or extracted.client_name or from_note.split("@")[0]
        return from_note, str(name)

    for candidate in (
        parsed.get("to_email"),
        extracted.client_email,
    ):
        email = _valid_email(candidate if isinstance(candidate, str) else None)
        if email:
            name = (
                parsed.get("to_name")
                or extracted.client_name
                or email.split("@")[0]
            )
            return email, str(name)

    for name in (parsed.get("to_name"), extracted.client_name):
        if not name:
            continue
        email = find_client_email(crm, str(name))
        if email:
            return email, str(name)

    return None, str(parsed.get("to_name") or extracted.client_name or "client")


async def _parse_email(text: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        data, _model = await ollama_generate_json_with_fallback(
            EMAIL_PROMPT.format(text=text),
            model=settings.ollama_model_extract,
            fallback_model=settings.ollama_model_fallback,
            system=EMAIL_SYSTEM,
            num_predict=768,
        )
        return data
    except (OllamaError, ValueError):
        return {
            "send_email": True,
            "to_email": None,
            "to_name": None,
            "subject": "Follow-up",
            "body": text,
        }


async def handle_email_from_note(
    text: str,
    crm: CrmStore,
    extracted: ExtractedNote,
) -> tuple[str, dict[str, Any]]:
    """
    Send email if the note requests it.
    Returns (message_suffix, email_updates dict).
    """
    updates: dict[str, Any] = {"email_sent": False}

    parsed = await _parse_email(text)
    if not parsed.get("send_email") and not is_email_request(text):
        return "", updates

    to_addr, display_name = _resolve_recipient(parsed, extracted, crm, text)
    if not to_addr:
        hint = extract_email_from_note(text)
        if hint:
            to_addr = hint
        else:
            return (
                f" Email not sent — could not parse a valid address "
                f"(you said something like '...@gmail.com' — try speaking the address without spaces). "
                "Add the email in CRM or re-type it in the note.",
                updates,
            )

    subject = (parsed.get("subject") or "Follow-up").strip()
    body = (parsed.get("body") or extracted.summary or text).strip()
    if not subject or not body:
        return " Email not sent — could not draft subject or body.", updates

    try:
        message_id = send_email(to_addr, subject, body)
    except GmailError as exc:
        return f" Email not sent: {exc}", updates

    updates.update(
        {
            "email_sent": True,
            "email_to": to_addr,
            "email_subject": subject,
            "email_message_id": message_id,
        }
    )
    return f" Email sent to {display_name} ({to_addr}). Check Gmail Sent folder.", updates
