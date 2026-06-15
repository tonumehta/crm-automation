"""Google Contacts sync for CRM clients (People API)."""

from __future__ import annotations

from typing import Any

from app.services.google_auth import get_credentials, google_available


class ContactsError(Exception):
    pass


def contacts_configured() -> bool:
    return google_available()


def _people_service():
    from googleapiclient.discovery import build

    return build("people", "v1", credentials=get_credentials(), static_discovery=False)


def _find_existing(resource_name_hint: str | None, email: str | None, name: str | None) -> str | None:
    service = _people_service()
    if resource_name_hint:
        return resource_name_hint

    if email:
        try:
            resp = service.people().searchContacts(
                query=email,
                readMask="names,emailAddresses",
                pageSize=5,
            ).execute()
            for r in resp.get("results", []):
                person = r.get("person", {})
                if person.get("resourceName"):
                    return person["resourceName"]
        except Exception:
            pass

    if name:
        try:
            resp = service.people().searchContacts(
                query=name,
                readMask="names,emailAddresses",
                pageSize=5,
            ).execute()
            for r in resp.get("results", []):
                person = r.get("person", {})
                if person.get("resourceName"):
                    return person["resourceName"]
        except Exception:
            pass
    return None


def _build_contact_body(client: dict[str, Any]) -> dict[str, Any]:
    name = (client.get("name") or "Client").strip()
    parts = name.split(None, 1)
    given = parts[0]
    family = parts[1] if len(parts) > 1 else ""

    body: dict[str, Any] = {
        "names": [{"givenName": given, "familyName": family, "displayName": name}],
    }
    if client.get("email"):
        body["emailAddresses"] = [{"value": client["email"]}]
    if client.get("phone"):
        body["phoneNumbers"] = [{"value": client["phone"]}]
    notes_bits = []
    if client.get("notes"):
        notes_bits.append(str(client["notes"])[:500])
    products = client.get("products") or []
    if products:
        notes_bits.append("Products: " + ", ".join(products))
    if client.get("premium_or_aum"):
        notes_bits.append(f"AUM/Premium: {client['premium_or_aum']}")
    if client.get("pipeline_stage"):
        notes_bits.append(f"Pipeline: {client['pipeline_stage']}")
    if notes_bits:
        body["biographies"] = [{"value": "\n".join(notes_bits)}]
    if client.get("type") and client["type"] != "Unknown":
        body["organizations"] = [{"name": "CRM Automation Client", "title": client["type"]}]
    return body


def sync_client(client: dict[str, Any]) -> str:
    """Create or update a Google Contact. Returns resourceName."""
    if not contacts_configured():
        raise ContactsError(
            "Google Contacts not configured. Run python scripts/setup_google_oauth.py "
            "and enable People API in Google Cloud."
        )
    if not client.get("name"):
        raise ContactsError("Client name required for contact sync.")

    service = _people_service()
    existing = _find_existing(
        client.get("google_contact_id"),
        client.get("email") or None,
        client.get("name"),
    )
    body = _build_contact_body(client)

    if existing:
        person = service.people().get(
            resourceName=existing,
            personFields="names,emailAddresses,phoneNumbers,biographies,organizations",
        ).execute()
        etag = person.get("etag")
        update_body = {**body, "etag": etag}
        updated = service.people().updateContact(
            resourceName=existing,
            updatePersonFields="names,emailAddresses,phoneNumbers,biographies,organizations",
            body=update_body,
        ).execute()
        return updated.get("resourceName", existing)

    created = service.people().createContact(body=body).execute()
    resource = created.get("resourceName", "")
    if not resource:
        raise ContactsError("Contact created but no resourceName returned.")
    return resource


def sync_all_clients(clients: list[dict[str, Any]]) -> dict[str, Any]:
    synced, failed = 0, []
    for client in clients:
        if not client.get("name"):
            continue
        try:
            sync_client(client)
            synced += 1
        except Exception as exc:
            failed.append({"name": client.get("name"), "error": str(exc)})
    return {"synced": synced, "failed": failed, "total": len(clients)}
