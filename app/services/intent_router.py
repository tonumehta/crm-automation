from app.config import get_settings
from app.services.ollama_client import OllamaError, ollama_generate_json

ROUTER_SYSTEM = """You classify financial-advisor assistant messages.
Return JSON only: {"intent": "<one of: note, question, calendar, unknown>"}

- note: new client info, meeting summary, follow-up to record, policy details to save
- question: asking about clients, follow-ups, tasks, past discussions, what meetings were noted in CRM
- calendar: ONLY explicit commands to create, cancel, or reschedule Google Calendar events
  (e.g. "schedule call Friday 11am", "cancel my 3pm", "book meeting with Amit")
- unknown: unclear intent

Questions like "what meetings are scheduled" or "who do I follow up with" = question (not calendar).
"""

ROUTER_PROMPT = 'Classify this message:\n"""{text}"""'


async def classify_intent(text: str) -> str:
    settings = get_settings()
    # Fast path — avoid LLM call for obvious patterns
    heuristic = _heuristic_intent(text)
    if heuristic != "unknown":
        return heuristic

    try:
        result = await ollama_generate_json(
            ROUTER_PROMPT.format(text=text),
            model=settings.ollama_model_router,
            system=ROUTER_SYSTEM,
        )
        intent = str(result.get("intent", "unknown")).lower()
        if intent in {"note", "question", "calendar"}:
            return intent
    except OllamaError:
        pass

    return "question"


def is_schedule_request(text: str) -> bool:
    """True when the user wants to book/create a calendar event."""
    lower = text.lower()
    phrases = (
        "schedule ", "schedule a", "book a", "book my", "book meeting",
        "please schedule", "set up a meeting", "set up meeting", "create meeting",
        "add to calendar", "add meeting",
    )
    return any(p in lower for p in phrases)


def _heuristic_intent(text: str) -> str:
    lower = text.lower().strip()

    calendar_actions = (
        "schedule ", "schedule a", "book a", "book my", "book meeting",
        "cancel my", "cancel the", "cancel meeting", "reschedule",
        "add to calendar", "add meeting", "create meeting", "set up a meeting",
    )
    question_starts = ("who", "what", "when", "where", "how", "list", "show", "tell me")
    question_words = (
        "follow up", "follow-up", "followups", "due this", "due next",
        "open tasks", "my clients", "crm",
    )

    if any(lower.startswith(w) for w in question_starts) or any(w in lower for w in question_words):
        return "question"
    if "?" in text and not any(a in lower for a in calendar_actions):
        return "question"
    if any(a in lower for a in calendar_actions):
        return "calendar"

    # Notes usually describe past events or client details
    note_words = ("met ", "called ", "discussed ", "client wants", "premium", "policy", "renewal")
    if any(w in lower for w in note_words):
        return "note"

    return "unknown"
