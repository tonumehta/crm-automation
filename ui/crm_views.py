"""Professional CRM dashboard and client views — Streamlit-native rendering."""

from __future__ import annotations

import pandas as pd
import streamlit as st

STAGE_EMOJI = {
    "Lead": "⚪",
    "Prospect": "🔵",
    "Active": "🟢",
    "Review": "🟡",
    "Lapsed": "🔴",
}


def render_dashboard(api_get) -> None:
    try:
        data = api_get("/crm/dashboard")
    except Exception as exc:
        st.error(f"Could not load dashboard: {exc}")
        return

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Clients", data.get("client_count", 0))
    c2.metric("Policies", data.get("policy_count", 0))
    c3.metric("In force", data.get("in_force_policies", 0))
    c4.metric("Open tasks", data.get("open_tasks", 0))
    c5.metric("Overdue", data.get("overdue_tasks", 0))

    renewals = data.get("renewal_alerts") or []
    if renewals:
        with st.container(border=True):
            st.markdown("#### Policy renewals — next 30 days")
            for r in renewals[:6]:
                msg = (
                    f"**{r.get('client_name') or '—'}** · {r.get('product_type', 'Policy')} · "
                    f"renews **{r.get('renewal_date')}** ({r.get('days_until')} days)"
                )
                if r.get("urgency") == "critical":
                    st.error(msg)
                else:
                    st.warning(msg)

    left, right = st.columns(2)

    with left:
        with st.container(border=True):
            st.markdown("#### Pipeline")
            pipeline = data.get("pipeline") or {}
            stages = data.get("pipeline_stages") or list(pipeline.keys())
            if pipeline and max(pipeline.values() or [0]) > 0:
                df = pd.DataFrame(
                    {"Stage": stages, "Count": [pipeline.get(s, 0) for s in stages]}
                )
                st.bar_chart(df.set_index("Stage"))
            else:
                st.caption("Add voice notes with client names to populate your pipeline.")

        follow_ups = data.get("follow_ups_due") or []
        overdue = data.get("overdue_tasks", 0)
        if follow_ups or overdue:
            with st.container(border=True):
                st.markdown("#### Needs attention")
                for c in follow_ups[:5]:
                    st.markdown(f"📌 **{c.get('name')}** — follow up by {c.get('next_follow_up')}")
                if overdue:
                    st.markdown(f"⏰ **{overdue} overdue task(s)** — see Clients → Tasks")

    with right:
        with st.container(border=True):
            st.markdown("#### Recent activity")
            activity = data.get("recent_activity") or []
            if not activity:
                st.caption("Activity timeline fills after you save voice notes.")
            for item in activity[:8]:
                itype = item.get("type", "Note")
                name = item.get("client_name") or "—"
                summary = (item.get("summary") or "")[:100]
                st.markdown(f"**{item.get('date')}** · {itype} · {name}")
                st.caption(summary)


def render_clients_crm(api_get, api_patch, api_post) -> None:
    try:
        data = api_get("/crm/dashboard")
    except Exception as exc:
        st.error(f"Could not load CRM: {exc}")
        return

    col_a, col_b = st.columns([3, 1])
    with col_b:
        if st.button("Sync all to Google Contacts", use_container_width=True):
            with st.spinner("Syncing…"):
                try:
                    result = api_post("/crm/contacts/sync")
                    st.success(result.get("message", "Synced"))
                except Exception as exc:
                    st.error(str(exc))

    clients = data.get("clients") or []
    interactions = data.get("interactions") or data.get("recent_activity") or []
    tasks = data.get("tasks") or []

    if not clients:
        st.warning(
            "No clients in the master sheet yet — notes without a client name only save "
            "interactions/tasks. Use **Voice / Note** with names like *Met Amit today*."
        )
        if interactions or tasks:
            sub_empty = st.tabs(["Recent interactions", "Open tasks"])
            with sub_empty[0]:
                if interactions:
                    st.dataframe(
                        pd.DataFrame(interactions),
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.caption("No interactions yet.")
            with sub_empty[1]:
                _render_tasks(tasks, api_post)
        return

    search = st.text_input("Search clients", placeholder="Name, email, product…")
    if search:
        q = search.lower()
        clients = [
            c
            for c in clients
            if q in (c.get("name") or "").lower()
            or q in (c.get("email") or "").lower()
            or any(q in str(p).lower() for p in (c.get("products") or []))
        ]

    tab_pipeline, tab_list, tab_tasks, tab_policies = st.tabs(
        ["Pipeline", "Client list", "Tasks", "Policies"]
    )

    with tab_pipeline:
        _render_pipeline(clients, api_get, api_patch)

    with tab_list:
        _render_client_list(clients, api_get, api_patch)

    with tab_tasks:
        _render_tasks(data.get("tasks") or [], api_post)

    with tab_policies:
        policies = data.get("policies") or []
        if policies:
            st.dataframe(pd.DataFrame(policies), use_container_width=True, hide_index=True)
        else:
            st.info("Mention policy numbers in notes, e.g. *POL-12345 renewal July 2026*.")


def _render_pipeline(clients: list, api_get, api_patch) -> None:
    stages = ["Lead", "Prospect", "Active", "Review", "Lapsed"]
    cols = st.columns(len(stages))
    for col, stage in zip(cols, stages):
        stage_clients = [c for c in clients if (c.get("pipeline_stage") or "Lead") == stage]
        emoji = STAGE_EMOJI.get(stage, "")
        with col:
            st.markdown(f"**{emoji} {stage}** · {len(stage_clients)}")
            for client in stage_clients[:8]:
                with st.container(border=True):
                    st.markdown(f"**{client.get('name', '—')}**")
                    st.caption(f"Follow-up: {client.get('next_follow_up') or '—'}")
                    if st.button("Open", key=f"pipe_{client.get('id')}_{stage}"):
                        st.session_state["selected_client_id"] = client.get("id")

    if st.session_state.get("selected_client_id"):
        _render_client_360(st.session_state["selected_client_id"], api_get, api_patch)


def _render_client_list(clients: list, api_get, api_patch) -> None:
    display_cols = [
        "name", "pipeline_stage", "status", "email", "phone",
        "products", "next_follow_up", "premium_or_aum", "lead_source",
    ]
    rows = []
    for c in clients:
        row = {k: c.get(k, "") for k in display_cols}
        if isinstance(row.get("products"), list):
            row["products"] = ", ".join(row["products"])
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.markdown("#### Client 360°")
    options = {f"{c.get('name')} ({c.get('id')})": c.get("id") for c in clients}
    selected = st.selectbox("Select client", [""] + list(options.keys()))
    if selected and selected in options:
        _render_client_360(options[selected], api_get, api_patch)


def _render_client_360(client_id: str, api_get, api_patch) -> None:
    try:
        detail = api_get(f"/crm/clients/{client_id}")
    except Exception as exc:
        st.error(str(exc))
        return

    client = detail.get("client") or {}
    st.markdown(f"### {client.get('name', 'Client')}")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Stage", client.get("pipeline_stage", "—"))
    m2.metric("Status", client.get("status", "—"))
    m3.metric("Next follow-up", client.get("next_follow_up") or "—")
    m4.metric("AUM / Premium", client.get("premium_or_aum") or "—")

    if client.get("google_contact_id"):
        st.caption(f"Google Contact linked")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Contact**")
        st.write(f"Email: {client.get('email') or '—'}")
        st.write(f"Phone: {client.get('phone') or '—'}")
        st.write(f"Type: {client.get('type') or '—'}")
        st.write(f"Source: {client.get('lead_source') or '—'}")
    with c2:
        st.markdown("**Move pipeline stage**")
        stages = ["Lead", "Prospect", "Active", "Review", "Lapsed"]
        current = client.get("pipeline_stage") or "Lead"
        new_stage = st.selectbox(
            "Stage",
            stages,
            index=stages.index(current) if current in stages else 0,
            key=f"stage_{client_id}",
        )
        if st.button("Update stage", key=f"btn_stage_{client_id}"):
            try:
                api_patch(f"/crm/clients/{client_id}/stage", {"pipeline_stage": new_stage})
                st.success(f"Moved to {new_stage}")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    products = client.get("products") or []
    if products:
        st.markdown("**Products / interests:** " + ", ".join(products))

    notes = client.get("notes") or ""
    if notes:
        st.markdown("**Notes**")
        st.text(notes[:2000])

    policies = detail.get("policies") or []
    if policies:
        st.markdown("**Policies**")
        st.dataframe(pd.DataFrame(policies), use_container_width=True, hide_index=True)

    tasks = detail.get("tasks") or []
    if tasks:
        st.markdown("**Open tasks**")
        for t in tasks:
            st.markdown(f"- {t.get('task')} _(due {t.get('due_date') or '—'})_")

    interactions = detail.get("interactions") or []
    if interactions:
        st.markdown("**Interaction history**")
        for i in interactions[:10]:
            st.markdown(
                f"- **{i.get('date')}** · {i.get('type')} — {i.get('summary', '')[:120]}"
            )


def _render_tasks(tasks: list, api_post) -> None:
    if not tasks:
        st.success("No open tasks — you're caught up.")
        return
    for task in tasks:
        col_a, col_b = st.columns([4, 1])
        label = f"**{task.get('client_name') or '—'}** · {task.get('task')}"
        if task.get("due_date"):
            label += f" _(due {task.get('due_date')})_"
        with col_a:
            st.markdown(label)
        with col_b:
            if st.button("Done", key=f"done_{task.get('id')}"):
                try:
                    api_post(f"/crm/tasks/{task.get('id')}/complete", {"done": True})
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))


def render_note_preview(preview: dict) -> None:
    planned = preview.get("planned_actions") or {}
    with st.container(border=True):
        st.markdown("#### Review before saving")
        for line in preview.get("summary_lines") or []:
            st.markdown(f"• {line}")

    cols = st.columns(4)
    cols[0].caption("CRM save" + (" ✅" if planned.get("save_to_crm") else ""))
    cols[1].caption("Calendar" + (" ✅" if planned.get("schedule_calendar") else " —"))
    cols[2].caption("Email" + (" ✅" if planned.get("send_email") else " —"))
    cols[3].caption("Contacts" + (" ✅" if planned.get("sync_google_contacts") else " —"))

    with st.expander("Raw extracted fields"):
        st.json(preview.get("extracted"))
