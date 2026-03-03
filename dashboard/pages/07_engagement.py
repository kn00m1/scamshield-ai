"""
Engagement Depth — Strategy transition visualization.

FUTURE: Visualize the self-correction strategy transitions
(BUILDING_TRUST -> EXTRACTING -> DIRECT_PROBE -> PIVOTING)
over a session's lifetime.

Shows how the AI adapts its tactics based on scammer behavior.
"""

import sys, os

import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils.auth import require_auth

st.set_page_config(page_title="Engagement Depth", page_icon="🔄", layout="wide")
require_auth()

st.title("🔄 Engagement Depth")

st.info(
    "**Coming Soon** — Engagement depth visualization.\n\n"
    "This page will show how the honeypot AI adapts its strategy "
    "during each conversation.\n\n"
    "Planned features:\n"
    "- Strategy transition timeline per session "
    "(BUILDING_TRUST -> EXTRACTING -> DIRECT_PROBE -> PIVOTING)\n"
    "- Avg time spent in each strategy state\n"
    "- Strategy transition triggers (what caused the AI to switch tactics)\n"
    "- Pressure tactic detection timeline\n"
    "- Conversation stage progression (GREETING -> HOOK -> COMPLIANCE -> EXTRACTION)"
)
