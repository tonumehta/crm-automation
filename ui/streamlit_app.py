"""Streamlit UI — CRM Automation."""

import os
from pathlib import Path

import httpx
import streamlit as st
from dotenv import load_dotenv

from crm_theme import inject_theme, render_header, render_lifecycle_bar
from crm_views import render_clients_crm, render_dashboard, render_note_preview
from integration_views import render_calendar_tab, render_sheet_tab

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8001").rstrip("/")

st.set_page_config(
    page_title="CRM Automation",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_theme()


def api_get(path: str) -> dict:
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(f"{API_BASE}{path}")
        resp.raise_for_status()
        return resp.json()


def api_post(path: str, payload: dict | None = None, timeout: float = 600.0) -> dict:
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(f"{API_BASE}{path}", json=payload or {})
        resp.raise_for_status()
        return resp.json()


def api_patch(path: str, payload: dict) -> dict:
    with httpx.Client(timeout=30.0) as client:
        resp = client.patch(f"{API_BASE}{path}", json=payload)
        resp.raise_for_status()
        return resp.json()


def render_sidebar_health() -> None:
    st.sidebar.markdown("## CRM Automation")
    st.sidebar.caption("Private · cloud-synced · voice-first")

    try:
        health = api_get("/health")
        ollama_ok = health.get("ollama", {}).get("ok", False)
        st.sidebar.markdown(
            f"{'🟢' if ollama_ok else '🔴'} **CRM Automation** — "
            f"{'online' if ollama_ok else 'offline'}"
        )

        st.sidebar.markdown("---")
        st.sidebar.markdown("**Integrations**")
        integrations = [
            ("Master CRM", health.get("crm_backend", "—")),
            ("Google Sheets", "✅" if health.get("google_sheets") else "—"),
            ("Calendar", "✅" if health.get("google_calendar") else "—"),
            ("Gmail", "✅" if health.get("google_gmail") else "—"),
            ("Contacts", "✅" if health.get("google_contacts") else "—"),
        ]
        for name, status in integrations:
            st.sidebar.markdown(f"· **{name}** · {status}")
    except Exception as exc:
        st.sidebar.error(f"API offline: {exc}")

    st.sidebar.markdown("---")
    st.sidebar.markdown(
        "**Workflow**\n\n"
        "1. Voice note → preview\n"
        "2. Confirm → CRM + Contacts\n"
        "3. Renewals auto-tracked\n"
        "4. Ask / Calendar / Email"
    )


render_sidebar_health()
render_header()
render_lifecycle_bar()

tab_dash, tab_note, tab_clients, tab_ask, tab_cal, tab_sheet, tab_email = st.tabs(
    [
        "📊  Dashboard",
        "🎙️  Voice / Note",
        "👥  Clients",
        "💬  Ask",
        "📅  Calendar",
        "📋  Master Sheet",
        "✉️  Email",
    ]
)

with tab_dash:
    render_dashboard(api_get)

with tab_note:
    st.markdown("### Capture")
    st.caption("Dictation: click box → **Fn twice** → speak. Preview before anything is saved.")

    note_text = st.text_area(
        "Note / transcript",
        height=150,
        placeholder=(
            "Met Amit today. 50L term cover, policy POL-99887 renewal 2026-07-15. "
            "Send email to amit@example.com. Schedule review June 22 12:30pm."
        ),
        key="note_input",
    )

    sync_contacts = st.checkbox("Sync client to Google Contacts on save", value=True)

    col_preview, col_clear = st.columns([1, 1])
    with col_preview:
        preview_clicked = st.button("Preview extraction", type="primary", use_container_width=True)
    with col_clear:
        if st.button("Clear preview", use_container_width=True):
            st.session_state.pop("note_preview", None)
            st.rerun()

    if preview_clicked:
        if not note_text.strip():
            st.warning("Enter a note first.")
        else:
            with st.spinner("Extracting with AI…"):
                try:
                    preview = api_post("/note/preview", {"text": note_text.strip()})
                    st.session_state["note_preview"] = preview
                    st.session_state["note_preview_text"] = note_text.strip()
                except Exception as exc:
                    st.error(str(exc))

    if st.session_state.get("note_preview"):
        preview = st.session_state["note_preview"]
        if st.session_state.get("note_preview_text") != note_text.strip():
            st.warning("Note changed since preview — click **Preview extraction** again.")
        else:
            render_note_preview(preview)
            if st.button("Confirm & save to CRM", type="primary", use_container_width=True):
                with st.spinner("Saving…"):
                    try:
                        result = api_post(
                            "/note/confirm",
                            {
                                "text": note_text.strip(),
                                "sync_contacts": sync_contacts,
                            },
                        )
                        st.success(result.get("message", "Saved"))
                        upd = result.get("updates") or {}
                        if upd.get("calendar_action"):
                            st.info(f"**Calendar:** {upd['calendar_action']}")
                        if upd.get("email_sent"):
                            st.info(f"**Email sent** to `{upd.get('email_to')}`")
                        if upd.get("google_contact_synced"):
                            st.info("**Google Contacts** updated.")
                        st.session_state.pop("note_preview", None)
                        st.session_state.pop("note_preview_text", None)
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

with tab_clients:
    render_clients_crm(api_get, api_patch, api_post)

with tab_ask:
    st.markdown("### Ask your master dataset")
    question = st.text_input(
        "Question",
        placeholder="Who needs follow-up? Any renewals due? What did I discuss with Amit?",
    )
    if st.button("Ask", type="primary"):
        if question.strip():
            with st.spinner("Thinking…"):
                try:
                    result = api_post("/ask", {"question": question.strip()})
                    st.markdown(result.get("answer", ""))
                    if result.get("sources"):
                        st.caption("Sources: " + ", ".join(result["sources"]))
                except Exception as exc:
                    st.error(str(exc))

with tab_cal:
    render_calendar_tab(api_get, api_post)

with tab_sheet:
    render_sheet_tab(api_get)

with tab_email:
    st.markdown("### Gmail")
    sender = os.getenv("GOOGLE_SENDER_EMAIL", "mehtakapil@gmail.com")
    st.caption(f"From **{sender}** · manual send here · voice notes email on confirm-save")

    email_to = st.text_input("To", placeholder="client@example.com")
    email_subject = st.text_input("Subject", placeholder="Follow-up on your quote")
    email_body = st.text_area("Message", height=160)

    if st.button("Send email", type="primary"):
        if not email_to.strip() or not email_subject.strip() or not email_body.strip():
            st.warning("Fill in all fields.")
        else:
            with st.spinner("Sending…"):
                try:
                    result = api_post(
                        "/email",
                        {
                            "to": email_to.strip(),
                            "subject": email_subject.strip(),
                            "body": email_body.strip(),
                        },
                        timeout=60.0,
                    )
                    st.success(result.get("message", "Sent"))
                except Exception as exc:
                    st.error(str(exc))
