"""Regex/heuristic fallbacks when LLM extraction is empty or flaky."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.\w+")
POLICY_RE = re.compile(r"\b(POL[-\s]?\d+)\b", re.I)
RENEWAL_RE = re.compile(
    r"renewal(?:\s+date)?\s+(?:on\s+)?(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
    re.I,
)
MET_RE = re.compile(
    r"\b(?:met|meeting with|call with|spoke with|saw|visited)\s+"
    r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
    re.I,
)
WITH_RE = re.compile(
    r"\b(?:with|client)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
    re.I,
)
PHONE_RE = re.compile(
    r"(?:phone|mobile|cell|call)\s*(?:is|:)?\s*([+\d][\d\s\-().]{7,14}\d)",
    re.I,
)
PRODUCT_KEYWORDS = {
    "term insurance": "Term Insurance",
    "term cover": "Term Insurance",
    "life insurance": "Life Insurance",
    "health insurance": "Health Insurance",
    "mutual fund": "Mutual Funds",
    "sip": "SIP",
    "financial plan": "Financial Planning",
}


def _normalize_policy_ref(raw: str) -> str:
    return re.sub(r"\s+", "-", raw.strip().upper()).replace("--", "-")


def _parse_renewal(raw: str) -> str | None:
    raw = raw.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return raw
    m = re.match(r"(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})", raw)
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y < 100:
        y += 2000
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def _parse_follow_up(text: str) -> str | None:
    lower = text.lower()
    today = date.today()
    if "next monday" in lower:
        days = (7 - today.weekday()) % 7 or 7
        return (today + timedelta(days=days)).isoformat()
    if "tomorrow" in lower:
        return (today + timedelta(days=1)).isoformat()
    if "next week" in lower:
        return (today + timedelta(days=7)).isoformat()
    m = re.search(r"follow[- ]?up\s+(?:on\s+)?(\d{4}-\d{2}-\d{2})", lower)
    if m:
        return m.group(1)
    return None


def heuristic_extract(text: str) -> dict[str, Any]:
    """Best-effort structured fields from note text without LLM."""
    result: dict[str, Any] = {
        "client_name": None,
        "client_phone": None,
        "client_email": None,
        "client_type": "Unknown",
        "products": [],
        "policy_refs": [],
        "premium_or_aum": None,
        "renewal_date": None,
        "follow_up_date": None,
        "status": "Prospect",
        "pipeline_stage": "Prospect",
        "lead_source": "Voice Note",
        "interaction_type": "Voice Note",
        "summary": text[:300],
        "action_items": [],
        "notes": text,
    }

    for pattern in (MET_RE, WITH_RE):
        m = pattern.search(text)
        if m:
            name = m.group(1).strip()
            # Title-case each word (regex expects capitalized names)
            result["client_name"] = " ".join(w.capitalize() for w in name.split())
            break

    emails = EMAIL_RE.findall(text)
    if emails:
        result["client_email"] = emails[0]

    pm = PHONE_RE.search(text)
    if pm:
        result["client_phone"] = re.sub(r"\D", "", pm.group(1))[-10:]

    policies = [_normalize_policy_ref(p) for p in POLICY_RE.findall(text)]
    if policies:
        result["policy_refs"] = list(dict.fromkeys(policies))

    rm = RENEWAL_RE.search(text)
    if rm:
        result["renewal_date"] = _parse_renewal(rm.group(1))

    result["follow_up_date"] = _parse_follow_up(text)

    lower = text.lower()
    products: list[str] = []
    for key, label in PRODUCT_KEYWORDS.items():
        if key in lower and label not in products:
            products.append(label)
    result["products"] = products

    if result["client_name"]:
        result["status"] = "Active"
        result["pipeline_stage"] = "Active"
        result["interaction_type"] = "Meeting"

    return result


def merge_extraction(llm: dict[str, Any], text: str) -> dict[str, Any]:
    """Fill missing LLM fields from heuristics; use heuristics if LLM mostly empty."""
    heur = heuristic_extract(text)
    merged = dict(heur)
    merged.update({k: v for k, v in llm.items() if v not in (None, "", [], "Unknown")})

    # Lists: union
    for key in ("products", "policy_refs", "action_items"):
        llm_list = llm.get(key) or []
        heur_list = heur.get(key) or []
        if isinstance(llm_list, list) and isinstance(heur_list, list):
            merged[key] = list(dict.fromkeys([*llm_list, *heur_list]))

    if not merged.get("summary"):
        merged["summary"] = heur["summary"]
    if not merged.get("notes"):
        merged["notes"] = text

    # Normalize invalid follow_up_date from LLM (e.g. "next Monday")
    fu = merged.get("follow_up_date")
    if fu and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(fu)):
        merged["follow_up_date"] = heur.get("follow_up_date")

    # Fallback generic task only when nothing else extracted
    if not merged.get("action_items") and not merged.get("client_name"):
        merged["action_items"] = ["Review and update CRM manually"]

    return merged
