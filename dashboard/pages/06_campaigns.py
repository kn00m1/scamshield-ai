"""
Campaigns, Alerts & Reports — Operational tools.

FUTURE: Three features planned for this page:

1. Campaign View — Group sessions by shared evidence to detect scam rings.
   Sessions sharing the same UPI/phone/bank = likely same scammer or network.

2. Alert System — Highlight new high-value evidence since last visit.
   Show notifications for new UPIs, bank accounts, repeat offenders.

3. Report Generator — Export structured evidence packages per session
   for law enforcement (I4C, bank fraud departments).
"""

import sys, os

import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils.auth import require_auth

st.set_page_config(page_title="Campaigns & Reports", page_icon="📋", layout="wide")
require_auth()

st.title("📋 Campaigns, Alerts & Reports")

tab1, tab2, tab3 = st.tabs(["Campaign View", "Alerts", "Report Generator"])

with tab1:
    st.info(
        "**Coming Soon** — Campaign detection.\n\n"
        "Group sessions by shared evidence to identify coordinated scam rings. "
        "Sessions sharing the same UPI ID, phone number, or bank account "
        "are likely run by the same scammer or network.\n\n"
        "Planned features:\n"
        "- Auto-detected campaigns (clusters of linked sessions)\n"
        "- Campaign timeline (when did each session in the campaign occur)\n"
        "- Shared evidence summary per campaign"
    )

with tab2:
    st.info(
        "**Coming Soon** — Alert system.\n\n"
        "Real-time notifications for high-value events:\n"
        "- New UPI ID or bank account extracted\n"
        "- Repeat offender detected (evidence seen in 2+ sessions)\n"
        "- New scam type pattern identified\n"
        "- Session reaching extraction success"
    )

with tab3:
    st.info(
        "**Coming Soon** — Report generator.\n\n"
        "Export structured evidence packages for law enforcement:\n"
        "- Per-session evidence report (PDF/JSON)\n"
        "- Per-campaign consolidated report\n"
        "- I4C-compatible format (Indian Cybercrime Coordination Centre)\n"
        "- Bank fraud department submission format"
    )
