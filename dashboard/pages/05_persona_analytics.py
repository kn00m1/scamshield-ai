"""
Persona Analytics — Persona effectiveness metrics.

FUTURE: Track which persona extracts the most evidence,
avg conversation length per persona, and success rates.

Planned metrics:
- Evidence yield per persona (bar chart)
- Avg messages to extraction per persona
- Persona usage distribution
- Persona × scam type heatmap (which persona works best for which scam)
"""

import sys, os

import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils.auth import require_auth

st.set_page_config(page_title="Persona Analytics", page_icon="🎭", layout="wide")
require_auth()

st.title("🎭 Persona Analytics")

st.info(
    "**Coming Soon** — Persona effectiveness metrics.\n\n"
    "This page will show which personas are most effective at extracting "
    "evidence, how long each persona keeps scammers engaged, and optimal "
    "persona-scam type combinations.\n\n"
    "Planned features:\n"
    "- Evidence yield per persona\n"
    "- Avg messages to first extraction per persona\n"
    "- Persona usage distribution\n"
    "- Persona x scam type effectiveness heatmap"
)
