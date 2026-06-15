#!/usr/bin/env python3
"""Generate Word documentation for CRM Automation."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = PROJECT_ROOT / "docs"


def _title(doc: Document, text: str) -> None:
    p = doc.add_heading(text, level=0)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER


def _h1(doc: Document, text: str) -> None:
    doc.add_heading(text, level=1)


def _h2(doc: Document, text: str) -> None:
    doc.add_heading(text, level=2)


def _p(doc: Document, text: str) -> None:
    doc.add_paragraph(text)


def _bullets(doc: Document, items: list[str]) -> None:
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def _numbered(doc: Document, items: list[str]) -> None:
    for item in items:
        doc.add_paragraph(item, style="List Number")


def build_improvements_doc() -> Document:
    doc = Document()
    _title(doc, "CRM Automation")
    _p(doc, "Future Improvements & CRM Workflow Roadmap")
    _p(doc, "Document version: June 2026 | Status: Parked — no further code changes planned at this time")

    _h1(doc, "1. Executive summary")
    _p(
        doc,
        "CRM Automation is suitable as a personal productivity tool for a solo financial "
        "advisor. It is not yet a production-grade, multi-user, or compliance-ready CRM platform. "
        "This document captures recommended improvements for when development resumes.",
    )

    _h1(doc, "2. Current maturity (baseline)")
    _bullets(
        doc,
        [
            "Voice/text notes with preview and confirm before CRM save",
            "CRM stored locally (JSON) or in Google Sheets",
            "Dashboard, pipeline stages, client 360°, tasks, renewals",
            "Google Calendar, Gmail, and Contacts integrations",
            "Ask tab for natural-language Q&A over CRM data",
            "Calendar tab with upcoming events list and embedded calendar view",
            "Master Sheet tab with embedded Google Sheet and table view",
        ],
    )

    _h1(doc, "3. Priority improvements — solo daily use")
    _p(doc, "Recommended order if the goal is a reliable tool for one advisor on their own Mac.")

    _h2(doc, "3.1 Capture (voice / notes)")
    _numbered(
        doc,
        [
            "Editable preview — allow fixing client name, email, policy number, and dates before save (not read-only JSON only).",
            "Stronger client deduplication — merge records when name, email, or phone match (e.g. “Priya Sharma” vs “Priya S.”).",
            "Orphan backfill — link historical interactions and tasks that were saved without client_id when extraction failed.",
            "Optional audio upload — Whisper or similar for direct voice file capture (beyond Mac dictation).",
        ],
    )

    _h2(doc, "3.2 Review & trust")
    _numbered(
        doc,
        [
            "Separate email preview — show To, Subject, and Body; require explicit Send (independent of CRM save).",
            "Calendar preview — show event title, date, and time before booking.",
            "Undo / rollback — e.g. delete last note or restore from sheet snapshot.",
        ],
    )

    _h2(doc, "3.3 Follow-up & pipeline")
    _numbered(
        doc,
        [
            "Daily briefing — morning summary: follow-ups due, renewals, overdue tasks (in-app or email).",
            "Smarter tasks — snooze, recurring renewal tasks, auto-close when follow-up interaction is logged.",
            "Pipeline automation — e.g. Lead → Prospect after first meeting; Review when renewal is within 30 days.",
            "Renewal workflow — extend beyond alerts: quote sent → policy issued → in-force tracking.",
        ],
    )

    _h2(doc, "3.4 Client 360°")
    _numbered(
        doc,
        [
            "Document attachments — proposals, KYC, policy PDFs (Google Drive links per client).",
            "Unified communication timeline — notes, sent emails, and calendar meetings in one view.",
            "Household / relationships — link spouse, business entity, or dependents to primary client.",
        ],
    )

    _h1(doc, "4. Production hardening (if deployed beyond local Mac)")
    _bullets(
        doc,
        [
            "Authentication — login on Streamlit UI and API (session tokens or API keys).",
            "Real database — PostgreSQL or SQLite as source of truth; Google Sheet as export/reporting only.",
            "Automated tests — extraction, CRM save, Google API mocks, end-to-end smoke tests.",
            "Observability — structured logging, health alerts, OAuth token expiry warnings.",
            "Deployment — Docker or single hosted service with HTTPS; secrets in environment variables.",
            "Audit trail — who changed what and when (required for team or regulated use).",
        ],
    )

    _h1(doc, "5. Compliance considerations (financial services)")
    _p(doc, "Relevant if the tool is shared with staff or used in a regulated context:")
    _bullets(
        doc,
        [
            "Client consent and suitability note tracking",
            "Data retention and export policies",
            "Role-based access (advisor vs assistant vs read-only)",
            "Segregation of client PII from development/test environments",
        ],
    )

    _h1(doc, "6. Known limitations (as of June 2026)")
    _bullets(
        doc,
        [
            "LLM extraction can be inconsistent; heuristic fallbacks help but are not perfect.",
            "Google Sheets rewrites full tabs on save — risk of conflict if edited manually at the same time.",
            "No automated test suite in the repository.",
            "API and UI have no login — acceptable on localhost only.",
            "Side effects (email send, calendar book) can run on confirm-save unless split as above.",
            "Sheet schema must include tabs: Clients, Interactions, Tasks; Policies is auto-created when needed.",
        ],
    )

    _h1(doc, "7. Suggested phasing")
    _h2(doc, "Phase A — Reliable solo tool (4–8 weeks)")
    _p(doc, "Editable preview, dedup, orphan backfill, split email/calendar confirm, daily briefing, basic tests.")

    _h2(doc, "Phase B — Team / scale")
    _p(doc, "Database backend, auth, audit log, hosted deployment.")

    _h2(doc, "Phase C — Compliance-ready")
    _p(doc, "Retention policies, RBAC, export for audits, formal change management.")

    _p(doc, "")
    _p(doc, "End of document.")

    return doc


def build_setup_doc() -> Document:
    doc = Document()
    _title(doc, "CRM Automation")
    _p(doc, "Setup & Run Guide — Individual Credentials")
    _p(doc, "Document version: June 2026")

    _h1(doc, "1. Overview")
    _p(
        doc,
        "CRM Automation is a private CRM system for financial advisors. It runs on your Mac with "
        "local LLM processing (Ollama) and optional Google integrations (Sheets, Calendar, Gmail, Contacts). "
        "Each person sets up their own credentials — nothing personal is stored in Git.",
    )

    _h1(doc, "2. What you need")
    _bullets(
        doc,
        [
            "Mac with Python 3.10 or newer (3.13 recommended)",
            "Ollama installed from https://ollama.com",
            "Optional: Google Cloud project (for Sheets, Calendar, Gmail, Contacts)",
            "Optional: Google Sheet as master CRM (or use local JSON only)",
        ],
    )

    _h1(doc, "3. Clone from Git (safe — no secrets in repo)")
    _p(doc, "The repository is designed so credentials are never committed:")
    _bullets(
        doc,
        [
            ".env — your local configuration (gitignored)",
            "credentials/oauth_client.json — your Google OAuth client (gitignored)",
            "credentials/token.json — your Google access token after login (gitignored)",
            "data/crm_local.json — your local CRM data (gitignored)",
        ],
    )
    _p(doc, "Steps:")
    _numbered(
        doc,
        [
            "Clone the repository: git clone <repository-url>",
            "cd crm-automation",
            "Copy the environment template: cp .env.example .env",
            "Create credentials folder: mkdir -p credentials data",
        ],
    )

    _h1(doc, "4. Python environment")
    _numbered(
        doc,
        [
            "Create virtual environment: python3.13 -m venv .venv",
            "Activate: source .venv/bin/activate",
            "Install dependencies: pip install -r requirements.txt",
        ],
    )

    _h1(doc, "5. Ollama (required for AI)")
    _numbered(
        doc,
        [
            "Install Ollama from https://ollama.com",
            "Pull the model: ollama pull llama3:latest",
            "Verify: curl http://127.0.0.1:11434/api/tags",
            "Optional check script: python scripts/check_ollama.py",
        ],
    )
    _p(doc, "Default .env settings (local Ollama):")
    _p(doc, "OLLAMA_BASE_URL=http://127.0.0.1:11434")
    _p(doc, "OLLAMA_MODEL_EXTRACT=llama3:latest")
    _p(doc, "OLLAMA_MODEL_QA=llama3:latest")
    _p(
        doc,
        "For a remote GPU server (e.g. DGX over Tailscale), change OLLAMA_BASE_URL to that host. "
        "Never expose Ollama port 11434 to the public internet.",
    )

    _h1(doc, "6. CRM storage options")
    _h2(doc, "Option A — Local JSON (simplest, no Google required)")
    _bullets(
        doc,
        [
            "In .env set: CRM_BACKEND=local",
            "Data file: data/crm_local.json (created automatically on first run)",
            "Voice/Note and Ask tabs work without any Google setup",
        ],
    )

    _h2(doc, "Option B — Google Sheets (cloud-synced master CRM)")
    _numbered(
        doc,
        [
            "Create a Google Sheet with tabs: Clients, Interactions, Tasks (Policies tab is auto-created when needed).",
            "Copy the Sheet ID from the URL: https://docs.google.com/spreadsheets/d/<SHEET_ID>/edit",
            "In .env set: CRM_BACKEND=google and GOOGLE_SHEET_ID=<your-sheet-id>",
            "Complete Google OAuth setup (Section 7).",
        ],
    )

    _h1(doc, "7. Google OAuth — each user sets up their own")
    _p(doc, "Only required for Google Sheets CRM, Calendar, Gmail, or Contacts.")

    _h2(doc, "7.1 Google Cloud Console")
    _numbered(
        doc,
        [
            "Go to https://console.cloud.google.com/ and create a project (or use existing).",
            "Enable APIs: Google Sheets API, Google Calendar API, Gmail API, People API (Contacts).",
            "OAuth consent screen → External → add your Gmail as a Test user.",
            "Credentials → Create Credentials → OAuth client ID → Desktop app.",
            "Download the JSON file.",
            "Save it as: credentials/oauth_client.json (do not commit to Git).",
        ],
    )

    _h2(doc, "7.2 One-time login on your Mac")
    _numbered(
        doc,
        [
            "Activate venv: source .venv/bin/activate",
            "Run: python scripts/setup_google_oauth.py",
            "Browser opens → sign in with your Google account → allow permissions.",
            "Token saved to credentials/token.json (gitignored, personal to you).",
        ],
    )

    _h2(doc, "7.3 .env Google settings (example)")
    _p(doc, "CRM_BACKEND=google")
    _p(doc, "GOOGLE_SHEET_ID=your_sheet_id_here")
    _p(doc, "GOOGLE_CREDENTIALS_PATH=credentials/oauth_client.json")
    _p(doc, "GOOGLE_TOKEN_PATH=credentials/token.json")
    _p(doc, "GOOGLE_CALENDAR_ID=primary")
    _p(doc, "GOOGLE_SENDER_EMAIL=your.email@gmail.com")
    _p(doc, "GOOGLE_CALENDAR_TIMEZONE=America/New_York")
    _p(doc, "SYNC_GOOGLE_CONTACTS_ON_SAVE=true")
    _p(doc, "RENEWAL_REMINDER_DAYS=30")
    _p(doc, "AUTO_RENEWAL_TASKS=true")

    _h1(doc, "8. Running the application")
    _h2(doc, "Method 1 — Two terminals (recommended for development)")
    _p(doc, "Terminal 1 — API backend:")
    _p(doc, "  source .venv/bin/activate")
    _p(doc, "  uvicorn app.main:app --reload --port 8001")
    _p(doc, "Terminal 2 — Streamlit UI:")
    _p(doc, "  source .venv/bin/activate")
    _p(doc, "  streamlit run ui/streamlit_app.py")
    _p(doc, "Open browser: http://127.0.0.1:8501")

    _h2(doc, "Method 2 — Helper script")
    _p(doc, "  chmod +x scripts/run.sh")
    _p(doc, "  ./scripts/run.sh")

    _h1(doc, "9. Using the app")
    _bullets(
        doc,
        [
            "Dashboard — KPIs, pipeline, renewals, recent activity",
            "Voice / Note — Mac dictation (Fn twice in text box) → Preview extraction → Confirm & save",
            "Clients — pipeline, list, tasks, policies, client 360°",
            "Ask — natural language questions over your CRM",
            "Calendar — upcoming events, embedded calendar, voice/text commands",
            "Master Sheet — embedded Google Sheet or table view",
            "Email — manual send; voice notes can auto-send on confirm if note mentions email",
        ],
    )

    _h1(doc, "10. Health check")
    _p(doc, "With API running:")
    _p(doc, "  curl http://127.0.0.1:8001/health")
    _p(doc, "Sidebar in the UI also shows integration status (Sheets, Calendar, Gmail, Contacts).")

    _h1(doc, "11. Putting the project on Git")
    _p(doc, "Yes — you can push to Git without Google credentials. Before first push:")
    _numbered(
        doc,
        [
            "Confirm .gitignore excludes: .env, credentials/*.json, data/crm_local.json, .venv/",
            "Run: git status — ensure oauth_client.json, token.json, and .env are NOT listed",
            "Commit only code, .env.example, templates, and documentation",
            "Each team member clones the repo and repeats Sections 4–7 with their own credentials",
        ],
    )
    _p(
        doc,
        "If credentials were ever committed by mistake, rotate the OAuth client in Google Cloud "
        "Console and revoke the old token — do not rely on deleting from Git history alone.",
    )

    _h1(doc, "12. Troubleshooting")
    _h2(doc, "Ollama offline")
    _p(doc, "Start Ollama app or run ollama serve. Check OLLAMA_BASE_URL in .env.")

    _h2(doc, "Google Sheets API disabled")
    _p(doc, "Enable Google Sheets API in Google Cloud Console for your project; wait a few minutes.")

    _h2(doc, "Missing sheet tab")
    _p(doc, "Ensure Clients, Interactions, and Tasks tabs exist. Policies is created automatically on first policy save.")

    _h2(doc, "Extraction shows no client name")
    _p(doc, "Use clear phrasing: “Met Amit Sharma today…” and always use Preview before Confirm.")

    _h2(doc, "API offline in UI")
    _p(doc, "Ensure uvicorn is running on port 8001 and API_BASE_URL in .env matches.")

    _h1(doc, "13. Project layout (reference)")
    _p(doc, "crm-automation/")
    _p(doc, "  app/           — FastAPI backend and services")
    _p(doc, "  ui/            — Streamlit interface")
    _p(doc, "  scripts/       — OAuth setup, run.sh, check_ollama.py")
    _p(doc, "  credentials/   — YOUR oauth_client.json and token.json (not in Git)")
    _p(doc, "  data/          — local CRM JSON when CRM_BACKEND=local")
    _p(doc, "  docs/          — Word documentation (this guide and improvements doc)")
    _p(doc, "  .env.example   — template for .env (safe to commit)")

    _p(doc, "")
    _p(doc, "End of document.")

    return doc


def main() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    improvements_path = DOCS_DIR / "CRM_Automation_Future_Improvements.docx"
    setup_path = DOCS_DIR / "CRM_Automation_Setup_and_Run_Guide.docx"

    build_improvements_doc().save(str(improvements_path))
    build_setup_doc().save(str(setup_path))

    print(f"Created: {improvements_path}")
    print(f"Created: {setup_path}")


if __name__ == "__main__":
    main()
