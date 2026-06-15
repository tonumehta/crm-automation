"""FastAPI backend — orchestrates DGX Ollama, CRM, and Calendar."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.models.schemas import (
    AskRequest,
    AskResponse,
    CalendarActionRequest,
    ClientStageUpdate,
    CrmSummary,
    EmailRequest,
    EmailResponse,
    HealthResponse,
    NoteConfirmRequest,
    NotePreviewResponse,
    NoteRequest,
    NoteResponse,
    TaskCompleteRequest,
)
from app.services.assistant import answer_question
from app.services.calendar import CalendarService
from app.services.crm import CrmStore
from app.services.extractor import extract_note
from app.services.gmail import GmailError, gmail_configured, send_email
from app.services.google_contacts import contacts_configured
from app.services.intent_router import classify_intent
from app.services.note_commit import commit_note, preview_note
from app.services.ollama_client import check_ollama_health
from app.services.renewals import ensure_renewal_tasks


@asynccontextmanager
async def lifespan(app: FastAPI):
    CrmStore()._ensure_local_file()
    yield


app = FastAPI(
    title="CRM Automation",
    description="Voice-first CRM automation: notes → CRM, Q&A, calendar, email",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    settings = get_settings()
    ollama = await check_ollama_health()
    return HealthResponse(
        status="ok" if ollama.get("ok") else "degraded",
        crm_backend=settings.crm_backend,
        ollama=ollama,
        google_sheets=CrmStore.google_configured(),
        google_calendar=CalendarService.is_configured(),
        google_gmail=gmail_configured(),
        google_contacts=contacts_configured(),
    )


@app.get("/crm/summary", response_model=CrmSummary)
async def crm_summary() -> CrmSummary:
    crm = CrmStore()
    s = crm.summary()
    return CrmSummary(
        client_count=s["client_count"],
        open_tasks=s["open_tasks"],
        recent_interactions=s["recent_interactions"],
        follow_ups_due=s["follow_ups_due"],
    )


@app.get("/crm/full")
async def crm_full():
    crm = CrmStore()
    return crm.summary()


@app.get("/crm/dashboard")
async def crm_dashboard():
    crm = CrmStore()
    ensure_renewal_tasks(crm)
    return crm.dashboard()


@app.get("/crm/renewals")
async def crm_renewals():
    crm = CrmStore()
    from app.services.renewals import renewal_alerts

    data = crm.load()
    return {"renewals": renewal_alerts(data.get("policies", []))}


@app.get("/crm/sheet")
async def crm_sheet_view():
    """Raw Google Sheet tabs + embed URLs for in-app viewing."""
    settings = get_settings()
    if settings.crm_backend != "google" or not settings.google_sheet_id:
        raise HTTPException(status_code=502, detail="Google Sheets CRM not configured")
    if not CrmStore.google_configured():
        raise HTTPException(status_code=502, detail="Google Sheets credentials missing")

    crm = CrmStore()
    data = crm.load()
    sheet_id = settings.google_sheet_id
    email = (settings.google_sender_email or "").strip()
    cal_src = email.replace("@", "%40") if email else "primary"
    tz = settings.google_calendar_timezone.replace("/", "%2F")

    return {
        "sheet_id": sheet_id,
        "url": f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit",
        "embed_url": (
            f"https://docs.google.com/spreadsheets/d/{sheet_id}/htmlembed"
            f"?widget=1&headers=true"
        ),
        "calendar_embed_url": (
            f"https://calendar.google.com/calendar/embed?height=600&wkst=1"
            f"&bgcolor=%23ffffff&ctz={tz}&src={cal_src}"
        ),
        "counts": {
            k: len(data.get(k) or [])
            for k in ("clients", "interactions", "tasks", "policies")
        },
        "tabs": data,
    }


@app.get("/calendar/events")
async def calendar_events(
    days_ahead: int = 30,
    start_date: str | None = None,
    end_date: str | None = None,
):
    if not CalendarService.is_configured():
        raise HTTPException(status_code=502, detail="Google Calendar not configured")
    calendar = CalendarService()
    try:
        if start_date and end_date:
            events = calendar.list_events_in_range(start_date, end_date)
        else:
            days_ahead = max(1, min(days_ahead, 90))
            events = calendar.list_events(days_ahead=days_ahead)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"events": events, "count": len(events), "days_ahead": days_ahead}


@app.post("/crm/contacts/sync")
async def crm_sync_contacts():
    if not contacts_configured():
        raise HTTPException(status_code=502, detail="Google Contacts not configured")
    from app.services.google_contacts import ContactsError, sync_client

    crm = CrmStore()
    data = crm.load()
    synced, failed = 0, []
    for client in data.get("clients", []):
        if not client.get("name"):
            continue
        try:
            resource = sync_client(client)
            client["google_contact_id"] = resource
            synced += 1
        except ContactsError as exc:
            failed.append({"name": client.get("name"), "error": str(exc)})
        except Exception as exc:
            failed.append({"name": client.get("name"), "error": str(exc)})
    crm.save(data)
    return {
        "message": f"Synced {synced} contact(s) to Google Contacts",
        "synced": synced,
        "failed": failed,
        "total": len(data.get("clients", [])),
    }


@app.get("/crm/clients/{client_id}")
async def crm_client_detail(client_id: str):
    detail = CrmStore().get_client_360(client_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Client not found")
    return detail


@app.patch("/crm/clients/{client_id}/stage")
async def crm_update_stage(client_id: str, body: ClientStageUpdate):
    client = CrmStore().update_client_stage(client_id, body.pipeline_stage)
    if not client:
        raise HTTPException(status_code=404, detail="Client or stage not found")
    return {"message": f"Updated to {body.pipeline_stage}", "client": client}


@app.post("/crm/tasks/{task_id}/complete")
async def crm_complete_task(task_id: str, body: TaskCompleteRequest | None = None):
    done = body.done if body else True
    task = CrmStore().complete_task(task_id, done=done)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"message": "Task updated", "task": task}


@app.post("/note/preview", response_model=NotePreviewResponse)
async def note_preview(body: NoteRequest) -> NotePreviewResponse:
    text = body.text.strip()
    extracted = await extract_note(text)
    preview = await preview_note(text, extracted)
    return NotePreviewResponse(
        extracted=extracted,
        planned_actions=preview["planned_actions"],
        summary_lines=preview["summary_lines"],
    )


@app.post("/note/confirm", response_model=NoteResponse)
async def note_confirm(body: NoteConfirmRequest) -> NoteResponse:
    text = body.text.strip()
    extracted = await extract_note(text)
    try:
        return await commit_note(text, extracted, sync_contacts=body.sync_contacts)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"CRM save failed: {exc}") from exc


@app.post("/note", response_model=NoteResponse)
async def process_note(body: NoteRequest) -> NoteResponse:
    """Direct save (no preview) — backward compatible."""
    text = body.text.strip()
    extracted = await extract_note(text)
    try:
        return await commit_note(text, extracted)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"CRM save failed: {exc}") from exc


@app.post("/ask", response_model=AskResponse)
async def ask(body: AskRequest) -> AskResponse:
    text = body.question.strip()
    intent = await classify_intent(text)
    crm = CrmStore()
    calendar = CalendarService()

    if intent == "calendar" and CalendarService.is_configured():
        answer, _events = await calendar.handle(text)
        return AskResponse(intent="calendar", answer=answer, sources=["Google Calendar"])

    events: list[dict] = []
    if CalendarService.is_configured():
        try:
            events = calendar.list_events(days_ahead=14)
        except Exception:
            events = []

    answer, sources = await answer_question(text, crm, events)
    if intent == "calendar" and not CalendarService.is_configured():
        answer = (
            "_Google Calendar is not connected — answering from your CRM data only._\n\n"
            + answer
        )
        if "CRM master dataset" not in sources:
            sources.insert(0, "CRM master dataset")
    return AskResponse(intent="question", answer=answer, sources=sources)


@app.post("/calendar", response_model=AskResponse)
async def calendar_action(body: CalendarActionRequest) -> AskResponse:
    calendar = CalendarService()
    answer, _ = await calendar.handle(body.text.strip())
    return AskResponse(intent="calendar", answer=answer, sources=["Google Calendar"])


@app.post("/email", response_model=EmailResponse)
async def send_email_route(body: EmailRequest) -> EmailResponse:
    settings = get_settings()
    try:
        message_id = send_email(body.to.strip(), body.subject.strip(), body.body.strip())
    except GmailError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return EmailResponse(
        message=f"Email sent to {body.to}",
        message_id=message_id,
        sender=settings.google_sender_email,
    )


@app.post("/process")
async def process_auto(body: AskRequest) -> dict:
    text = body.question.strip()
    intent = await classify_intent(text)

    if intent == "note":
        result = await process_note(NoteRequest(text=text))
        return {"intent": "note", "result": result.model_dump()}

    if intent == "calendar":
        result = await calendar_action(CalendarActionRequest(text=text))
        return {"intent": "calendar", "result": result.model_dump()}

    result = await ask(AskRequest(question=text))
    return {"intent": "question", "result": result.model_dump()}
