"""
Intelligence — Cross-session scammer network view.

Improvements:
- #7: Force-directed network graph (via networkx spring_layout)
"""

import streamlit as st
import pandas as pd

import sys, os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils.auth import require_auth
from utils.firestore_client import fetch_all_evidence
from utils.charts import evidence_network_graph

st.set_page_config(page_title="Intelligence", page_icon="🕵️", layout="wide")
require_auth()

st.title("🕵️ Cross-Session Intelligence")

evidence = fetch_all_evidence()

if not evidence:
    st.info("No evidence indexed yet. Intelligence view requires cross-session evidence data.")
    st.stop()

# Known scammer profiles: evidence seen in 2+ sessions
known_scammers = [e for e in evidence if e.get("total_occurrences", 0) > 1]

# Summary metrics
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Evidence Items", len(evidence))
col2.metric("Known Scammers", len(known_scammers))
unique_sessions = set()
for e in known_scammers:
    unique_sessions.update(e.get("sessions", []))
col3.metric("Linked Sessions", len(unique_sessions))
scam_types_seen = set()
for e in known_scammers:
    scam_types_seen.update(e.get("scam_types", []))
col4.metric("Scam Types Linked", len(scam_types_seen))

st.markdown("---")

# Network graph (#7 — force-directed with hover tooltips)
st.subheader("Evidence-Session Network")
st.markdown(
    "Evidence items (**diamonds**, colored by type) connected to sessions (**circles**). "
    "Larger nodes = more connections. Hover for details."
)

# Only show multi-session evidence for the network graph to keep it readable
multi_session = [e for e in evidence if len(e.get("sessions", [])) > 1]
if multi_session:
    st.plotly_chart(evidence_network_graph(multi_session), use_container_width=True)
else:
    st.info("No evidence shared across multiple sessions yet. Network graph appears when scammers reuse identifiers.")

st.markdown("---")

# Known scammer profiles
st.subheader("Known Scammer Profiles")
if known_scammers:
    for scammer in sorted(known_scammers, key=lambda x: x.get("total_occurrences", 0), reverse=True):
        sessions_list = scammer.get("sessions", [])
        scam_types = scammer.get("scam_types", [])
        with st.expander(
            f"{'⚠️' * min(scammer.get('total_occurrences', 1), 3)} "
            f"{scammer.get('type', '').upper()}: {scammer.get('value', '')} "
            f"— {scammer.get('total_occurrences', 0)} occurrences across {len(sessions_list)} sessions"
        ):
            detail_col1, detail_col2 = st.columns(2)
            with detail_col1:
                st.markdown(f"**Type:** {scammer.get('type', '').upper()}")
                st.markdown(f"**Value:** `{scammer.get('value', '')}`")
                st.markdown(f"**Total Occurrences:** {scammer.get('total_occurrences', 0)}")
                st.markdown(f"**First Seen:** {scammer.get('first_seen', '—')}")
                st.markdown(f"**Last Seen:** {scammer.get('last_seen', '—')}")
            with detail_col2:
                st.markdown(f"**Scam Types:** {', '.join(scam_types) if scam_types else '—'}")
                st.markdown("**Sessions:**")
                for sess in sessions_list:
                    st.code(sess)
else:
    st.info("No repeat offenders detected yet.")

st.markdown("---")

# Scam type correlation
st.subheader("Scam Type Correlation")
st.markdown("Which scam types share evidence (scammers running multiple scam types).")

correlation_data = {}
for e in evidence:
    types = e.get("scam_types", [])
    if len(types) > 1:
        for t in types:
            if t not in correlation_data:
                correlation_data[t] = set()
            correlation_data[t].update(t2 for t2 in types if t2 != t)

if correlation_data:
    rows = []
    for scam_type, linked_types in correlation_data.items():
        rows.append(
            {
                "Scam Type": scam_type,
                "Linked Scam Types": ", ".join(sorted(linked_types)),
                "Links": len(linked_types),
            }
        )
    df = pd.DataFrame(rows).sort_values("Links", ascending=False)
    st.dataframe(df, use_container_width=True, hide_index=True)
else:
    st.info("No cross-type correlations found yet. This appears when scammers use the same identifiers across different scam types.")
