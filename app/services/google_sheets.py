"""Google Sheets CRM backend."""

from __future__ import annotations

from typing import Any

from app.config import get_settings
from app.services.google_auth import get_sheets_service

SHEET_TABS = {
    "clients": "Clients",
    "interactions": "Interactions",
    "tasks": "Tasks",
    "policies": "Policies",
}

CLIENT_HEADERS = [
    "id", "name", "phone", "email", "type", "segment", "products", "policy_refs",
    "premium_or_aum", "next_follow_up", "status", "pipeline_stage", "lead_source",
    "google_contact_id", "notes", "last_updated",
]
INTERACTION_HEADERS = [
    "id", "date", "client_id", "client_name", "type", "summary",
    "action_items", "raw_text", "created_at",
]
TASK_HEADERS = [
    "id", "due_date", "client_id", "client_name", "task", "priority", "done",
    "completed_at", "created_at",
]
POLICY_HEADERS = [
    "id", "client_id", "client_name", "policy_number", "product_type", "carrier",
    "premium", "renewal_date", "status", "last_updated",
]


class GoogleSheetsCrm:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.service = get_sheets_service()
        self.sheet_id = self.settings.google_sheet_id
        self._known_tabs: set[str] | None = None

    def _list_tabs(self) -> set[str]:
        if self._known_tabs is None:
            meta = (
                self.service.spreadsheets()
                .get(spreadsheetId=self.sheet_id, fields="sheets.properties.title")
                .execute()
            )
            self._known_tabs = {
                s["properties"]["title"]
                for s in meta.get("sheets", [])
                if s.get("properties", {}).get("title")
            }
        return self._known_tabs

    def _ensure_tab(self, tab_name: str) -> None:
        if tab_name in self._list_tabs():
            return
        self.service.spreadsheets().batchUpdate(
            spreadsheetId=self.sheet_id,
            body={"requests": [{"addSheet": {"properties": {"title": tab_name}}}]},
        ).execute()
        self._known_tabs.add(tab_name)

    def load(self) -> dict[str, list]:
        result: dict[str, list] = {}
        for key, tab in SHEET_TABS.items():
            try:
                rows = self._read_tab(tab)
            except Exception:
                rows = []
            result[key] = rows
        return result

    def save(self, data: dict[str, list]) -> None:
        for key, tab in SHEET_TABS.items():
            rows = data.get(key, [])
            if key == "policies" and not rows:
                continue
            self._ensure_tab(tab)
            self._write_tab(tab, rows, key)

    def _read_tab(self, tab_name: str) -> list[dict[str, Any]]:
        range_name = f"{tab_name}!A:Z"
        resp = (
            self.service.spreadsheets()
            .values()
            .get(spreadsheetId=self.sheet_id, range=range_name)
            .execute()
        )
        values = resp.get("values", [])
        if len(values) < 2:
            return []

        headers = values[0]
        rows: list[dict[str, Any]] = []
        for row in values[1:]:
            item = {headers[i]: row[i] if i < len(row) else "" for i in range(len(headers))}
            for list_field in ("products", "policy_refs", "action_items"):
                if list_field in item and isinstance(item[list_field], str):
                    item[list_field] = [x.strip() for x in item[list_field].split("|") if x.strip()]
            if "done" in item:
                item["done"] = str(item["done"]).lower() in {"true", "yes", "1"}
            rows.append(item)
        return rows

    def _write_tab(self, tab_name: str, rows: list[dict], key: str) -> None:
        headers = {
            "clients": CLIENT_HEADERS,
            "interactions": INTERACTION_HEADERS,
            "tasks": TASK_HEADERS,
            "policies": POLICY_HEADERS,
        }[key]

        sheet_rows = [headers]
        for row in rows:
            out = []
            for h in headers:
                val = row.get(h, "")
                if isinstance(val, list):
                    val = " | ".join(str(v) for v in val)
                elif isinstance(val, bool):
                    val = "true" if val else "false"
                out.append(str(val) if val is not None else "")
            sheet_rows.append(out)

        range_name = f"{tab_name}!A1"
        self.service.spreadsheets().values().clear(
            spreadsheetId=self.sheet_id, range=f"{tab_name}!A:Z"
        ).execute()
        self.service.spreadsheets().values().update(
            spreadsheetId=self.sheet_id,
            range=range_name,
            valueInputOption="RAW",
            body={"values": sheet_rows},
        ).execute()
