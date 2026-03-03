"""
Shared display utilities for ScamShield AI Dashboard.

Extracted from 01_live_sessions.py so the testing page (and others) can reuse them.
"""

import html

import streamlit as st


# Honeypot sender labels (match handler.py's conventions)
HONEYPOT_LABELS = {"honeypot", "bot", "agent", "assistant", "ai"}


def render_conversation(conversation: list):
    """Render conversation as green (honeypot) / red (scammer) chat bubbles."""
    if not conversation:
        st.info("No conversation history.")
        return

    for msg in conversation:
        sender = msg.get("sender", "unknown")
        text = html.escape(msg.get("text", ""))
        is_honeypot = sender.lower() in HONEYPOT_LABELS

        if is_honeypot:
            st.markdown(
                f'<div style="background:#e8f5e9; padding:8px 12px; border-radius:8px; '
                f'margin:4px 0 4px 40px; border-left:3px solid #2ecc71;">'
                f'<strong>🛡️ Honeypot</strong><br>{text}</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div style="background:#ffebee; padding:8px 12px; border-radius:8px; '
                f'margin:4px 40px 4px 0; border-left:3px solid #e74c3c;">'
                f'<strong>🚨 Scammer</strong><br>{text}</div>',
                unsafe_allow_html=True,
            )


def render_evidence(evidence: dict):
    """Render all 11 evidence types in a 3-column layout with an extended row."""
    if not evidence:
        st.info("No evidence extracted yet.")
        return

    ev_col1, ev_col2, ev_col3 = st.columns(3)
    with ev_col1:
        upis = evidence.get("upiIds", [])
        st.markdown(f"**UPI IDs ({len(upis)}):**")
        for u in upis:
            st.code(u)
        banks = evidence.get("bankAccounts", [])
        st.markdown(f"**Bank Accounts ({len(banks)}):**")
        for b in banks:
            st.code(b)
        ifsc = evidence.get("ifscCodes", [])
        if ifsc:
            st.markdown(f"**IFSC Codes ({len(ifsc)}):**")
            for i in ifsc:
                st.code(i)
    with ev_col2:
        phones = evidence.get("phoneNumbers", [])
        st.markdown(f"**Phone Numbers ({len(phones)}):**")
        for p in phones:
            st.code(p)
        emails = evidence.get("emailAddresses", [])
        st.markdown(f"**Email Addresses ({len(emails)}):**")
        for e in emails:
            st.code(e)
        crypto = evidence.get("cryptoWallets", [])
        if crypto:
            st.markdown(f"**Crypto Wallets ({len(crypto)}):**")
            for c in crypto:
                st.code(c)
    with ev_col3:
        links = evidence.get("phishingLinks", [])
        st.markdown(f"**Phishing Links ({len(links)}):**")
        for l in links:
            st.code(l)
        keywords = evidence.get("suspiciousKeywords", [])
        st.markdown(f"**Keywords ({len(keywords)}):**")
        if keywords:
            st.markdown(", ".join(f"`{k}`" for k in keywords))

    # Extended evidence row
    aadhaar = evidence.get("aadhaarNumbers", [])
    pan = evidence.get("panNumbers", [])
    amounts = evidence.get("amounts", [])
    if aadhaar or pan or amounts:
        st.markdown("##### Extended Evidence")
        ext_col1, ext_col2, ext_col3 = st.columns(3)
        with ext_col1:
            if aadhaar:
                st.markdown(f"**Aadhaar Numbers ({len(aadhaar)}):**")
                for a in aadhaar:
                    st.code(a)
        with ext_col2:
            if pan:
                st.markdown(f"**PAN Numbers ({len(pan)}):**")
                for p in pan:
                    st.code(p)
        with ext_col3:
            if amounts:
                st.markdown(f"**Amounts ({len(amounts)}):**")
                for a in amounts:
                    st.code(a)


def render_session_metadata(detail: dict):
    """Render session metadata (scam type, confidence, persona, etc.) in 3 columns."""
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(f"**Scam Type:** {detail.get('scam_type', '—')}")
        st.markdown(f"**Confidence:** {detail.get('confidence', 0):.0%}")
        st.markdown(f"**State:** {detail.get('state', '—')}")
    with col2:
        st.markdown(f"**Persona:** {detail.get('persona', '—')}")
        st.markdown(f"**Strategy:** {detail.get('strategy_state', '—')}")
        st.markdown(f"**Messages:** {detail.get('message_count', 0)}")
    with col3:
        st.markdown(f"**Callback Sent:** {'Yes' if detail.get('callback_sent') else 'No'}")
        st.markdown(f"**High Value:** {'Yes' if detail.get('high_value_extracted') else 'No'}")
        st.markdown(f"**Created:** {detail.get('created_at', '—')}")
