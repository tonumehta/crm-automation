"""Google Calendar integration."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.config import get_settings
from app.services.google_auth import get_calendar_service, google_available
from app.services.ollama_client import OllamaError, ollama_generate_json

CALENDAR_SYSTEM = """Parse a calendar command for a financial advisor.
Return JSON only:
{
  "action": "list"|"create"|"cancel"|"unknown",
  "title": string|null,
  "date": "YYYY-MM-DD"|null,
  "start_time": "HH:MM"|null,
  "end_time": "HH:MM"|null,
  "timezone": "America/New_York"|"Asia/Kolkata"|etc|null,
  "days_ahead": number|null,
  "start_date": "YYYY-MM-DD"|null,
  "end_date": "YYYY-MM-DD"|null,
  "search_title": string|null
}

CRITICAL RULES:
- If the user does NOT mention a specific time (no am/pm, no clock time), set start_time and end_time to null.
- NEVER invent or guess a time (do not default to 9am, 10am, or 11am).
- Date only ("June 20", "next Friday") -> create with start_time=null (all-day event).
- Infer year from today if not given. EST/EDT -> America/New_York.

LIST queries — use start_date + end_date for a month or date range; use days_ahead only for relative windows:
- "What meetings in June 2026?" -> list, start_date="2026-06-01", end_date="2026-06-30"
- "Meetings scheduled in month of June 2026" -> list, start_date="2026-06-01", end_date="2026-06-30"
- "What meetings do I have tomorrow?" -> list, days_ahead=1
- "Show my calendar this week" -> list, days_ahead=7

Examples:
- "Schedule meeting with Rishi June 20" -> create, title="Meeting with Rishi", date=YYYY-06-20, start_time=null
- "Schedule call with Amit Friday 11am" -> create, start_time="11:00"
- "Cancel meeting with Suresh at 3pm" -> cancel, search_title="Suresh"
"""

CALENDAR_PROMPT = 'Parse this calendar request (today is {today}):\n"""{text}"""'

SLOT_MINUTES = 30
WORKDAY_START = 8 * 60   # 08:00
WORKDAY_END = 18 * 60    # 18:00

_TIME_PATTERNS = (
    r"\b\d{1,2}\s*:\s*\d{2}\s*(am|pm)?\b",
    r"\b\d{1,2}\s*(am|pm)\b",
    r"\b(at\s+)?\d{1,2}\s*o'?clock\b",
    r"\b(morning|afternoon|evening|noon|midnight)\b",
)

_MONTHS: dict[str, int] = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

_LIST_WORDS = (
    "what", "list", "show", "meetings", "meeting", "scheduled", "schedule",
    "events", "event", "calendar", "appointments", "appointment",
)


def _text_mentions_time(text: str) -> bool:
    lower = text.lower()
    return any(re.search(p, lower) for p in _TIME_PATTERNS)


class CalendarService:
    def __init__(self) -> None:
        self.settings = get_settings()

    @staticmethod
    def is_configured() -> bool:
        return google_available()

    async def handle(self, text: str) -> tuple[str, list[dict]]:
        if not self.is_configured():
            return (
                "Google Calendar is not configured yet. Add credentials/oauth_client.json "
                "and complete OAuth setup (see README).",
                [],
            )

        parsed = await self._parse_command(text)
        action = parsed.get("action", "unknown")

        if action == "list":
            start_date = parsed.get("start_date")
            end_date = parsed.get("end_date")
            if start_date and end_date:
                events = self.list_events_in_range(str(start_date), str(end_date))
                label = f"{start_date} to {end_date}"
            else:
                days = int(parsed.get("days_ahead") or 7)
                events = self.list_events(days_ahead=days)
                label = f"the next {days} day(s)"
            if not events:
                return (f"No events found for {label}.", events)
            lines = [f"- {_format_event_start(e['start'])}: {e['summary']}" for e in events]
            return (f"Events ({label}):\n" + "\n".join(lines), events)

        if action == "create":
            title = parsed.get("title") or "Meeting"
            event_date = parsed.get("date") or date.today().isoformat()
            start_time = parsed.get("start_time")
            # Never use a time unless the user actually said one
            if not _text_mentions_time(text):
                start_time = None

            if not start_time:
                created = self.create_all_day_event(title, event_date)
                return (
                    f"Created all-day event in Google Calendar: {created['summary']} on {event_date} "
                    f"(no time was specified).",
                    [created],
                )

            end_time = parsed.get("end_time")
            tz = parsed.get("timezone") or self.settings.google_calendar_timezone
            start_time, end_time, adjusted = self._resolve_available_slot(
                event_date, start_time, end_time, tz
            )
            if not start_time:
                return (
                    f"No free {SLOT_MINUTES}-minute slot on {event_date} between "
                    f"08:00 and 18:00. Try another date.",
                    [],
                )
            created = self.create_event(title, event_date, start_time, end_time, tz=tz)
            msg = f"Created in Google Calendar: {created['summary']} on {created['start']}"
            if adjusted:
                msg += (
                    f" (requested time was busy — booked next available "
                    f"{SLOT_MINUTES}-min slot at {start_time})"
                )
            return (msg, [created])

        if action == "cancel":
            events = self.list_events(days_ahead=7)
            search = (parsed.get("search_title") or "").lower()
            matches = [e for e in events if search in e.get("summary", "").lower()]
            if not matches:
                return (f"No matching event found for '{search}'.", [])
            self.cancel_event(matches[0]["id"])
            return (f"Cancelled: {matches[0]['summary']}", [matches[0]])

        events = self.list_events(days_ahead=2)
        return ("I couldn't parse that calendar command. Try: 'List my meetings tomorrow'.", events)

    async def _parse_command(self, text: str) -> dict[str, Any]:
        heuristic = _heuristic_parse_calendar(text)
        if heuristic:
            return heuristic
        try:
            parsed = await ollama_generate_json(
                CALENDAR_PROMPT.format(text=text, today=date.today().isoformat()),
                model=get_settings().ollama_model_calendar,
                system=CALENDAR_SYSTEM,
            )
            merged = _heuristic_parse_calendar(text) or {}
            for key, value in merged.items():
                if value is not None:
                    parsed[key] = value
            if parsed.get("action") == "list" and not parsed.get("days_ahead"):
                if not (parsed.get("start_date") and parsed.get("end_date")):
                    parsed["days_ahead"] = 7
            return parsed
        except OllamaError:
            return _heuristic_parse_calendar(text) or {"action": "list", "days_ahead": 7}

    def list_events_on_date(self, event_date: str, tz: str | None = None) -> list[dict]:
        """All events on a single calendar day (for conflict detection)."""
        service = get_calendar_service()
        tz = tz or self.settings.google_calendar_timezone
        tzinfo = ZoneInfo(tz)
        d = date.fromisoformat(event_date)
        day_start = datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=tzinfo)
        day_end = day_start + timedelta(days=1)
        resp = (
            service.events()
            .list(
                calendarId=self.settings.google_calendar_id,
                timeMin=day_start.isoformat(),
                timeMax=day_end.isoformat(),
                singleEvents=True,
                orderBy="startTime",
                maxResults=50,
            )
            .execute()
        )
        return [_normalize_event(e) for e in resp.get("items", [])]

    def _resolve_available_slot(
        self,
        event_date: str,
        preferred_start: str,
        preferred_end: str | None,
        tz: str,
    ) -> tuple[str | None, str | None, bool]:
        """Find slot on date; bump forward in 30-min steps if busy. Returns (start, end, was_adjusted)."""
        duration = SLOT_MINUTES
        if preferred_end:
            p0 = _time_to_minutes(preferred_start)
            p1 = _time_to_minutes(preferred_end)
            if p1 > p0:
                duration = max(SLOT_MINUTES, p1 - p0)

        busy = self._busy_minutes_on_date(event_date, tz)
        preferred_min = _snap_to_slot(_time_to_minutes(preferred_start))
        preferred_min = max(preferred_min, WORKDAY_START)

        candidate = preferred_min
        while candidate + duration <= WORKDAY_END:
            if not _interval_conflicts(candidate, candidate + duration, busy):
                end_min = candidate + duration
                return _minutes_to_time(candidate), _minutes_to_time(end_min), candidate != preferred_min
            candidate += SLOT_MINUTES

        return None, None, False

    def _busy_minutes_on_date(self, event_date: str, tz: str) -> list[tuple[int, int]]:
        tzinfo = ZoneInfo(tz)
        busy: list[tuple[int, int]] = []
        for ev in self.list_events_on_date(event_date, tz):
            start_raw = ev.get("start", "")
            end_raw = ev.get("end", "")
            # All-day event blocks the working day for scheduling purposes
            if start_raw and "T" not in start_raw:
                busy.append((WORKDAY_START, WORKDAY_END))
                continue
            if not start_raw or not end_raw:
                continue
            s = _parse_local_minutes(start_raw, tzinfo)
            e = _parse_local_minutes(end_raw, tzinfo)
            if s is not None and e is not None and e > s:
                busy.append((s, e))
        return busy

    def list_events_in_range(self, start_date: str, end_date: str, tz: str | None = None) -> list[dict]:
        """Events between start_date and end_date inclusive."""
        service = get_calendar_service()
        tz = tz or self.settings.google_calendar_timezone
        tzinfo = ZoneInfo(tz)
        start = datetime.fromisoformat(start_date).replace(
            hour=0, minute=0, second=0, microsecond=0, tzinfo=tzinfo
        )
        end_day = datetime.fromisoformat(end_date).date()
        end = datetime(
            end_day.year, end_day.month, end_day.day, 23, 59, 59, tzinfo=tzinfo
        )
        resp = (
            service.events()
            .list(
                calendarId=self.settings.google_calendar_id,
                timeMin=start.isoformat(),
                timeMax=end.isoformat(),
                singleEvents=True,
                orderBy="startTime",
                maxResults=100,
            )
            .execute()
        )
        return [_normalize_event(e) for e in resp.get("items", [])]

    def list_events(self, days_ahead: int = 7) -> list[dict]:
        service = get_calendar_service()
        now = datetime.now(timezone.utc)
        end = now + timedelta(days=days_ahead)
        resp = (
            service.events()
            .list(
                calendarId=self.settings.google_calendar_id,
                timeMin=now.isoformat(),
                timeMax=end.isoformat(),
                singleEvents=True,
                orderBy="startTime",
                maxResults=25,
            )
            .execute()
        )
        return [_normalize_event(e) for e in resp.get("items", [])]

    def create_all_day_event(self, title: str, event_date: str) -> dict:
        service = get_calendar_service()
        start = datetime.fromisoformat(event_date).date()
        end = (start + timedelta(days=1)).isoformat()
        body = {
            "summary": title,
            "start": {"date": event_date},
            "end": {"date": end},
        }
        created = (
            service.events()
            .insert(calendarId=self.settings.google_calendar_id, body=body)
            .execute()
        )
        return _normalize_event(created)

    def create_event(
        self, title: str, event_date: str, start_time: str, end_time: str, tz: str | None = None
    ) -> dict:
        service = get_calendar_service()
        tz = tz or self.settings.google_calendar_timezone
        start_dt = f"{event_date}T{start_time}:00"
        end_dt = f"{event_date}T{end_time}:00"
        body = {
            "summary": title,
            "start": {"dateTime": start_dt, "timeZone": tz},
            "end": {"dateTime": end_dt, "timeZone": tz},
        }
        created = (
            service.events()
            .insert(calendarId=self.settings.google_calendar_id, body=body)
            .execute()
        )
        return _normalize_event(created)

    def cancel_event(self, event_id: str) -> None:
        service = get_calendar_service()
        service.events().delete(
            calendarId=self.settings.google_calendar_id,
            eventId=event_id,
        ).execute()


def _format_event_start(start_val: str) -> str:
    if not start_val:
        return ""
    if "T" in start_val:
        try:
            dt = datetime.fromisoformat(start_val.replace("Z", "+00:00"))
            return dt.strftime("%a %b %d, %Y %I:%M %p")
        except ValueError:
            return start_val
    try:
        d = date.fromisoformat(start_val)
        return d.strftime("%a %b %d, %Y (all day)")
    except ValueError:
        return start_val


def _month_bounds(year: int, month: int) -> tuple[str, str]:
    if month == 12:
        last_day = 31
    else:
        last_day = (date(year, month + 1, 1) - timedelta(days=1)).day
    return f"{year}-{month:02d}-01", f"{year}-{month:02d}-{last_day:02d}"


def _parse_month_year_range(text: str) -> tuple[str, str] | None:
    lower = text.lower()
    months_alt = "|".join(sorted(_MONTHS.keys(), key=len, reverse=True))
    patterns = (
        rf"(?:month of|in|for|during)\s+({months_alt})\s+(\d{{4}})\b",
        rf"\b({months_alt})\s+(\d{{4}})\b",
    )
    for pattern in patterns:
        match = re.search(pattern, lower)
        if not match:
            continue
        month = _MONTHS.get(match.group(1))
        if not month:
            continue
        year = int(match.group(2))
        return _month_bounds(year, month)
    return None


def _heuristic_parse_calendar(text: str) -> dict[str, Any] | None:
    lower = text.lower().strip()
    if not any(w in lower for w in _LIST_WORDS):
        return None

    month_range = _parse_month_year_range(text)
    if month_range:
        start_date, end_date = month_range
        return {
            "action": "list",
            "start_date": start_date,
            "end_date": end_date,
            "days_ahead": None,
        }

    if "tomorrow" in lower:
        return {"action": "list", "days_ahead": 1}
    if "this week" in lower or "next 7 days" in lower:
        return {"action": "list", "days_ahead": 7}
    if "this month" in lower:
        today = date.today()
        start_date, end_date = _month_bounds(today.year, today.month)
        return {"action": "list", "start_date": start_date, "end_date": end_date}

    if "?" in text or lower.startswith(("what", "list", "show", "when")):
        return {"action": "list", "days_ahead": 7}

    return None


def _normalize_event(event: dict) -> dict:
    start = event.get("start", {})
    start_val = start.get("dateTime") or start.get("date") or ""
    return {
        "id": event.get("id", ""),
        "summary": event.get("summary", "(no title)"),
        "start": start_val,
        "end": (event.get("end", {}).get("dateTime") or event.get("end", {}).get("date") or ""),
    }


def _time_to_minutes(time_str: str) -> int:
    h, m = map(int, time_str.split(":"))
    return h * 60 + m


def _minutes_to_time(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _snap_to_slot(minutes: int) -> int:
    return (minutes // SLOT_MINUTES) * SLOT_MINUTES


def _interval_conflicts(start: int, end: int, busy: list[tuple[int, int]]) -> bool:
    for b_start, b_end in busy:
        if start < b_end and end > b_start:
            return True
    return False


def _parse_local_minutes(iso_dt: str, tzinfo: ZoneInfo) -> int | None:
    try:
        if iso_dt.endswith("Z"):
            dt = datetime.fromisoformat(iso_dt.replace("Z", "+00:00"))
        else:
            dt = datetime.fromisoformat(iso_dt)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tzinfo)
        local = dt.astimezone(tzinfo)
        return local.hour * 60 + local.minute
    except ValueError:
        return None


def _add_minutes(time_str: str, minutes: int) -> str:
    total = _time_to_minutes(time_str) + minutes
    return _minutes_to_time(total)


def _add_hour(time_str: str) -> str:
    return _add_minutes(time_str, 60)
