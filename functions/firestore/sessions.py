"""
Firestore Session Management for ScamShield AI.

Provides persistent session storage that survives Firebase cold starts.
Sessions store accumulated evidence, message counts, and conversation state.

IMPORTANT: Uses lazy initialization to avoid timeout during Firebase code loading.
The Firestore client is only created when first needed, not at import time.

If Firestore is unavailable, falls back to in-memory storage (better than losing data).
"""

import logging
import threading
from typing import Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

# Collection name for sessions
SESSIONS_COLLECTION = "honeypot_sessions"

# Lazy-initialized Firestore client
_db = None
_firestore_available: Optional[bool] = None  # None = not tested yet
_db_lock = threading.Lock()

# In-memory fallback for when Firestore is unavailable
_memory_sessions: Dict[str, Dict[str, Any]] = {}


def _get_db():
    """
    Get Firestore client with lazy initialization.

    This prevents timeout during Firebase code loading by deferring
    the Firestore client creation until it's actually needed.

    If Firestore initialization fails, returns None and subsequent
    calls will use in-memory fallback.
    """
    global _db, _firestore_available

    # If we already know Firestore is unavailable, skip trying
    if _firestore_available is False:
        return None

    if _db is None:
        with _db_lock:
            if _db is None and _firestore_available is not False:
                try:
                    import firebase_admin
                    from firebase_admin import firestore

                    # Initialize Firebase Admin if not already done
                    try:
                        firebase_admin.get_app()
                    except ValueError:
                        firebase_admin.initialize_app()

                    _db = firestore.client()
                    _firestore_available = True
                    logger.info("Firestore client initialized (lazy)")

                except Exception as e:
                    logger.error(f"Firestore unavailable, using in-memory fallback: {e}")
                    _firestore_available = False
                    return None

    return _db


def get_session(session_id: str) -> Optional[Dict[str, Any]]:
    """
    Get session from Firestore or in-memory fallback.

    Returns None if session doesn't exist.
    """
    db = _get_db()

    # In-memory fallback
    if db is None:
        session = _memory_sessions.get(session_id)
        if session:
            logger.debug(f"Got session {session_id} from memory")
        return session

    # Firestore path
    try:
        doc_ref = db.collection(SESSIONS_COLLECTION).document(session_id)
        doc = doc_ref.get()

        if doc.exists:
            return doc.to_dict()
        return None

    except Exception as e:
        logger.error(f"Error getting session {session_id} from Firestore: {e}")
        # Try in-memory fallback on Firestore error
        return _memory_sessions.get(session_id)


def save_session(session_id: str, data: Dict[str, Any]) -> bool:
    """
    Save/update session in Firestore or in-memory fallback (merge mode).

    Uses merge=True to update only specified fields.
    """
    db = _get_db()

    # Add timestamps
    data["updated_at"] = datetime.utcnow().isoformat()

    # In-memory fallback
    if db is None:
        if session_id not in _memory_sessions:
            _memory_sessions[session_id] = {"created_at": datetime.utcnow().isoformat()}
        _memory_sessions[session_id].update(data)
        logger.debug(f"Saved session {session_id} to memory")
        return True

    # Firestore path
    try:
        doc_ref = db.collection(SESSIONS_COLLECTION).document(session_id)

        if "created_at" not in data:
            existing = get_session(session_id)
            if not existing:
                data["created_at"] = datetime.utcnow().isoformat()

        doc_ref.set(data, merge=True)
        return True

    except Exception as e:
        logger.error(f"Error saving session {session_id} to Firestore: {e}")
        # Fallback to in-memory on Firestore error
        if session_id not in _memory_sessions:
            _memory_sessions[session_id] = {"created_at": datetime.utcnow().isoformat()}
        _memory_sessions[session_id].update(data)
        logger.info(f"Saved session {session_id} to memory (Firestore fallback)")
        return True


# All evidence field names (camelCase, matching ExtractedIntelligence).
# Adding a field here automatically includes it in accumulation.
EVIDENCE_FIELDS = [
    "upiIds",
    "bankAccounts",
    "phoneNumbers",
    "phishingLinks",
    "emailAddresses",
    "suspiciousKeywords",
    "ifscCodes",
    "cryptoWallets",
    "aadhaarNumbers",
    "panNumbers",
    "amounts",
    "caseIds",
    "policyNumbers",
    "orderNumbers",
]

# Fields with a cap on list length
_FIELD_LIMITS = {"suspiciousKeywords": 15}


def merge_evidence_locally(
    existing_evidence: Dict[str, Any],
    new_evidence: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Merge new evidence with existing evidence locally via set union.

    Avoids a Firestore round-trip by computing the merged result in-memory.
    """
    merged = {}
    for field in EVIDENCE_FIELDS:
        existing = existing_evidence.get(field, [])
        new = new_evidence.get(field, [])
        combined = list(set(existing) | set(new))
        limit = _FIELD_LIMITS.get(field)
        if limit is not None:
            combined = combined[:limit]
        merged[field] = combined
    return merged


def batch_update_session(
    session_id: str,
    updates: Dict[str, Any],
) -> bool:
    """
    Perform a single Firestore write combining all session updates.

    Replaces multiple separate save_session/accumulate_evidence/increment calls
    with one set(merge=True) round-trip.
    """
    db = _get_db()
    updates["updated_at"] = datetime.utcnow().isoformat()

    if db is None:
        if session_id not in _memory_sessions:
            _memory_sessions[session_id] = {"created_at": datetime.utcnow().isoformat()}
        _memory_sessions[session_id].update(updates)
        return True

    try:
        doc_ref = db.collection(SESSIONS_COLLECTION).document(session_id)
        doc_ref.set(updates, merge=True)
        return True
    except Exception as e:
        logger.error(f"Error batch-updating session {session_id}: {e}")
        if session_id not in _memory_sessions:
            _memory_sessions[session_id] = {"created_at": datetime.utcnow().isoformat()}
        _memory_sessions[session_id].update(updates)
        return True


def accumulate_evidence(
    session_id: str,
    new_evidence: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Atomically merge new evidence with existing evidence using ArrayUnion.

    Uses Firestore ArrayUnion() to avoid read-compute-write race conditions.
    Falls back to set-based merge for in-memory storage.
    Automatically handles all fields listed in EVIDENCE_FIELDS.
    """
    db = _get_db()

    # In-memory fallback
    if db is None:
        session = _memory_sessions.get(session_id, {})
        existing = session.get("extracted_evidence", {})
        merged = {}
        for field_name in EVIDENCE_FIELDS:
            combined = list(set(
                existing.get(field_name, []) +
                new_evidence.get(field_name, [])
            ))
            limit = _FIELD_LIMITS.get(field_name)
            if limit is not None:
                combined = combined[:limit]
            merged[field_name] = combined
        if session_id not in _memory_sessions:
            _memory_sessions[session_id] = {"created_at": datetime.utcnow().isoformat()}
        _memory_sessions[session_id]["extracted_evidence"] = merged
        return merged

    try:
        from google.cloud.firestore_v1 import ArrayUnion

        doc_ref = db.collection(SESSIONS_COLLECTION).document(session_id)

        # Build atomic ArrayUnion updates for each evidence field
        updates = {"updated_at": datetime.utcnow().isoformat()}
        for field in EVIDENCE_FIELDS:
            items = new_evidence.get(field, [])
            if items:
                updates[f"extracted_evidence.{field}"] = ArrayUnion(items)

        if len(updates) > 1:  # More than just updated_at
            doc_ref.update(updates)

        # Read back the merged result
        updated = doc_ref.get()
        merged = updated.to_dict().get("extracted_evidence", {}) if updated.exists else {}

        # Enforce field limits (ArrayUnion doesn't support limits)
        for field_name, limit in _FIELD_LIMITS.items():
            values = merged.get(field_name, [])
            if len(values) > limit:
                merged[field_name] = values[:limit]
                doc_ref.update({f"extracted_evidence.{field_name}": values[:limit]})

        logger.info(f"Accumulated evidence for {session_id}: "
                   f"UPIs={len(merged.get('upiIds', []))}, "
                   f"Accounts={len(merged.get('bankAccounts', []))}, "
                   f"Phones={len(merged.get('phoneNumbers', []))}, "
                   f"Keywords={len(merged.get('suspiciousKeywords', []))}")

        return merged

    except Exception as e:
        logger.error(f"Error accumulating evidence for {session_id}: {e}")
        return new_evidence


def increment_message_count(session_id: str) -> int:
    """
    Atomically increment and return total message count for session.

    Uses Firestore Increment() to avoid read-compute-write race conditions.
    Falls back to in-memory storage if Firestore is unavailable.
    """
    db = _get_db()

    # In-memory fallback (no race condition risk in single-process)
    if db is None:
        session = _memory_sessions.get(session_id, {})
        new_count = session.get("message_count", 0) + 1
        if session_id not in _memory_sessions:
            _memory_sessions[session_id] = {"created_at": datetime.utcnow().isoformat()}
        _memory_sessions[session_id]["message_count"] = new_count
        return new_count

    try:
        from google.cloud.firestore_v1 import Increment

        doc_ref = db.collection(SESSIONS_COLLECTION).document(session_id)
        doc_ref.update({
            "message_count": Increment(1),
            "updated_at": datetime.utcnow().isoformat(),
        })

        # Read back the new value
        updated = doc_ref.get()
        new_count = updated.to_dict().get("message_count", 1) if updated.exists else 1
        logger.debug(f"Message count for {session_id}: {new_count}")
        return new_count

    except Exception as e:
        logger.error(f"Error incrementing message count for {session_id}: {e}")
        return 1


def mark_callback_sent(session_id: str) -> bool:
    """Mark that callback has been sent for this session."""
    return save_session(session_id, {"callback_sent": True})


def is_callback_sent(session_id: str) -> bool:
    """Check if callback has already been sent for this session."""
    session = get_session(session_id)
    return session.get("callback_sent", False) if session else False


def save_session_state(
    session_id: str,
    scam_type: Optional[str] = None,
    confidence: Optional[float] = None,
    persona: Optional[str] = None,
    state: Optional[str] = None,
) -> bool:
    """
    Save session state fields.

    Only updates fields that are provided (not None).
    """
    data = {}
    if scam_type is not None:
        data["scam_type"] = scam_type
    if confidence is not None:
        data["confidence"] = confidence
    if persona is not None:
        data["persona"] = persona
    if state is not None:
        data["state"] = state

    if data:
        return save_session(session_id, data)
    return True


# ============== CROSS-SESSION LEARNING ==============

# Collection for evidence index (enables fast lookups)
EVIDENCE_INDEX_COLLECTION = "evidence_index"

# In-memory fallback for evidence index
_memory_evidence_index: Dict[str, Dict[str, Any]] = {}


def _normalize_evidence_key(evidence_type: str, value: str) -> str:
    """Create a normalized key for evidence indexing."""
    # Normalize: lowercase, remove spaces
    normalized = value.lower().strip().replace(" ", "")
    return f"{evidence_type}:{normalized}"


def store_evidence_index(
    session_id: str,
    evidence: Dict[str, Any],
    scam_type: str = "UNKNOWN",
    source: str = "guvi",
) -> bool:
    """
    Store evidence items in the index collection for cross-session lookups.

    Each evidence item (UPI, phone, bank account) gets its own document
    with references to all sessions where it appeared.

    Args:
        session_id: The session where this evidence was found
        evidence: Dict with upiIds, bankAccounts, phoneNumbers, etc.
        scam_type: The detected scam type for this session
        source: Request source ('guvi' or 'testing')

    Returns:
        True if successful
    """
    db = _get_db()
    timestamp = datetime.utcnow().isoformat()

    # Evidence types to index (high-value items only)
    evidence_items = []

    for upi in evidence.get("upiIds", []):
        evidence_items.append(("upi", upi))

    for account in evidence.get("bankAccounts", []):
        evidence_items.append(("bank", account))

    for phone in evidence.get("phoneNumbers", []):
        evidence_items.append(("phone", phone))

    for email in evidence.get("emailAddresses", []):
        evidence_items.append(("email", email))

    if not evidence_items:
        return True  # Nothing to index

    # In-memory fallback
    if db is None:
        for ev_type, value in evidence_items:
            key = _normalize_evidence_key(ev_type, value)
            if key not in _memory_evidence_index:
                _memory_evidence_index[key] = {
                    "type": ev_type,
                    "value": value,
                    "sessions": [],
                    "first_seen": timestamp,
                    "scam_types": [],
                    "source": source,
                }
            idx = _memory_evidence_index[key]
            if session_id not in idx["sessions"]:
                idx["sessions"].append(session_id)
            if scam_type and scam_type not in idx["scam_types"]:
                idx["scam_types"].append(scam_type)
            idx["last_seen"] = timestamp
            idx["total_occurrences"] = len(idx["sessions"])
            idx["source"] = source
        logger.info(f"Indexed {len(evidence_items)} evidence items in memory")
        return True

    # Firestore path — use ArrayUnion for race-safe updates
    try:
        from google.cloud.firestore_v1 import ArrayUnion

        for ev_type, value in evidence_items:
            key = _normalize_evidence_key(ev_type, value)
            doc_ref = db.collection(EVIDENCE_INDEX_COLLECTION).document(key)

            doc = doc_ref.get()

            if doc.exists:
                updates = {
                    "sessions": ArrayUnion([session_id]),
                    "last_seen": timestamp,
                    "source": source,
                }
                if scam_type:
                    updates["scam_types"] = ArrayUnion([scam_type])
                doc_ref.update(updates)

                # Read back to get accurate total_occurrences
                updated = doc_ref.get()
                if updated.exists:
                    total = len(updated.to_dict().get("sessions", []))
                    doc_ref.update({"total_occurrences": total})
            else:
                doc_ref.set({
                    "type": ev_type,
                    "value": value,
                    "sessions": [session_id],
                    "scam_types": [scam_type] if scam_type else [],
                    "first_seen": timestamp,
                    "last_seen": timestamp,
                    "total_occurrences": 1,
                    "source": source,
                })

        logger.info(f"Indexed {len(evidence_items)} evidence items for session {session_id}")
        return True

    except Exception as e:
        logger.error(f"Error indexing evidence for {session_id}: {e}")
        return False


def find_matching_evidence(evidence: Dict[str, Any], exclude_session: str = None) -> Dict[str, Any]:
    """
    Search for matching evidence across all previous sessions.

    Args:
        evidence: Dict with upiIds, bankAccounts, phoneNumbers to search
        exclude_session: Session ID to exclude from results (current session)

    Returns:
        Dict with:
        - matches: List of matching evidence items with session history
        - total_matching_sessions: Count of unique sessions with matches
        - known_scam_types: List of scam types associated with matches
        - is_known_scammer: True if any high-value evidence matches
    """
    db = _get_db()

    # Build search keys
    search_keys = []
    for upi in evidence.get("upiIds", []):
        search_keys.append(("upi", upi, _normalize_evidence_key("upi", upi)))
    for account in evidence.get("bankAccounts", []):
        search_keys.append(("bank", account, _normalize_evidence_key("bank", account)))
    for phone in evidence.get("phoneNumbers", []):
        search_keys.append(("phone", phone, _normalize_evidence_key("phone", phone)))
    for email in evidence.get("emailAddresses", []):
        search_keys.append(("email", email, _normalize_evidence_key("email", email)))

    if not search_keys:
        return {
            "matches": [],
            "total_matching_sessions": 0,
            "known_scam_types": [],
            "is_known_scammer": False,
        }

    matches = []
    all_sessions = set()
    all_scam_types = set()

    # In-memory fallback
    if db is None:
        for ev_type, value, key in search_keys:
            if key in _memory_evidence_index:
                idx = _memory_evidence_index[key]
                sessions = [s for s in idx.get("sessions", []) if s != exclude_session]
                if sessions:
                    matches.append({
                        "type": ev_type,
                        "value": value,
                        "previous_sessions": sessions,
                        "occurrence_count": len(sessions),
                        "scam_types": idx.get("scam_types", []),
                    })
                    all_sessions.update(sessions)
                    all_scam_types.update(idx.get("scam_types", []))
    else:
        # Firestore path
        try:
            for ev_type, value, key in search_keys:
                doc_ref = db.collection(EVIDENCE_INDEX_COLLECTION).document(key)
                doc = doc_ref.get()

                if doc.exists:
                    data = doc.to_dict()
                    sessions = [s for s in data.get("sessions", []) if s != exclude_session]
                    if sessions:
                        matches.append({
                            "type": ev_type,
                            "value": value,
                            "previous_sessions": sessions,
                            "occurrence_count": len(sessions),
                            "scam_types": data.get("scam_types", []),
                            "first_seen": data.get("first_seen"),
                        })
                        all_sessions.update(sessions)
                        all_scam_types.update(data.get("scam_types", []))

        except Exception as e:
            logger.error(f"Error searching evidence index: {e}")

    # Determine if this is a known scammer pattern
    is_known_scammer = any(
        m["type"] in ("upi", "bank") and m["occurrence_count"] > 0
        for m in matches
    )

    result = {
        "matches": matches,
        "total_matching_sessions": len(all_sessions),
        "known_scam_types": list(all_scam_types),
        "is_known_scammer": is_known_scammer,
    }

    if matches:
        logger.info(
            f"Cross-session match found: {len(matches)} evidence items, "
            f"{len(all_sessions)} previous sessions, known_scammer={is_known_scammer}"
        )

    return result
