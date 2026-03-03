"""
Evidence Explorer — Search and filter extracted evidence across sessions.

Improvements:
- #1: All evidence types in metrics and filters (ifsc, crypto, aadhaar, pan, amount)
- #2: Clickable metric buttons to filter by evidence type
"""

import os
import sys

import pandas as pd
import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils.auth import require_auth
from utils.firestore_client import fetch_all_evidence

st.set_page_config(page_title="Evidence Explorer", page_icon="🔍", layout="wide")
require_auth()

st.title("🔍 Evidence Explorer")

evidence = fetch_all_evidence()

if not evidence:
    st.info("No evidence indexed yet. Evidence appears after sessions extract UPIs, bank accounts, etc.")
    st.stop()

# All evidence type definitions (#1)
EVIDENCE_TYPES = {
    "upi":     "UPI IDs",
    "bank":    "Bank Accounts",
    "phone":   "Phone Numbers",
    "email":   "Email Addresses",
    "ifsc":    "IFSC Codes",
    "crypto":  "Crypto Wallets",
    "aadhaar": "Aadhaar Numbers",
    "pan":     "PAN Numbers",
    "amount":  "Amounts",
}

# Summary metrics — count per type
type_counts = {}
for ev_type, label in EVIDENCE_TYPES.items():
    type_counts[ev_type] = len([e for e in evidence if e.get("type") == ev_type])

# ── Clickable filter buttons (#2) ────────────────────────────────────
if "evidence_type_filter" not in st.session_state:
    st.session_state.evidence_type_filter = "All"

# Core types row
col1, col2, col3, col4, col5 = st.columns(5)

core_types = [
    (col1, "upi", "UPI IDs"),
    (col2, "bank", "Bank Accounts"),
    (col3, "phone", "Phone Numbers"),
    (col4, "email", "Email Addresses"),
    (col5, "All", "Show All"),
]

for col, ev_type, label in core_types:
    with col:
        is_active = st.session_state.evidence_type_filter == ev_type
        count = type_counts.get(ev_type, 0) if ev_type != "All" else len(evidence)
        btn_type = "primary" if is_active else "secondary"
        btn_label = f"{label}: {count}" if ev_type != "All" else f"All: {len(evidence)}"
        if st.button(btn_label, key=f"btn_{ev_type}", use_container_width=True, type=btn_type):
            if is_active and ev_type != "All":
                st.session_state.evidence_type_filter = "All"
            else:
                st.session_state.evidence_type_filter = ev_type
            st.rerun()

# Extended types row (only show types that have data)
extended_types = ["ifsc", "crypto", "aadhaar", "pan", "amount"]
extended_with_data = [t for t in extended_types if type_counts.get(t, 0) > 0]
if extended_with_data:
    ext_cols = st.columns(len(extended_with_data))
    for col, ev_type in zip(ext_cols, extended_with_data):
        with col:
            is_active = st.session_state.evidence_type_filter == ev_type
            btn_type = "primary" if is_active else "secondary"
            btn_label = f"{EVIDENCE_TYPES[ev_type]}: {type_counts[ev_type]}"
            if st.button(btn_label, key=f"btn_{ev_type}", use_container_width=True, type=btn_type):
                if is_active:
                    st.session_state.evidence_type_filter = "All"
                else:
                    st.session_state.evidence_type_filter = ev_type
                st.rerun()

st.markdown("---")

# Filters — include all evidence types (#1)
filter_col1, filter_col2, filter_col3 = st.columns(3)
with filter_col1:
    filter_options = ["All"] + list(EVIDENCE_TYPES.keys())
    # Sync selectbox with button state
    current_idx = filter_options.index(st.session_state.evidence_type_filter) \
        if st.session_state.evidence_type_filter in filter_options else 0
    type_filter = st.selectbox(
        "Filter by Type",
        filter_options,
        index=current_idx,
        format_func=lambda x: "All Types" if x == "All" else EVIDENCE_TYPES.get(x, x),
        key="evidence_selectbox",
    )
    # Sync selectbox back to session state
    if type_filter != st.session_state.evidence_type_filter:
        st.session_state.evidence_type_filter = type_filter
        st.rerun()
with filter_col2:
    search_query = st.text_input("Search by value", placeholder="e.g., scammer@upi")
with filter_col3:
    source_filter = st.selectbox("Filter by Source", ["All", "GUVI", "Testing"], key="evidence_source")

# Apply filters
filtered = evidence
if type_filter != "All":
    filtered = [e for e in filtered if e.get("type") == type_filter]
if search_query:
    query_lower = search_query.lower()
    filtered = [e for e in filtered if query_lower in e.get("value", "").lower()]
if source_filter != "All":
    source_val = source_filter.lower()
    filtered = [e for e in filtered if e.get("source", "guvi") == source_val]

# Highlight repeat offenders
repeat_offenders = [e for e in filtered if e.get("total_occurrences", 0) > 1]
if repeat_offenders:
    st.warning(f"⚠️ {len(repeat_offenders)} evidence items seen in multiple sessions (repeat offenders)")

# Build table
table_data = []
for e in filtered:
    sessions_list = e.get("sessions", [])
    table_data.append(
        {
            "Type": e.get("type", "").upper(),
            "Value": e.get("value", ""),
            "Sessions": len(sessions_list),
            "Occurrences": e.get("total_occurrences", 1),
            "Scam Types": ", ".join(e.get("scam_types", [])),
            "First Seen": e.get("first_seen", "—"),
            "Last Seen": e.get("last_seen", "—"),
            "Repeat": "⚠️" if e.get("total_occurrences", 0) > 1 else "",
        }
    )

df = pd.DataFrame(table_data)

if df.empty:
    st.info("No evidence matches your filters.")
else:
    st.dataframe(df, use_container_width=True, hide_index=True, height=400)

    # CSV export
    csv = df.to_csv(index=False)
    st.download_button(
        "Download as CSV",
        csv,
        file_name="scamshield_evidence.csv",
        mime="text/csv",
    )

# Detail view for repeat offenders
if repeat_offenders:
    st.markdown("---")
    st.subheader("Repeat Offender Details")
    for e in repeat_offenders:
        with st.expander(f"{e.get('type', '').upper()}: {e.get('value', '')} ({e.get('total_occurrences', 0)} occurrences)"):
            st.markdown(f"**Scam Types:** {', '.join(e.get('scam_types', []))}")
            st.markdown(f"**First Seen:** {e.get('first_seen', '—')}")
            st.markdown(f"**Last Seen:** {e.get('last_seen', '—')}")
            st.markdown("**Sessions:**")
            for sess in e.get("sessions", []):
                st.code(sess)
