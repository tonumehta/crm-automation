# CRM Automation

Voice-first CRM automation for financial advisors (insurance, investments, financial planning).

**Thin Mac client** — LLM runs on **local Ollama** (default) or remote **DGX Spark**.

## Features

- Voice/text notes → structured CRM extraction (`llama3:latest`)
- Preview and confirm before saving to CRM
- Master CRM dataset (local JSON or Google Sheets)
- Dashboard, pipeline, client 360°, tasks, renewals
- Ask questions about clients, follow-ups, tasks
- Google Calendar, Gmail, and Contacts (optional)
- In-app Master Sheet and Calendar views

## Quick start

### 1. Clone / enter project

```bash
git clone <repository-url>
cd crm-automation
python3.13 -m venv .venv   # Python 3.10+ required
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### 2. Install local Ollama

1. Download **Ollama** from [https://ollama.com](https://ollama.com) and install on your Mac
2. Pull the model (one-time, ~4.7 GB download):

```bash
ollama pull llama3:latest
```

3. Verify:

```bash
ollama list
curl http://127.0.0.1:11434/api/tags
python scripts/check_ollama.py
```

Default `.env` for local Ollama:

```env
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL_EXTRACT=llama3:latest
OLLAMA_MODEL_QA=llama3:latest
CRM_BACKEND=local
```

**Optional — use DGX when available:** change `OLLAMA_BASE_URL` to your Tailscale DGX hostname.

### 3. Run

**Terminal 1 — API:**

```bash
source .venv/bin/activate
uvicorn app.main:app --reload --port 8001
```

**Terminal 2 — UI:**

```bash
source .venv/bin/activate
streamlit run ui/streamlit_app.py
```

Or use the helper script:

```bash
chmod +x scripts/run.sh
./scripts/run.sh
```

Open **http://127.0.0.1:8501**

## Usage

### Add a client note

1. Open **Voice / Note** tab
2. Click the text box → use **Mac dictation** (Fn twice) or type
3. Example: *Met Amit today. He wants 50L term cover. Follow up Friday with quotes.*
4. Click **Preview extraction** → **Confirm & save to CRM**

### Ask questions (CRM — no Google needed)

**Ask** tab uses your CRM (`data/crm_local.json` or Google Sheet):

- *Who do I need to follow up with?*
- *What did I discuss with Amit?*
- *List open tasks*

### Calendar & Master Sheet (optional — Google OAuth)

- **Calendar** tab — upcoming events, embedded calendar, voice commands
- **Master Sheet** tab — embedded Google Sheet or table view

## Google setup (optional)

Only needed for **Calendar**, **Master Sheet**, **Gmail**, or **Contacts**. Voice/Note and Ask work without Google.

Each user sets up **their own** credentials (never committed to Git):

1. [Google Cloud Console](https://console.cloud.google.com/) → create project
2. Enable **Google Sheets**, **Calendar**, **Gmail**, and **People (Contacts)** APIs
3. **OAuth consent screen** → External → add your Gmail as **Test user**
4. **Credentials → OAuth client ID → Desktop app** → download JSON
5. Save as `credentials/oauth_client.json`
6. Run:

```bash
source .venv/bin/activate
python scripts/setup_google_oauth.py
```

See **`docs/CRM_Automation_Setup_and_Run_Guide.docx`** for the full setup guide.

### Google Sheets as master CRM

1. Create a Google Sheet with tabs: `Clients`, `Interactions`, `Tasks` (`Policies` is auto-created)
2. Copy the Sheet ID from the URL
3. Update `.env`:

```env
CRM_BACKEND=google
GOOGLE_SHEET_ID=your_sheet_id_here
```

## Git & secrets

Safe to push to GitHub — these are **gitignored**:

- `.env`
- `credentials/oauth_client.json`
- `credentials/token.json`
- `data/crm_local.json`

Each person who clones the repo uses their own `.env` and Google OAuth files.

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Ollama + CRM status |
| GET | `/crm/dashboard` | Dashboard metrics |
| GET | `/crm/sheet` | Sheet tabs + embed URLs |
| GET | `/calendar/events` | Upcoming calendar events |
| POST | `/note/preview` | Preview extraction |
| POST | `/note/confirm` | Confirm and save |
| POST | `/ask` | Ask a question |
| POST | `/calendar` | Calendar command |

## Project layout

```text
crm-automation/
├── app/                    # FastAPI backend
├── ui/                     # Streamlit UI (CRM Automation)
├── docs/                   # Word setup & roadmap docs
├── scripts/
├── data/                   # Local CRM (gitignored)
├── credentials/            # Your OAuth files (gitignored)
└── templates/crm_seed.json
```

## Documentation

| Document | Description |
|----------|-------------|
| `docs/CRM_Automation_Setup_and_Run_Guide.docx` | Full setup with individual credentials |
| `docs/CRM_Automation_Future_Improvements.docx` | Roadmap and improvement backlog |

Regenerate Word docs: `python scripts/generate_word_docs.py`

## Security notes

- Use **Tailscale/VPN** for remote Ollama — never expose port 11434 to the public internet
- Client PII stays in your Google Sheet / local JSON under your control
- This is a **personal CRM tool**, not a client-facing portal
