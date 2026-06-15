"""Calendar and Google Sheet views for Streamlit."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components


def _format_event_time(start: str) -> str:
    if not start:
        return "—"
    if "T" in start:
        try:
            dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
            return dt.strftime("%a %b %d · %I:%M %p")
        except ValueError:
            return start[:16].replace("T", " ")
    return start


def render_calendar_tab(api_get, api_post) -> None:
    st.markdown("### Your schedule")
    days = st.selectbox("Show upcoming", [7, 14, 30, 60], index=2, format_func=lambda d: f"{d} days")

    try:
        payload = api_get(f"/calendar/events?days_ahead={days}")
        events = payload.get("events") or []
    except Exception as exc:
        st.error(f"Could not load calendar events: {exc}")
        events = []

    if events:
        rows = [
            {
                "When": _format_event_time(e.get("start")),
                "Event": e.get("summary", "(no title)"),
            }
            for e in events
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        st.caption(f"{len(events)} event(s) in the next {days} days")
    else:
        st.info("No upcoming events — use a voice note or command below to schedule one.")

    st.markdown("---")
    st.markdown("#### Calendar view")
    st.caption("Embedded Google Calendar (same account as your OAuth login).")

    try:
        sheet_meta = api_get("/crm/sheet")
        embed = sheet_meta.get("calendar_embed_url")
        if embed:
            components.iframe(embed, height=480, scrolling=True)
        else:
            st.caption("Connect Google Calendar to see the embedded view.")
    except Exception:
        st.caption("Calendar embed unavailable — use the event list above or open Google Calendar.")

    st.markdown("---")
    st.markdown("#### Voice / text command")
    cal_cmd = st.text_input(
        "Command",
        placeholder="Meetings in June 2026 / Schedule call Friday 11am",
        key="cal_cmd",
    )
    if st.button("Run calendar command", type="primary", key="cal_run"):
        if cal_cmd.strip():
            with st.spinner("Processing…"):
                try:
                    result = api_post("/calendar", {"text": cal_cmd.strip()})
                    st.markdown(result.get("answer", ""))
                except Exception as exc:
                    st.error(str(exc))


def render_sheet_tab(api_get) -> None:
    st.markdown("### Master CRM sheet")
    try:
        meta = api_get("/crm/sheet")
    except Exception as exc:
        st.error(f"Could not load sheet: {exc}")
        st.caption("Set `CRM_BACKEND=google` and `GOOGLE_SHEET_ID` in `.env`.")
        return

    counts = meta.get("counts") or {}
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Clients", counts.get("clients", 0))
    c2.metric("Interactions", counts.get("interactions", 0))
    c3.metric("Tasks", counts.get("tasks", 0))
    c4.metric("Policies", counts.get("policies", 0))

    url = meta.get("url", "")
    if url:
        st.link_button("Open full sheet in Google Sheets ↗", url, use_container_width=True)

    view_mode = st.radio(
        "View",
        ["Embedded sheet", "Table view (from API)"],
        horizontal=True,
    )

    if view_mode == "Embedded sheet":
        st.caption("Live Google Sheet — edits here sync with the CRM backend.")
        embed = meta.get("embed_url")
        if embed:
            components.iframe(embed, height=620, scrolling=True)
        else:
            st.warning("No embed URL configured.")
    else:
        tabs = meta.get("tabs") or {}
        tab_names = ["Clients", "Interactions", "Tasks", "Policies"]
        keys = ["clients", "interactions", "tasks", "policies"]
        sub = st.tabs(tab_names)
        for pane, key in zip(sub, keys):
            with pane:
                rows = tabs.get(key) or []
                if rows:
                    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
                else:
                    st.caption(f"No rows in **{key}** yet.")
