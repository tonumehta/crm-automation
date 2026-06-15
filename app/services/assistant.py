from datetime import date

from app.config import get_settings
from app.services.crm import CrmStore
from app.services.ollama_client import OllamaError, _strip_think_tags, ollama_generate_with_fallback

QA_SYSTEM = """You are a private backend assistant for a financial advisor (insurance, investments, financial planning).
Answer ONLY from the provided CRM context and calendar events.
If information is missing, say so clearly — do not invent client details, policy numbers, or dates.
Be concise and actionable. Use bullet points for lists.
Today's date: {today}
"""

QA_PROMPT = """CRM CONTEXT:
{crm_context}

CALENDAR EVENTS:
{calendar_context}

QUESTION:
{question}

Answer the question using only the context above."""


async def answer_question(question: str, crm: CrmStore, calendar_events: list[dict]) -> tuple[str, list[str]]:
    settings = get_settings()
    crm_context = crm.format_for_llm()
    cal_context = _format_calendar(calendar_events)
    sources: list[str] = []

    if crm_context.strip():
        sources.append("CRM master dataset")
    if calendar_events:
        sources.append("Google Calendar")

    prompt = QA_PROMPT.format(
        crm_context=crm_context or "(No CRM data yet)",
        calendar_context=cal_context or "(No calendar events loaded)",
        question=question,
    )
    system = QA_SYSTEM.format(today=date.today().isoformat())

    try:
        answer, model_used = await ollama_generate_with_fallback(
            prompt,
            model=settings.ollama_model_qa,
            system=system,
            num_predict=1024,
        )
        answer = _strip_think_tags(answer)
        if model_used != settings.ollama_model_qa:
            answer += f"\n\n_(answered with fallback model: {model_used})_"
        return answer, sources
    except OllamaError as exc:
        return f"Could not reach the LLM on DGX: {exc}", sources


def _format_calendar(events: list[dict]) -> str:
    if not events:
        return ""
    lines = []
    for ev in events:
        start = ev.get("start", "")
        summary = ev.get("summary", "(no title)")
        lines.append(f"- {start}: {summary}")
    return "\n".join(lines)
