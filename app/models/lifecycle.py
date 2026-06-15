"""Financial-advisor CRM lifecycle stages and defaults."""

from __future__ import annotations

PIPELINE_STAGES: tuple[str, ...] = (
    "Lead",
    "Prospect",
    "Active",
    "Review",
    "Lapsed",
)

INTERACTION_TYPES: tuple[str, ...] = (
    "Voice Note",
    "Call",
    "Meeting",
    "Email",
    "Review",
    "Proposal",
    "Policy Service",
)

POLICY_STATUSES: tuple[str, ...] = (
    "Quoted",
    "Applied",
    "In Force",
    "Lapsed",
    "Surrendered",
)

STATUS_TO_PIPELINE: dict[str, str] = {
    "Unknown": "Lead",
    "Prospect": "Prospect",
    "Active": "Active",
    "Lapsed": "Lapsed",
}

PIPELINE_TO_STATUS: dict[str, str] = {
    "Lead": "Prospect",
    "Prospect": "Prospect",
    "Active": "Active",
    "Review": "Active",
    "Lapsed": "Lapsed",
}


def pipeline_from_status(status: str | None) -> str:
    return STATUS_TO_PIPELINE.get(status or "Unknown", "Lead")


def status_from_pipeline(stage: str) -> str:
    return PIPELINE_TO_STATUS.get(stage, "Prospect")
