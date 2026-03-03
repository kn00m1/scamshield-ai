"""
ScamShield AI — Real-Time Dashboard

Main entry point. Run with:
    streamlit run dashboard/app.py
"""

import pandas as pd
import streamlit as st

from utils.auth import require_auth
from utils.charts import ALL_EVIDENCE_FIELDS
from utils.firestore_client import fetch_all_sessions

st.set_page_config(
    page_title="ScamShield AI Dashboard",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)
require_auth()

st.title("ScamShield AI Dashboard")
st.markdown("Real-time monitoring for the AI honeypot system.")

# ── Live Summary Metrics ─────────────────────────────────────────────
sessions = fetch_all_sessions()

if sessions:
    active = [s for s in sessions if s.get("state") != "EXTRACTION_SUCCESS"]
    callbacks = [s for s in sessions if s.get("callback_sent")]
    avg_confidence = sum(s.get("confidence", 0) for s in sessions) / len(sessions)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Sessions", len(sessions))
    m2.metric("Active", len(active))
    m3.metric("Callbacks Sent", len(callbacks))
    m4.metric("Avg Confidence", f"{avg_confidence:.1%}")

st.markdown("---")

# ── Pages ─────────────────────────────────────────────────────────────
st.markdown("### Pages")
st.markdown(
    """
- **Testing** — Interactive chat to send scam messages and see honeypot responses
- **Live Sessions** — Active sessions with real-time updates and conversation transcripts
- **Evidence Explorer** — Search and filter all 11 evidence types
- **Analytics** — Session funnel, evidence yield, scam type distribution
- **Intelligence** — Force-directed network graph of cross-session evidence
- **Persona Analytics** — *(Coming Soon)* Persona effectiveness metrics
- **Campaigns & Reports** — *(Coming Soon)* Campaign detection, alerts, report export
- **Engagement Depth** — *(Coming Soon)* Strategy transition visualization
"""
)

# ── Recent Activity ───────────────────────────────────────────────────
if sessions:
    st.markdown("### Recent Activity")

    STATE_EMOJI = {
        "INITIAL": "🔴",
        "ENGAGING": "🟡",
        "COMPLIANT": "🔵",
        "EXTRACTING": "🟣",
        "EXTRACTION_SUCCESS": "🟢",
    }

    table_data = []
    for s in sessions[:5]:
        state = s.get("state", "INITIAL")
        evidence = s.get("extracted_evidence", {})
        evidence_count = sum(len(evidence.get(k, [])) for k in ALL_EVIDENCE_FIELDS)
        table_data.append(
            {
                "Status": STATE_EMOJI.get(state, "⚪"),
                "Session ID": s.get("guvi_session_id", s.get("doc_id", ""))[:20],
                "Scam Type": s.get("scam_type", "—") or "—",
                "Confidence": f"{s.get('confidence', 0):.0%}",
                "Messages": s.get("message_count", 0),
                "Evidence": evidence_count,
                "Callback": "✅" if s.get("callback_sent") else "—",
            }
        )

    df = pd.DataFrame(table_data)
    st.dataframe(df, use_container_width=True, hide_index=True)

st.markdown("---")
st.caption("ScamShield AI — GUVI India AI Impact Buildathon")
