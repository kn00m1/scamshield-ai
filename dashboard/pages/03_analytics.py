"""
Analytics — Charts, statistics, and funnel metrics across all sessions.

Improvements:
- #1: All evidence types in "sessions w/ evidence" metric
- #4: Session funnel, evidence yield bar, derived success metrics
"""

import streamlit as st

import sys, os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils.auth import require_auth
from utils.firestore_client import fetch_all_sessions
from utils.charts import (
    ALL_EVIDENCE_FIELDS,
    scam_type_pie,
    confidence_histogram,
    messages_histogram,
    strategy_state_bar,
    session_timeline,
    session_funnel,
    evidence_yield_bar,
)

st.set_page_config(page_title="Analytics", page_icon="📊", layout="wide")
require_auth()

st.title("📊 Analytics")

all_sessions = fetch_all_sessions()

if not all_sessions:
    st.info("No sessions found. Analytics will appear once sessions are created.")
    st.stop()

# ── Source filter (default: GUVI to exclude test data from metrics) ───
source_filter = st.selectbox(
    "Source", ["GUVI", "Testing", "All"],
    help="Filter sessions by source. Defaults to GUVI to keep analytics accurate.",
)
if source_filter == "All":
    sessions = all_sessions
else:
    source_val = source_filter.lower()
    sessions = [s for s in all_sessions if s.get("source", "guvi") == source_val]

if not sessions:
    st.info(f"No {source_filter} sessions found.")
    st.stop()

# ── Top-level metrics ─────────────────────────────────────────────────
col1, col2, col3, col4, col5, col6 = st.columns(6)

# ── Single-pass aggregation ───────────────────────────────────────────
total = len(sessions)
callbacks = 0
sum_conf = 0.0
total_msgs = 0
high_value = 0
evidence_sessions = 0
extraction_success = 0
msgs_to_first_evidence = []

for s in sessions:
    if s.get("callback_sent"):
        callbacks += 1
    sum_conf += s.get("confidence", 0)
    msg_count = s.get("message_count", 0)
    total_msgs += msg_count
    if s.get("high_value_extracted"):
        high_value += 1
    ev = s.get("extracted_evidence", {})
    if any(ev.get(k) for k in ALL_EVIDENCE_FIELDS):
        evidence_sessions += 1
    if s.get("state") == "EXTRACTION_SUCCESS":
        extraction_success += 1
    if ev.get("upiIds") or ev.get("bankAccounts"):
        msgs_to_first_evidence.append(msg_count)

avg_conf = sum_conf / total

col1.metric("Total Sessions", total)
col2.metric("Callbacks Sent", f"{callbacks} ({callbacks / total:.0%})")
col3.metric("Avg Confidence", f"{avg_conf:.1%}")
col4.metric("Total Messages", total_msgs)
col5.metric("High-Value Extractions", high_value)
col6.metric("Sessions w/ Evidence", f"{evidence_sessions} ({evidence_sessions / total:.0%})")

st.markdown("---")

# ── Session Funnel (#4) ───────────────────────────────────────────────
st.subheader("Session Funnel")
st.markdown("How sessions progress through the pipeline — from received to callback sent.")

funnel_col, metrics_col = st.columns([3, 2])

with funnel_col:
    st.plotly_chart(session_funnel(sessions), use_container_width=True)

with metrics_col:
    avg_msgs = total_msgs / total if total else 0
    avg_msgs_to_evidence = (
        sum(msgs_to_first_evidence) / len(msgs_to_first_evidence)
        if msgs_to_first_evidence else 0
    )

    st.markdown("#### Success Metrics")
    st.metric("Extraction Success Rate", f"{extraction_success / total:.0%}" if total else "—")
    st.metric("Callback Rate", f"{callbacks / total:.0%}" if total else "—")
    st.metric("Avg Messages/Session", f"{avg_msgs:.1f}")
    st.metric("Avg Messages to First Evidence", f"{avg_msgs_to_evidence:.1f}" if avg_msgs_to_evidence else "—")

st.markdown("---")

# ── Evidence Yield (#4) ──────────────────────────────────────────────
st.subheader("Evidence Yield by Type")
st.markdown("How many sessions yielded each evidence type.")
st.plotly_chart(evidence_yield_bar(sessions), use_container_width=True)

st.markdown("---")

# ── Charts row 1 ─────────────────────────────────────────────────────
chart_col1, chart_col2 = st.columns(2)

with chart_col1:
    st.subheader("Scam Type Distribution")
    st.plotly_chart(scam_type_pie(sessions), use_container_width=True)

with chart_col2:
    st.subheader("Confidence Score Distribution")
    st.plotly_chart(confidence_histogram(sessions), use_container_width=True)

# Charts row 2
chart_col3, chart_col4 = st.columns(2)

with chart_col3:
    st.subheader("Messages per Session")
    st.plotly_chart(messages_histogram(sessions), use_container_width=True)

with chart_col4:
    st.subheader("Strategy State Distribution")
    st.plotly_chart(strategy_state_bar(sessions), use_container_width=True)

# Timeline
st.markdown("---")
st.subheader("Session Timeline")
st.plotly_chart(session_timeline(sessions), use_container_width=True)
