"""
Simulation rendering utilities for the Session Replay viewer.

Provides WhatsApp-style chat bubbles with evidence highlighting,
confidence meters, and pipeline summary badges.
"""

import html
import re
from typing import List, Optional

import streamlit as st

from utils.charts import ALL_EVIDENCE_FIELDS, EV_TYPE_COLORS, STATE_COLORS, STRATEGY_COLORS
from utils.display import HONEYPOT_LABELS

# Evidence camelCase field → human-readable type name (for tooltips)
_FIELD_TO_TYPE = {
    "upiIds": "upi",
    "bankAccounts": "bank",
    "phoneNumbers": "phone",
    "emailAddresses": "email",
    "phishingLinks": "phishing",
    "suspiciousKeywords": "keyword",
    "ifscCodes": "ifsc",
    "cryptoWallets": "crypto",
    "aadhaarNumbers": "aadhaar",
    "panNumbers": "pan",
    "amounts": "amount",
}

_TYPE_LABELS = {
    "upi": "UPI ID",
    "bank": "Bank Account",
    "phone": "Phone Number",
    "email": "Email",
    "phishing": "Phishing Link",
    "keyword": "Keyword",
    "ifsc": "IFSC Code",
    "crypto": "Crypto Wallet",
    "aadhaar": "Aadhaar",
    "pan": "PAN",
    "amount": "Amount",
}


def confidence_to_color(confidence: float) -> str:
    """Map confidence 0.0–1.0 to red-to-green via HSL interpolation."""
    hue = int(confidence * 120)  # 0=red, 120=green
    return f"hsl({hue}, 70%, 45%)"


def _collect_evidence_values(evidence: dict) -> List[tuple]:
    """Collect all (value, ev_type) pairs from extracted_evidence, sorted longest-first."""
    pairs = []
    for field, ev_type in _FIELD_TO_TYPE.items():
        for val in evidence.get(field, []):
            val_str = str(val).strip()
            if val_str:
                pairs.append((val_str, ev_type))
    # Sort longest-first to avoid partial matches
    pairs.sort(key=lambda x: len(x[0]), reverse=True)
    return pairs


def highlight_evidence_in_text(text: str, evidence: dict) -> str:
    """Find evidence values in text and wrap them in colored spans.

    Args:
        text: Raw message text.
        evidence: Session's extracted_evidence dict (camelCase keys).

    Returns:
        HTML string with evidence values wrapped in colored highlight spans.
    """
    escaped = html.escape(text)
    pairs = _collect_evidence_values(evidence)

    for val, ev_type in pairs:
        escaped_val = html.escape(val)
        color = EV_TYPE_COLORS.get(ev_type, "#999")
        label = _TYPE_LABELS.get(ev_type, ev_type)
        # Case-insensitive replacement
        pattern = re.compile(re.escape(escaped_val), re.IGNORECASE)
        replacement = (
            f'<span style="background:{color}22; border-bottom:2px solid {color}; '
            f'padding:0 2px; border-radius:2px;" '
            f'title="{label}">{escaped_val}</span>'
        )
        escaped = pattern.sub(replacement, escaped)

    return escaped


def render_simulation_message(
    msg: dict,
    msg_index: int,
    evidence: Optional[dict] = None,
    is_last: bool = False,
    session_meta: Optional[dict] = None,
) -> None:
    """Render a single WhatsApp-style chat bubble with optional evidence highlighting.

    Args:
        msg: Message dict with sender, text, timestamp.
        msg_index: Zero-based index of this message.
        evidence: Session's extracted_evidence dict for highlighting.
        is_last: Whether this is the last visible message.
        session_meta: Session dict for state/strategy/confidence badges on last message.
    """
    sender = msg.get("sender", "unknown")
    text = msg.get("text", "")
    is_honeypot = sender.lower() in HONEYPOT_LABELS

    # Apply evidence highlighting
    if evidence:
        display_text = highlight_evidence_in_text(text, evidence)
    else:
        display_text = html.escape(text)

    # Styling
    if is_honeypot:
        bg = "#e8f5e9"
        border_color = "#2ecc71"
        align = "margin-left: 40px"
        sender_label = "Honeypot"
        sender_icon = "🛡️"
    else:
        bg = "#ffebee"
        border_color = "#e74c3c"
        align = "margin-right: 40px"
        sender_label = "Scammer"
        sender_icon = "🚨"

    # On the last message, tint the border by confidence
    if is_last and session_meta:
        conf = session_meta.get("confidence", 0)
        border_color = confidence_to_color(conf)

    timestamp_str = ""
    ts = msg.get("timestamp")
    if ts:
        from datetime import datetime
        try:
            dt = datetime.fromtimestamp(int(ts))
            timestamp_str = dt.strftime("%H:%M:%S")
        except (ValueError, TypeError, OSError):
            pass

    bubble_html = (
        f'<div style="background:{bg}; padding:8px 12px; border-radius:8px; '
        f'{align}; margin:4px 0; border-left:3px solid {border_color}; position:relative;">'
        f'<div style="display:flex; justify-content:space-between; align-items:center;">'
        f'<strong>{sender_icon} {sender_label}</strong>'
        f'<span style="font-size:0.75em; color:#888;">{timestamp_str}</span>'
        f'</div>'
        f'<div style="margin-top:4px;">{display_text}</div>'
    )

    # Badges on last visible message
    if is_last and session_meta:
        state = session_meta.get("state", "")
        strategy = session_meta.get("strategy_state", "")
        confidence = session_meta.get("confidence", 0)

        badges = []
        if state:
            sc = STATE_COLORS.get(state, "#95a5a6")
            badges.append(
                f'<span style="background:{sc}; color:white; padding:2px 8px; '
                f'border-radius:10px; font-size:0.75em; margin-right:4px;">{state}</span>'
            )
        if strategy:
            stc = STRATEGY_COLORS.get(strategy, "#95a5a6")
            badges.append(
                f'<span style="background:{stc}; color:white; padding:2px 8px; '
                f'border-radius:10px; font-size:0.75em; margin-right:4px;">{strategy}</span>'
            )
        badges.append(
            f'<span style="background:{confidence_to_color(confidence)}; color:white; '
            f'padding:2px 8px; border-radius:10px; font-size:0.75em;">'
            f'{confidence:.0%} confidence</span>'
        )

        bubble_html += (
            f'<div style="margin-top:6px;">{"".join(badges)}</div>'
        )

    bubble_html += "</div>"
    st.markdown(bubble_html, unsafe_allow_html=True)


def render_confidence_meter(confidence: float) -> None:
    """Render a horizontal confidence bar with color gradient."""
    color = confidence_to_color(confidence)
    pct = int(confidence * 100)

    st.markdown(
        f'<div style="margin:8px 0;">'
        f'<div style="display:flex; justify-content:space-between; margin-bottom:4px;">'
        f'<span style="font-weight:600;">Confidence</span>'
        f'<span style="font-weight:600; color:{color};">{pct}%</span>'
        f'</div>'
        f'<div style="background:#e0e0e0; border-radius:8px; height:12px; overflow:hidden;">'
        f'<div style="background:{color}; width:{pct}%; height:100%; border-radius:8px; '
        f'transition:width 0.3s ease;"></div>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_pipeline_summary(session: dict) -> None:
    """Render compact pipeline event badges for a session."""
    scam_type = session.get("scam_type", "—")
    persona = session.get("persona", "—")
    state = session.get("state", "—")
    strategy = session.get("strategy_state", "—")
    callback = session.get("callback_sent", False)
    msg_count = session.get("message_count", 0)

    # Evidence counts
    evidence = session.get("extracted_evidence", {})
    ev_counts = {}
    for field in ALL_EVIDENCE_FIELDS:
        items = evidence.get(field, [])
        if items:
            ev_type = _FIELD_TO_TYPE.get(field, field)
            ev_counts[ev_type] = len(items)

    st.markdown("##### Pipeline Summary")

    # Classification & persona row
    st.markdown(
        f'<span style="background:#e74c3c; color:white; padding:2px 8px; '
        f'border-radius:10px; font-size:0.8em; margin-right:4px;">{scam_type}</span>'
        f'<span style="background:#3498db; color:white; padding:2px 8px; '
        f'border-radius:10px; font-size:0.8em;">{persona}</span>',
        unsafe_allow_html=True,
    )

    # State & strategy
    sc = STATE_COLORS.get(state, "#95a5a6")
    stc = STRATEGY_COLORS.get(strategy, "#95a5a6")
    st.markdown(
        f'<div style="margin-top:6px;">'
        f'<span style="background:{sc}; color:white; padding:2px 8px; '
        f'border-radius:10px; font-size:0.8em; margin-right:4px;">State: {state}</span>'
        f'<span style="background:{stc}; color:white; padding:2px 8px; '
        f'border-radius:10px; font-size:0.8em;">Strategy: {strategy}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # Evidence pills
    if ev_counts:
        pills = ""
        for ev_type, count in ev_counts.items():
            color = EV_TYPE_COLORS.get(ev_type, "#999")
            label = _TYPE_LABELS.get(ev_type, ev_type)
            pills += (
                f'<span style="background:{color}; color:white; padding:2px 8px; '
                f'border-radius:10px; font-size:0.75em; margin-right:4px;">'
                f'{label}: {count}</span>'
            )
        st.markdown(
            f'<div style="margin-top:6px;">{pills}</div>',
            unsafe_allow_html=True,
        )

    # Messages + callback
    cb_badge = (
        '<span style="background:#27ae60; color:white; padding:2px 8px; '
        'border-radius:10px; font-size:0.8em;">Callback Sent</span>'
        if callback
        else '<span style="background:#95a5a6; color:white; padding:2px 8px; '
        'border-radius:10px; font-size:0.8em;">No Callback</span>'
    )
    st.markdown(
        f'<div style="margin-top:6px;">'
        f'<span style="background:#555; color:white; padding:2px 8px; '
        f'border-radius:10px; font-size:0.8em; margin-right:4px;">'
        f'{msg_count} messages</span>'
        f'{cb_badge}'
        f'</div>',
        unsafe_allow_html=True,
    )
