from app.config import get_settings
from app.models.schemas import ExtractedNote
from app.services.note_heuristics import heuristic_extract, merge_extraction
from app.services.ollama_client import OllamaError, ollama_generate_json_with_fallback

EXTRACT_SYSTEM = """Extract CRM fields from a financial advisor note. Return JSON only with keys:
client_name, client_phone, client_email, client_type (Individual|Business|Unknown),
products (array), policy_refs (array), premium_or_aum,
renewal_date (YYYY-MM-DD or null — policy renewal if mentioned),
follow_up_date (YYYY-MM-DD or null),
status (Active|Prospect|Lapsed|Unknown),
pipeline_stage (Lead|Prospect|Active|Review|Lapsed|null),
lead_source (Referral|Walk-in|Voice Note|Website|Unknown|null),
interaction_type (Voice Note|Call|Meeting|Email|Review|Proposal|Policy Service|null),
summary, action_items (array), notes.
Do not invent data not in the note."""

EXTRACT_PROMPT = 'Note:\n"""{text}"""'


async def extract_note(text: str) -> ExtractedNote:
    settings = get_settings()
    try:
        data, _model = await ollama_generate_json_with_fallback(
            EXTRACT_PROMPT.format(text=text),
            model=settings.ollama_model_extract,
            fallback_model=settings.ollama_model_fallback,
            system=EXTRACT_SYSTEM,
            num_predict=512,
        )
        merged = merge_extraction(data, text)
        return ExtractedNote.model_validate(merged)
    except (OllamaError, ValueError):
        return ExtractedNote.model_validate(heuristic_extract(text))
