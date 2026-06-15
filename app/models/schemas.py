from typing import Literal

from pydantic import BaseModel, Field


class ExtractedNote(BaseModel):
    client_name: str | None = None
    client_phone: str | None = None
    client_email: str | None = None
    client_type: Literal["Individual", "Business", "Unknown"] = "Unknown"
    products: list[str] = Field(default_factory=list)
    policy_refs: list[str] = Field(default_factory=list)
    premium_or_aum: str | None = None
    renewal_date: str | None = None
    follow_up_date: str | None = None
    status: Literal["Active", "Prospect", "Lapsed", "Unknown"] = "Unknown"
    pipeline_stage: str | None = None
    lead_source: str | None = None
    interaction_type: str | None = None
    summary: str = ""
    action_items: list[str] = Field(default_factory=list)
    notes: str = ""


class NoteRequest(BaseModel):
    text: str = Field(..., min_length=1, description="Transcribed voice note or typed note")


class NoteConfirmRequest(BaseModel):
    text: str = Field(..., min_length=1)
    sync_contacts: bool = True


class NotePreviewResponse(BaseModel):
    extracted: ExtractedNote
    planned_actions: dict
    summary_lines: list[str] = Field(default_factory=list)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)


class CalendarActionRequest(BaseModel):
    text: str = Field(..., min_length=1, description="Natural language calendar command")


class EmailRequest(BaseModel):
    to: str = Field(..., min_length=3)
    subject: str = Field(..., min_length=1)
    body: str = Field(..., min_length=1)


class EmailResponse(BaseModel):
    message: str
    message_id: str = ""
    sender: str = ""


class NoteResponse(BaseModel):
    intent: str
    extracted: ExtractedNote
    updates: dict
    message: str


class AskResponse(BaseModel):
    intent: str
    answer: str
    sources: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    crm_backend: str
    ollama: dict
    google_sheets: bool
    google_calendar: bool
    google_gmail: bool = False
    google_contacts: bool = False


class CrmSummary(BaseModel):
    client_count: int
    open_tasks: int
    recent_interactions: int
    follow_ups_due: list[dict]


class ClientStageUpdate(BaseModel):
    pipeline_stage: str = Field(..., min_length=1)


class TaskCompleteRequest(BaseModel):
    done: bool = True
