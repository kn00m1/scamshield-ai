"""
Live Sessions — Real-time session feed with auto-refresh.

Improvements:
- #1: All 11 evidence types displayed
- #5: Conversation transcript view
"""

import streamlit as st
import pandas as pd
from streamlit_autorefresh import st_autorefresh

import sys, os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils.auth import require_auth
from utils.firestore_client import fetch_all_sessions, fetch_session, fetch_conversation
from utils.charts import ALL_EVIDENCE_FIELDS
from utils.display import render_conversation, render_evidence, render_session_metadata

st.set_page_config(page_title="Live Sessions", page_icon="📡", layout="wide")
require_auth()

# Auto-refresh every 20 seconds (cache TTL=30s, most refreshes hit cache)
st_autorefresh(interval=20_000, key="sessions_refresh")

st.title("📡 Live Sessions")

# Fetch sessions
sessions = fetch_all_sessions()

if not sessions:
    st.info("No sessions found. Waiting for incoming scam messages...")
    st.stop()

# Summary metrics
col1, col2, col3, col4 = st.columns(4)
active = [s for s in sessions if s.get("state") != "EXTRACTION_SUCCESS"]
callbacks = [s for s in sessions if s.get("callback_sent")]
avg_confidence = sum(s.get("confidence", 0) for s in sessions) / len(sessions)
total_messages = sum(s.get("message_count", 0) for s in sessions)

col1.metric("Total Sessions", len(sessions))
col2.metric("Active", len(active))
col3.metric("Callbacks Sent", len(callbacks))
col4.metric("Avg Confidence", f"{avg_confidence:.1%}")

st.markdown("---")

# State color mapping
STATE_EMOJI = {
    "INITIAL": "🔴",
    "ENGAGING": "🟡",
    "COMPLIANT": "🔵",
    "EXTRACTING": "🟣",
    "EXTRACTION_SUCCESS": "🟢",
}

# Build table data — count ALL evidence types (#1)
table_data = []
for s in sessions:
    state = s.get("state", "INITIAL")
    evidence = s.get("extracted_evidence", {})
    evidence_count = sum(
        len(evidence.get(k, []))
        for k in ALL_EVIDENCE_FIELDS
    )
    table_data.append(
        {
            "Status": STATE_EMOJI.get(state, "⚪"),
            "Session ID": s.get("guvi_session_id", s.get("doc_id", ""))[:20],
            "Source": s.get("source", "guvi"),
            "Scam Type": s.get("scam_type", "—") or "—",
            "Confidence": f"{s.get('confidence', 0):.0%}",
            "Messages": s.get("message_count", 0),
            "Persona": s.get("persona", "—") or "—",
            "Strategy": s.get("strategy_state", "—") or "—",
            "Evidence": evidence_count,
            "Callback": "✅" if s.get("callback_sent") else "—",
            "Last Activity": s.get("updated_at", "—"),
            "doc_id": s.get("doc_id", ""),
        }
    )

df = pd.DataFrame(table_data)

# Filters
filter_col1, filter_col2 = st.columns(2)
with filter_col1:
    states = ["All"] + sorted(set(s.get("state", "INITIAL") for s in sessions))
    selected_state = st.selectbox("Filter by State", states)
with filter_col2:
    source_filter = st.selectbox("Filter by Source", ["All", "GUVI", "Testing"])

if selected_state != "All":
    emoji = STATE_EMOJI.get(selected_state, "⚪")
    df = df[df["Status"] == emoji]
if source_filter != "All":
    df = df[df["Source"] == source_filter.lower()]

# Display table (without internal columns)
st.dataframe(
    df.drop(columns=["doc_id", "Source"]),
    use_container_width=True,
    hide_index=True,
    height=400,
)

st.markdown("---")

# Session detail view
st.subheader("Session Detail")
session_ids = [s.get("doc_id", "") for s in sessions]
session_labels = [
    f"{s.get('guvi_session_id', s.get('doc_id', ''))[:20]} ({s.get('scam_type', '?')})"
    for s in sessions
]

if session_labels:
    selected_label = st.selectbox("Select a session", session_labels)
    selected_idx = session_labels.index(selected_label)
    selected_doc_id = session_ids[selected_idx]

    detail = fetch_session(selected_doc_id)
    if detail:
        render_session_metadata(detail)

        # ── Conversation Transcript (#5) ──────────────────────────────
        st.markdown("#### Conversation Transcript")
        render_conversation(detail.get("conversation_history", []))

        # ── Evidence (all 11 types — #1) ──────────────────────────────
        st.markdown("#### Extracted Evidence")
        render_evidence(detail.get("extracted_evidence", {}))

        # Raw data expander
        with st.expander("Raw Session Data"):
            st.json(detail)

st.markdown("---")
st.caption("Auto-refreshes every 20 seconds")
