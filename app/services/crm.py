"""CRM storage: local JSON (demo) or Google Sheets (production)."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.config import PROJECT_ROOT, get_settings
from app.models.lifecycle import (
    PIPELINE_STAGES,
    pipeline_from_status,
    status_from_pipeline,
)
from app.models.schemas import ExtractedNote
from app.services.renewals import renewal_alerts

DEFAULT_CRM: dict[str, list] = {
    "clients": [],
    "interactions": [],
    "tasks": [],
    "policies": [],
}


class CrmStore:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._google = None

    @property
    def backend(self) -> str:
        return self.settings.crm_backend.lower()

    def _ensure_local_file(self) -> Path:
        path = self.settings.crm_path
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            seed = PROJECT_ROOT / "templates" / "crm_seed.json"
            if seed.exists():
                path.write_text(seed.read_text(encoding="utf-8"), encoding="utf-8")
            else:
                path.write_text(json.dumps(DEFAULT_CRM, indent=2), encoding="utf-8")
        return path

    def _load_local(self) -> dict[str, list]:
        path = self._ensure_local_file()
        data = json.loads(path.read_text(encoding="utf-8"))
        return self._normalize_data(data)

    def _save_local(self, data: dict[str, list]) -> None:
        path = self._ensure_local_file()
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _get_google(self):
        if self._google is None:
            from app.services.google_sheets import GoogleSheetsCrm

            self._google = GoogleSheetsCrm()
        return self._google

    def load(self) -> dict[str, list]:
        if self.backend == "google" and self.settings.google_sheet_id:
            data = self._get_google().load()
        else:
            data = self._load_local()
        return self._normalize_data(data)

    def save(self, data: dict[str, list]) -> None:
        if self.backend == "google" and self.settings.google_sheet_id:
            self._get_google().save(data)
        else:
            self._save_local(data)

    @staticmethod
    def _normalize_data(data: dict[str, list]) -> dict[str, list]:
        for key in DEFAULT_CRM:
            data.setdefault(key, [])
        for client in data.get("clients", []):
            CrmStore._normalize_client(client)
        return data

    @staticmethod
    def _normalize_client(client: dict[str, Any]) -> None:
        status = client.get("status") or "Prospect"
        client.setdefault("pipeline_stage", pipeline_from_status(status))
        client.setdefault("lead_source", "")
        client.setdefault("segment", client.get("type") or "Individual")
        client.setdefault("products", client.get("products") or [])
        client.setdefault("policy_refs", client.get("policy_refs") or [])
        client.setdefault("google_contact_id", client.get("google_contact_id") or "")

    def apply_note(self, extracted: ExtractedNote, raw_text: str) -> dict[str, Any]:
        data = self.load()
        now = datetime.utcnow().isoformat() + "Z"
        updates: dict[str, Any] = {
            "client_updated": False,
            "interaction_added": False,
            "tasks_added": [],
            "policies_updated": [],
        }

        client_id = None
        if extracted.client_name:
            client_id, created = self._upsert_client(data, extracted, now)
            updates["client_updated"] = True
            updates["client_id"] = client_id
            updates["client_created"] = created
            if extracted.policy_refs:
                updates["policies_updated"] = self._sync_policies(
                    data, client_id, extracted, now
                )

        interaction_type = extracted.interaction_type or self._infer_interaction_type(raw_text)
        interaction = {
            "id": f"INT-{uuid.uuid4().hex[:8]}",
            "date": date.today().isoformat(),
            "client_id": client_id,
            "client_name": extracted.client_name,
            "type": interaction_type,
            "summary": extracted.summary or raw_text[:300],
            "action_items": extracted.action_items,
            "raw_text": raw_text,
            "created_at": now,
        }
        data["interactions"].insert(0, interaction)
        updates["interaction_added"] = True
        updates["interaction_id"] = interaction["id"]

        priority = "High" if extracted.follow_up_date else "Normal"
        for item in extracted.action_items:
            task = {
                "id": f"TSK-{uuid.uuid4().hex[:8]}",
                "due_date": extracted.follow_up_date or "",
                "client_id": client_id,
                "client_name": extracted.client_name or "",
                "task": item,
                "priority": priority,
                "done": False,
                "created_at": now,
            }
            data["tasks"].insert(0, task)
            updates["tasks_added"].append(task["id"])

        self.save(data)
        return updates

    def _upsert_client(
        self, data: dict[str, list], extracted: ExtractedNote, now: str
    ) -> tuple[str, bool]:
        name_key = (extracted.client_name or "").strip().lower()
        for client in data["clients"]:
            if client.get("name", "").strip().lower() == name_key:
                self._merge_client(client, extracted, now)
                return client["id"], False

        status = extracted.status if extracted.status != "Unknown" else "Prospect"
        stage = extracted.pipeline_stage or pipeline_from_status(status)
        client_id = f"C-{uuid.uuid4().hex[:6].upper()}"
        client = {
            "id": client_id,
            "name": extracted.client_name,
            "phone": extracted.client_phone or "",
            "email": extracted.client_email or "",
            "type": extracted.client_type,
            "segment": extracted.client_type if extracted.client_type != "Unknown" else "Individual",
            "products": extracted.products,
            "policy_refs": extracted.policy_refs,
            "premium_or_aum": extracted.premium_or_aum or "",
            "next_follow_up": extracted.follow_up_date or "",
            "status": status,
            "pipeline_stage": stage,
            "lead_source": extracted.lead_source or "Voice Note",
            "google_contact_id": "",
            "notes": extracted.notes,
            "last_updated": now,
        }
        data["clients"].insert(0, client)
        return client_id, True

    def _merge_client(self, client: dict, extracted: ExtractedNote, now: str) -> None:
        if extracted.client_phone:
            client["phone"] = extracted.client_phone
        if extracted.client_email:
            client["email"] = extracted.client_email
        if extracted.client_type != "Unknown":
            client["type"] = extracted.client_type
            client["segment"] = extracted.client_type
        if extracted.products:
            existing = set(client.get("products") or [])
            client["products"] = list(existing | set(extracted.products))
        if extracted.policy_refs:
            existing = set(client.get("policy_refs") or [])
            client["policy_refs"] = list(existing | set(extracted.policy_refs))
        if extracted.premium_or_aum:
            client["premium_or_aum"] = extracted.premium_or_aum
        if extracted.follow_up_date:
            client["next_follow_up"] = extracted.follow_up_date
        if extracted.status != "Unknown":
            client["status"] = extracted.status
        if extracted.pipeline_stage:
            client["pipeline_stage"] = extracted.pipeline_stage
        elif extracted.status != "Unknown":
            client["pipeline_stage"] = pipeline_from_status(extracted.status)
        if extracted.lead_source:
            client["lead_source"] = extracted.lead_source
        if extracted.notes:
            prev = client.get("notes") or ""
            client["notes"] = f"{prev}\n{extracted.notes}".strip() if prev else extracted.notes
        client["last_updated"] = now
        self._normalize_client(client)

    def _sync_policies(
        self,
        data: dict[str, list],
        client_id: str,
        extracted: ExtractedNote,
        now: str,
    ) -> list[str]:
        updated: list[str] = []
        product = (extracted.products[0] if extracted.products else "Insurance")
        for ref in extracted.policy_refs:
            ref_key = ref.strip().lower()
            for policy in data.get("policies", []):
                if (
                    policy.get("client_id") == client_id
                    and str(policy.get("policy_number", "")).lower() == ref_key
                ):
                    policy["last_updated"] = now
                    if extracted.premium_or_aum:
                        policy["premium"] = extracted.premium_or_aum
                    if extracted.renewal_date:
                        policy["renewal_date"] = extracted.renewal_date
                    updated.append(policy["id"])
                    break
            else:
                policy_id = f"POL-{uuid.uuid4().hex[:6].upper()}"
                data["policies"].insert(
                    0,
                    {
                        "id": policy_id,
                        "client_id": client_id,
                        "client_name": extracted.client_name or "",
                        "policy_number": ref,
                        "product_type": product,
                        "carrier": "",
                        "premium": extracted.premium_or_aum or "",
                        "renewal_date": extracted.renewal_date or "",
                        "status": "Quoted",
                        "last_updated": now,
                    },
                )
                updated.append(policy_id)
        return updated

    @staticmethod
    def _infer_interaction_type(raw_text: str) -> str:
        lower = raw_text.lower()
        if any(w in lower for w in ("schedule", "meeting", "calendar")):
            return "Meeting"
        if any(w in lower for w in ("email", "mail")):
            return "Email"
        if any(w in lower for w in ("called", "phone", "spoke")):
            return "Call"
        if any(w in lower for w in ("renewal", "policy", "premium")):
            return "Policy Service"
        if any(w in lower for w in ("proposal", "quote")):
            return "Proposal"
        return "Voice Note"

    def complete_task(self, task_id: str, done: bool = True) -> dict[str, Any] | None:
        data = self.load()
        for task in data.get("tasks", []):
            if task.get("id") == task_id:
                task["done"] = done
                task["completed_at"] = datetime.utcnow().isoformat() + "Z" if done else ""
                self.save(data)
                return task
        return None

    def update_client_stage(self, client_id: str, pipeline_stage: str) -> dict[str, Any] | None:
        if pipeline_stage not in PIPELINE_STAGES:
            return None
        data = self.load()
        now = datetime.utcnow().isoformat() + "Z"
        for client in data.get("clients", []):
            if client.get("id") == client_id:
                client["pipeline_stage"] = pipeline_stage
                client["status"] = status_from_pipeline(pipeline_stage)
                client["last_updated"] = now
                self.save(data)
                return client
        return None

    def get_client_360(self, client_id: str) -> dict[str, Any] | None:
        data = self.load()
        client = next((c for c in data.get("clients", []) if c.get("id") == client_id), None)
        if not client:
            return None
        return {
            "client": client,
            "policies": [p for p in data.get("policies", []) if p.get("client_id") == client_id],
            "interactions": [
                i for i in data.get("interactions", []) if i.get("client_id") == client_id
            ][:20],
            "tasks": [
                t for t in data.get("tasks", []) if t.get("client_id") == client_id and not t.get("done")
            ],
            "completed_tasks": [
                t for t in data.get("tasks", []) if t.get("client_id") == client_id and t.get("done")
            ][:10],
        }

    def dashboard(self) -> dict[str, Any]:
        data = self.load()
        today = date.today().isoformat()
        clients = data.get("clients", [])
        tasks = data.get("tasks", [])
        policies = data.get("policies", [])
        open_tasks = [t for t in tasks if not t.get("done")]
        overdue_tasks = [
            t for t in open_tasks if t.get("due_date") and t["due_date"] < today
        ]
        follow_ups = [
            c for c in clients if c.get("next_follow_up") and c["next_follow_up"] <= today
        ]
        pipeline: dict[str, int] = {stage: 0 for stage in PIPELINE_STAGES}
        for client in clients:
            stage = client.get("pipeline_stage") or pipeline_from_status(client.get("status"))
            if stage in pipeline:
                pipeline[stage] += 1
            else:
                pipeline["Lead"] += 1

        in_force = len([p for p in policies if p.get("status") == "In Force"])
        recent = sorted(
            data.get("interactions", []),
            key=lambda x: x.get("created_at") or x.get("date") or "",
            reverse=True,
        )[:12]

        renewals = renewal_alerts(policies)

        return {
            "client_count": len(clients),
            "policy_count": len(policies),
            "in_force_policies": in_force,
            "open_tasks": len(open_tasks),
            "overdue_tasks": len(overdue_tasks),
            "follow_ups_due": follow_ups,
            "renewal_alerts": renewals,
            "renewals_due_count": len(renewals),
            "pipeline": pipeline,
            "pipeline_stages": list(PIPELINE_STAGES),
            "recent_activity": recent,
            "clients": clients,
            "tasks": open_tasks[:25],
            "policies": policies[:25],
            "interactions": recent,
        }

    def summary(self) -> dict[str, Any]:
        dash = self.dashboard()
        return {
            "client_count": dash["client_count"],
            "open_tasks": dash["open_tasks"],
            "recent_interactions": len(dash["interactions"]),
            "follow_ups_due": dash["follow_ups_due"],
            "clients": dash["clients"],
            "tasks": dash["tasks"],
            "interactions": dash["interactions"],
            "policies": dash["policies"],
            "pipeline": dash["pipeline"],
            "overdue_tasks": dash["overdue_tasks"],
        }

    def format_for_llm(self, max_clients: int = 30, max_tasks: int = 20) -> str:
        data = self.load()
        lines: list[str] = []

        lines.append("=== CLIENTS (pipeline stage | status | follow-up) ===")
        for c in data.get("clients", [])[:max_clients]:
            lines.append(
                f"- {c.get('name')} | stage={c.get('pipeline_stage')} | status={c.get('status')} "
                f"| products={c.get('products')} | follow_up={c.get('next_follow_up')} "
                f"| notes={str(c.get('notes', ''))[:120]}"
            )

        lines.append("\n=== POLICIES ===")
        for p in data.get("policies", [])[:15]:
            lines.append(
                f"- {p.get('client_name')} | {p.get('policy_number')} | {p.get('product_type')} "
                f"| status={p.get('status')} | premium={p.get('premium')}"
            )

        lines.append("\n=== OPEN TASKS ===")
        task_count = 0
        for t in data.get("tasks", []):
            if t.get("done"):
                continue
            if task_count >= max_tasks:
                break
            lines.append(
                f"- {t.get('due_date') or 'no date'} | {t.get('client_name')} | "
                f"{t.get('priority')} | {t.get('task')}"
            )
            task_count += 1

        lines.append("\n=== RECENT INTERACTIONS ===")
        for i in data.get("interactions", [])[:15]:
            lines.append(
                f"- {i.get('date')} | {i.get('type')} | {i.get('client_name')} | {i.get('summary')}"
            )

        return "\n".join(lines)

    @staticmethod
    def google_configured() -> bool:
        s = get_settings()
        return s.crm_backend == "google" and bool(s.google_sheet_id) and s.credentials_path.exists()
