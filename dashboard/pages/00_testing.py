"""
Interactive Chat Testing — Send scam messages to the honeypot and see AI responses.

Includes Session Replay mode for reviewing existing sessions with evidence highlighting.
"""

import os
import sys
import time
import uuid

import requests
import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from utils.auth import require_auth
from utils.display import render_conversation, render_evidence, render_session_metadata
from utils.firestore_client import fetch_all_sessions, fetch_session
from utils.simulation import (
    render_confidence_meter,
    render_pipeline_summary,
    render_simulation_message,
)

st.set_page_config(page_title="Testing", page_icon="🧪", layout="wide")
require_auth()

title_col, help_col = st.columns([8, 1])
with title_col:
    st.title("🧪 Interactive Chat Testing")
with help_col:
    with st.popover("Help"):
        st.markdown(
            """
**How to use**

1. Type a scam message in the chat input below
2. The honeypot AI responds in-character as an Indian persona
3. Continue the conversation to see evidence extraction in action

**Sidebar controls**

- **Session ID** — auto-generated; change to resume a previous session
- **Channel** — metadata tag (whatsapp, sms, etc.); no behavior difference yet
- **Language** — en and hi work best; other languages have limited quality

**Example scam messages to try**

- "Sir your bank account has been compromised, please share your Aadhaar and PAN for verification"
- "Congratulations! You won Rs 50 lakhs lottery. Send Rs 5000 processing fee to UPI id: lottery@paytm"
- "This is CBI. Your Aadhaar is linked to money laundering case. Pay fine immediately or face arrest"

**Session Replay**

Switch to Session Replay mode to review past sessions with evidence highlighting.
Use the slider to step through the conversation and see which messages contained
extractable evidence.

**Known limitations**

- First message may take 10-30s (Cloud Functions cold start)
- Hindi responses can be inconsistent
- Replay shows final session state (not per-message snapshots)
"""
        )

HONEYPOT_URL = os.environ.get(
    "HONEYPOT_URL",
    "https://asia-south1-your-gcp-project-id.cloudfunctions.net/guvi_honeypot",
)

CHANNELS = ["WhatsApp", "SMS", "Telegram", "Email"]
LANGUAGES = ["English", "Hindi", "Tamil", "Telugu", "Kannada", "Malayalam", "Bengali"]


def get_api_key() -> str | None:
    """Resolve API key from secrets or env."""
    try:
        return st.secrets["api"]["SCAMSHIELD_API_KEY"]
    except (KeyError, FileNotFoundError):
        pass
    return os.environ.get("SCAMSHIELD_API_KEY")


# ── Mode Switch ──────────────────────────────────────────────────────
# st.radio instead of st.tabs because st.chat_input cannot be inside tabs
mode = st.radio("Mode", ["Live Chat", "Session Replay"], horizontal=True, label_visibility="collapsed")

st.markdown("---")

# ══════════════════════════════════════════════════════════════════════
# LIVE CHAT MODE
# ══════════════════════════════════════════════════════════════════════
if mode == "Live Chat":
    st.markdown("Send scam messages to the honeypot endpoint and see AI responses in real-time.")

    # ── Session State Init ────────────────────────────────────────────
    if "test_session_id" not in st.session_state:
        st.session_state.test_session_id = str(uuid.uuid4())
    if "test_messages" not in st.session_state:
        st.session_state.test_messages = []
    if "test_channel" not in st.session_state:
        st.session_state.test_channel = "WhatsApp"
    if "test_language" not in st.session_state:
        st.session_state.test_language = "English"

    # ── Sidebar Controls ──────────────────────────────────────────────
    with st.sidebar:
        st.markdown("### Test Controls")

        st.session_state.test_session_id = st.text_input(
            "Session ID", value=st.session_state.test_session_id
        )
        st.session_state.test_channel = st.selectbox(
            "Channel", CHANNELS, index=CHANNELS.index(st.session_state.test_channel)
        )
        st.session_state.test_language = st.selectbox(
            "Language", LANGUAGES, index=LANGUAGES.index(st.session_state.test_language)
        )

        if st.button("New Session", use_container_width=True):
            st.session_state.test_session_id = str(uuid.uuid4())
            st.session_state.test_messages = []
            st.rerun()

    # ── API Key Check ─────────────────────────────────────────────────
    api_key = get_api_key()
    if not api_key:
        st.error(
            "No API key found. Set `SCAMSHIELD_API_KEY` in:\n"
            "- `.streamlit/secrets.toml` under `[api]`, or\n"
            "- Environment variable `SCAMSHIELD_API_KEY`"
        )
        st.stop()

    # ── Main Layout ───────────────────────────────────────────────────
    chat_col, detail_col = st.columns([3, 2])

    with chat_col:
        st.markdown("#### Conversation")

        # Render existing messages
        if st.session_state.test_messages:
            render_conversation(st.session_state.test_messages)
        else:
            st.info("Type a scam message below to start a test conversation.")

        # Chat input
        user_input = st.chat_input("Type a scam message to test...")

        if user_input:
            now_ts = int(time.time())

            # Build conversation history in GuviMessage format
            conversation_history = []
            for msg in st.session_state.test_messages:
                conversation_history.append({
                    "sender": msg["sender"],
                    "text": msg["text"],
                    "timestamp": msg.get("timestamp", now_ts),
                })

            payload = {
                "sessionId": st.session_state.test_session_id,
                "source": "testing",
                "message": {
                    "sender": "scammer",
                    "text": user_input,
                    "timestamp": now_ts,
                },
                "conversationHistory": conversation_history,
                "metadata": {
                    "channel": st.session_state.test_channel,
                    "language": st.session_state.test_language,
                    "locale": "IN",
                },
            }

            # Add scammer message to local state immediately
            st.session_state.test_messages.append({
                "sender": "scammer",
                "text": user_input,
                "timestamp": int(time.time()),
            })

            # Call honeypot API
            with st.spinner("Honeypot is generating a response..."):
                try:
                    resp = requests.post(
                        HONEYPOT_URL,
                        json=payload,
                        headers={"x-api-key": api_key},
                        timeout=30,
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        reply = data.get("reply", data.get("response", ""))
                        if reply:
                            st.session_state.test_messages.append({
                                "sender": "honeypot",
                                "text": reply,
                                "timestamp": int(time.time()),
                            })
                    else:
                        st.error(f"API returned {resp.status_code}: {resp.text[:200]}")
                except requests.exceptions.Timeout:
                    st.error("Request timed out after 30s. The honeypot may be cold-starting.")
                except requests.exceptions.ConnectionError:
                    st.error("Could not connect to the honeypot endpoint.")

            st.rerun()

    with detail_col:
        st.markdown("#### Session Details")

        # Try to fetch session from Firestore
        detail = fetch_session(st.session_state.test_session_id)

        if detail:
            render_session_metadata(detail)

            st.markdown("---")
            st.markdown("#### Extracted Evidence")
            evidence = detail.get("extracted_evidence", {})
            render_evidence(evidence)

            with st.expander("Raw Session Data"):
                st.json(detail)
        else:
            st.info(
                "No session data in Firestore yet. "
                "Send a message to create the session."
            )

    st.markdown("---")
    st.caption(f"Session: `{st.session_state.test_session_id}` | "
               f"Messages: {len(st.session_state.test_messages)}")


# ══════════════════════════════════════════════════════════════════════
# SESSION REPLAY MODE
# ══════════════════════════════════════════════════════════════════════
else:
    st.markdown("Replay past sessions with evidence highlighting and pipeline visualization.")

    # Fetch all sessions for the picker
    all_sessions = fetch_all_sessions()

    if not all_sessions:
        st.info("No sessions found in Firestore. Send some scam messages first using Live Chat mode.")
        st.stop()

    # Session picker
    session_options = []
    for s in all_sessions:
        sid = s.get("guvi_session_id", s.get("doc_id", ""))[:24]
        scam_type = s.get("scam_type", "?") or "?"
        msg_count = s.get("message_count", 0)
        session_options.append(f"{sid} | {scam_type} | {msg_count} msgs")

    selected_idx = st.selectbox(
        "Select a session to replay",
        range(len(session_options)),
        format_func=lambda i: session_options[i],
    )

    selected_session = all_sessions[selected_idx]
    doc_id = selected_session.get("doc_id", "")

    # Fetch full session detail
    detail = fetch_session(doc_id)
    if not detail:
        st.warning("Could not load session details.")
        st.stop()

    conversation = detail.get("conversation_history", [])
    evidence = detail.get("extracted_evidence", {})

    if not conversation:
        st.info("This session has no conversation history.")
        st.stop()

    # ── Two-column layout ─────────────────────────────────────────────
    replay_col, meta_col = st.columns([3, 2])

    with replay_col:
        st.markdown("#### Conversation Replay")

        # Step-through slider
        max_msgs = len(conversation)
        if max_msgs > 1:
            visible_count = st.slider(
                "Messages to show",
                min_value=1,
                max_value=max_msgs,
                value=max_msgs,
                key="replay_slider",
            )
        else:
            visible_count = 1

        # Render messages up to slider value with evidence highlighting
        visible = conversation[:visible_count]
        for idx, msg in enumerate(visible):
            is_last = idx == len(visible) - 1
            render_simulation_message(
                msg=msg,
                msg_index=idx,
                evidence=evidence,
                is_last=is_last,
                session_meta=detail if is_last else None,
            )

    with meta_col:
        st.markdown("#### Session Analysis")

        # Confidence meter
        confidence = detail.get("confidence", 0)
        render_confidence_meter(confidence)

        st.markdown("---")

        # Pipeline summary
        render_pipeline_summary(detail)

        st.markdown("---")

        # Session metadata
        render_session_metadata(detail)

        st.markdown("---")

        # Evidence detail
        st.markdown("#### Extracted Evidence")
        render_evidence(evidence)

        # Raw data
        with st.expander("Raw Session Data"):
            st.json(detail)

    st.markdown("---")
    st.caption(f"Replaying: `{doc_id}` | "
               f"Showing {visible_count}/{max_msgs} messages")
