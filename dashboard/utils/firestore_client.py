"""
Shared Firestore client for the ScamShield AI dashboard.

Uses lazy initialization with Application Default Credentials (ADC).
The dashboard reads session/evidence data and writes auth lockout state.
"""

import os

import streamlit as st
from typing import Dict, List, Any, Optional

SESSIONS_COLLECTION = "honeypot_sessions"
EVIDENCE_INDEX_COLLECTION = "evidence_index"


@st.cache_resource
def get_firestore_client():
    """
    Initialize and cache the Firestore client.

    Uses ADC (Application Default Credentials) — works with:
    - `gcloud auth application-default login` (local dev)
    - Service account on Cloud Run
    """
    import firebase_admin
    from firebase_admin import firestore

    try:
        firebase_admin.get_app()
    except ValueError:
        firebase_admin.initialize_app(options={"projectId": os.environ.get("GCP_PROJECT_ID", "your-gcp-project-id")})

    return firestore.client()


@st.cache_data(ttl=30)
def fetch_all_sessions(limit: int = 100) -> List[Dict[str, Any]]:
    """Fetch recent sessions from honeypot_sessions, sorted by updated_at DESC."""
    try:
        db = get_firestore_client()
        docs = (
            db.collection(SESSIONS_COLLECTION)
            .order_by("updated_at", direction="DESCENDING")
            .limit(limit)
            .stream()
        )
        sessions = []
        for doc in docs:
            data = doc.to_dict()
            data["doc_id"] = doc.id
            sessions.append(data)
        return sessions
    except Exception as e:
        st.warning(f"Could not load sessions: {e}")
        return []


def fetch_session(session_id: str) -> Optional[Dict[str, Any]]:
    """Fetch a single session by document ID."""
    db = get_firestore_client()
    doc = db.collection(SESSIONS_COLLECTION).document(session_id).get()
    if doc.exists:
        data = doc.to_dict()
        data["doc_id"] = doc.id
        return data
    return None


def fetch_conversation(session_id: str) -> List[Dict[str, Any]]:
    """
    Fetch conversation history for a session.

    Returns list of {"sender": str, "text": str, "timestamp": int} dicts.
    """
    session = fetch_session(session_id)
    if session:
        return session.get("conversation_history", [])
    return []


@st.cache_data(ttl=60)
def fetch_all_evidence(limit: int = 200) -> List[Dict[str, Any]]:
    """Fetch evidence index entries."""
    try:
        db = get_firestore_client()
        docs = db.collection(EVIDENCE_INDEX_COLLECTION).limit(limit).stream()
        evidence = []
        for doc in docs:
            data = doc.to_dict()
            data["doc_id"] = doc.id
            evidence.append(data)
        return evidence
    except Exception as e:
        st.warning(f"Could not load evidence: {e}")
        return []


def fetch_evidence_by_type(evidence_type: str) -> List[Dict[str, Any]]:
    """Fetch evidence index entries filtered by type (upi, bank, phone, email)."""
    db = get_firestore_client()
    docs = (
        db.collection(EVIDENCE_INDEX_COLLECTION)
        .where("type", "==", evidence_type)
        .stream()
    )
    evidence = []
    for doc in docs:
        data = doc.to_dict()
        data["doc_id"] = doc.id
        evidence.append(data)
    return evidence
