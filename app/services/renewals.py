"""Policy renewal reminders and auto-task creation."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any

from app.config import get_settings


def _parse_date(value: str | None) -> date | None:
    if not value or not str(value).strip():
        return None
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


def renewal_alerts(policies: list[dict], *, days_ahead: int | None = None) -> list[dict[str, Any]]:
    settings = get_settings()
    horizon = days_ahead if days_ahead is not None else settings.renewal_reminder_days
    today = date.today()
    end = today + timedelta(days=horizon)
    alerts: list[dict[str, Any]] = []

    for policy in policies:
        renewal = _parse_date(policy.get("renewal_date"))
        if not renewal or renewal < today or renewal > end:
            continue
        days_until = (renewal - today).days
        urgency = "critical" if days_until <= 7 else "soon" if days_until <= 14 else "upcoming"
        alerts.append(
            {
                "policy_id": policy.get("id"),
                "policy_number": policy.get("policy_number"),
                "client_id": policy.get("client_id"),
                "client_name": policy.get("client_name"),
                "product_type": policy.get("product_type"),
                "renewal_date": renewal.isoformat(),
                "days_until": days_until,
                "urgency": urgency,
                "premium": policy.get("premium"),
                "status": policy.get("status"),
            }
        )

    return sorted(alerts, key=lambda x: x["renewal_date"])


def ensure_renewal_tasks(crm) -> list[str]:
    """Create open renewal tasks for policies due within reminder window."""
    settings = get_settings()
    if not settings.auto_renewal_tasks:
        return []

    data = crm.load()
    alerts = renewal_alerts(data.get("policies", []))
    if not alerts:
        return []

    now = datetime.utcnow().isoformat() + "Z"
    created: list[str] = []
    open_tasks = [t for t in data.get("tasks", []) if not t.get("done")]

    for alert in alerts:
        marker = f"Renewal: {alert.get('policy_number') or alert.get('policy_id')}"
        if any(marker in (t.get("task") or "") for t in open_tasks):
            continue
        task_id = f"TSK-{uuid.uuid4().hex[:8]}"
        data["tasks"].insert(
            0,
            {
                "id": task_id,
                "due_date": alert["renewal_date"],
                "client_id": alert.get("client_id"),
                "client_name": alert.get("client_name") or "",
                "task": (
                    f"{marker} — {alert.get('product_type', 'Policy')} "
                    f"renews in {alert['days_until']} day(s)"
                ),
                "priority": "High" if alert["urgency"] == "critical" else "Normal",
                "done": False,
                "created_at": now,
                "source": "renewal_reminder",
            },
        )
        created.append(task_id)

    if created:
        crm.save(data)
    return created
