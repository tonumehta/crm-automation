"""CRM Automation UI theme — CSS + native Streamlit header helpers."""

_CSS_RULES = """
.main .block-container { padding-top: 1.2rem; max-width: 1280px; }

section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0a1628 0%, #132238 100%) !important;
}
section[data-testid="stSidebar"] [data-testid="stMarkdown"] p,
section[data-testid="stSidebar"] [data-testid="stMarkdown"] li,
section[data-testid="stSidebar"] label {
    color: #e2e8f0 !important;
}

.stTabs [data-baseweb="tab-list"] {
    gap: 0.6rem !important;
    background: #e2e8f0 !important;
    padding: 0.55rem 0.65rem !important;
    border-radius: 14px !important;
    border: 1px solid #cbd5e1 !important;
    min-height: 3.25rem !important;
}

.stTabs [data-baseweb="tab-list"] button[data-baseweb="tab"],
.stTabs [data-baseweb="tab"] {
    height: auto !important;
    min-height: 2.75rem !important;
    padding: 0.65rem 1.35rem !important;
    font-size: 1.05rem !important;
    font-weight: 600 !important;
    line-height: 1.3 !important;
    border-radius: 10px !important;
    color: #475569 !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    white-space: nowrap !important;
}

.stTabs [data-baseweb="tab-list"] button[aria-selected="true"],
.stTabs [aria-selected="true"] {
    background: #2563eb !important;
    color: #ffffff !important;
    border-color: #1d4ed8 !important;
    box-shadow: 0 4px 14px rgba(37, 99, 235, 0.4) !important;
}

.stTabs [data-baseweb="tab-list"] button[aria-selected="false"]:hover,
.stTabs [data-baseweb="tab"]:hover:not([aria-selected="true"]) {
    background: #ffffff !important;
    color: #1e293b !important;
    border-color: #cbd5e1 !important;
}

.stTabs [data-baseweb="tab-border"],
.stTabs [data-baseweb="tab-highlight"] {
    display: none !important;
}

.stTabs [data-baseweb="tab-panel"] {
    padding-top: 1.25rem !important;
}

div[data-testid="stMetric"] {
    background: white; border: 1px solid #e2e8f0; border-radius: 12px;
    padding: 0.75rem 1rem; box-shadow: 0 2px 8px rgba(15,23,42,0.04);
}

.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #1d4ed8, #2563eb) !important;
    border: none !important; border-radius: 10px !important; font-weight: 600 !important;
}

div[data-testid="stVerticalBlockBorderWrapper"] {
    border-radius: 14px !important;
    box-shadow: 0 2px 12px rgba(15,23,42,0.04);
}
"""

LIFECYCLE_STEPS = [
    ("Capture", "Voice → CRM"),
    ("Qualify", "Lead → Prospect"),
    ("Advise", "Proposals"),
    ("Service", "Policies"),
    ("Retain", "Renewals"),
]


def inject_theme() -> None:
    import streamlit as st

    st.markdown(f"<style>{_CSS_RULES}</style>", unsafe_allow_html=True)


def render_header() -> None:
    import streamlit as st

    st.markdown("# CRM Automation")
    st.caption(
        "Voice-first CRM — insurance, investments & financial planning"
    )
    b1, b2, b3 = st.columns(3)
    b1.info("Voice-first CRM")
    b2.info("Google Cloud sync")
    b3.info("CRM Automation")


def render_lifecycle_bar() -> None:
    import streamlit as st

    cols = st.columns(len(LIFECYCLE_STEPS))
    for col, (name, desc) in zip(cols, LIFECYCLE_STEPS):
        with col:
            st.markdown(f"**{name}**")
            st.caption(desc)
