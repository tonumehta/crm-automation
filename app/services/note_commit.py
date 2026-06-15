"""Shared note preview + commit (CRM, calendar, email, contacts)."""

from __future__ import annotations

from typing import Any

from app.config import get_settings
from app.models.schemas import ExtractedNote, NoteResponse
from app.services.calendar import CalendarService
from app.services.crm import CrmStore
from app.services.email_agent import handle_email_from_note, is_email_request
from app.services.google_contacts import ContactsError, contacts_configured, sync_client
from app.services.intent_router import is_schedule_request
from app.services.gmail import gmail_configured
from app.services.renewals import ensure_renewal_tasks, renewal_alerts


async def preview_note(text: str, extracted: ExtractedNote) -> dict[str, Any]:
    settings = get_settings()
    will_email = is_email_request(text) and gmail_configured()
    will_calendar = is_schedule_request(text) and CalendarService.is_configured()
    will_contacts = (
        settings.sync_google_contacts_on_save
        and contacts_configured()
        and bool(extracted.client_name)
        and bool(extracted.client_email or extracted.client_phone)
    )

    return {
        "extracted": extracted.model_dump(),
        "planned_actions": {
            "save_to_crm": True,
            "create_tasks": extracted.action_items,
            "schedule_calendar": will_calendar,
            "send_email": will_email,
            "sync_google_contacts": will_contacts,
        },
        "summary_lines": _preview_summary(extracted, will_calendar, will_email, will_contacts),
    }


def _preview_summary(
    extracted: ExtractedNote,
    will_calendar: bool,
    will_email: bool,
    will_contacts: bool,
) -> list[str]:
    lines = []
    if extracted.client_name:
        lines.append(f"Client: **{extracted.client_name}** → pipeline / master sheet")
    else:
        lines.append("No client name detected — interaction saved without client link")
    if extracted.action_items:
        lines.append(f"Tasks: {len(extracted.action_items)} action item(s)")
    if extracted.policy_refs:
        lines.append(f"Policies: {', '.join(extracted.policy_refs)}")
    if will_calendar:
        lines.append("Calendar: will book / run schedule command")
    if will_email:
        lines.append("Email: will send via Gmail")
    if will_contacts:
        lines.append("Google Contacts: will sync client card")
    return lines


async def commit_note(
    text: str,
    extracted: ExtractedNote,
    *,
    sync_contacts: bool | None = None,
) -> NoteResponse:
    settings = get_settings()
    crm = CrmStore()
    updates = crm.apply_note(extracted, text)

    client = extracted.client_name or "client"
    msg = f"Saved note for {client}. "
    if updates.get("tasks_added"):
        msg += f"Created {len(updates['tasks_added'])} task(s). "

    renewal_created = ensure_renewal_tasks(crm)
    if renewal_created:
        updates["renewal_tasks_created"] = renewal_created
        msg += f"Added {len(renewal_created)} renewal reminder task(s). "

    if is_schedule_request(text):
        if CalendarService.is_configured():
            try:
                calendar_msg, cal_events = await CalendarService().handle(text)
                msg += calendar_msg
                updates["calendar_action"] = calendar_msg.strip()
                updates["calendar_events"] = len(cal_events)
            except Exception as exc:
                msg += f" CRM saved but Google Calendar failed: {exc}"
                updates["calendar_action"] = f"Failed: {exc}"
        else:
            msg += " Meeting saved in CRM only — connect Google Calendar to auto-book."
            updates["calendar_action"] = "Not connected"

    if is_email_request(text):
        if gmail_configured():
            try:
                email_msg, email_updates = await handle_email_from_note(text, crm, extracted)
                msg += email_msg
                updates.update(email_updates)
            except Exception as exc:
                msg += f" CRM saved but email failed: {exc}"
        else:
            msg += " Email saved in CRM only — connect Gmail to auto-send."

    do_sync = (
        sync_contacts if sync_contacts is not None else settings.sync_google_contacts_on_save
    )
    if do_sync and contacts_configured() and updates.get("client_id"):
        try:
            data = crm.load()
            client_row = next(
                (c for c in data["clients"] if c["id"] == updates["client_id"]),
                None,
            )
            if client_row and client_row.get("name"):
                resource = sync_client(client_row)
                client_row["google_contact_id"] = resource
                crm.save(data)
                updates["google_contact_synced"] = True
                updates["google_contact_id"] = resource
                msg += " Synced to Google Contacts."
        except ContactsError as exc:
            msg += f" Google Contacts sync skipped: {exc}"
            updates["google_contact_synced"] = False
        except Exception as exc:
            msg += f" Google Contacts sync failed: {exc}"
            updates["google_contact_synced"] = False

    return NoteResponse(
        intent="note",
        extracted=extracted,
        updates=updates,
        message=msg,
    )


def dashboard_renewals(crm: CrmStore) -> list[dict[str, Any]]:
    data = crm.load()
    return renewal_alerts(data.get("policies", []))
