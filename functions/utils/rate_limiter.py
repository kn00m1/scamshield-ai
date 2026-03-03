"""
Rate limiter for ScamShield AI using Firestore atomic counters.

Limits:
- Per-session: max 100 messages total
- Per-minute: max 10 messages per minute per session
"""

import logging
import time

logger = logging.getLogger(__name__)

# Limits
MAX_MESSAGES_PER_SESSION = 100
MAX_MESSAGES_PER_MINUTE = 10

# Rate limit collection
RATE_LIMIT_COLLECTION = "rate_limits"


def check_rate_limit(session_id: str) -> tuple[bool, str]:
    """
    Check if a session is within rate limits.

    Returns:
        (allowed, reason) — True if request is allowed, False with reason if blocked.
    """
    try:
        import firebase_admin
        from firebase_admin import firestore as fs

        try:
            firebase_admin.get_app()
        except ValueError:
            firebase_admin.initialize_app()

        db = fs.client()
    except Exception as e:
        logger.warning(f"Rate limiter Firestore unavailable, allowing request: {e}")
        return True, ""

    doc_ref = db.collection(RATE_LIMIT_COLLECTION).document(session_id)
    now = time.time()
    current_minute = int(now / 60)

    try:
        @fs.transactional
        def update_in_transaction(transaction):
            doc = doc_ref.get(transaction=transaction)

            if doc.exists:
                data = doc.to_dict()
                total = data.get("total_messages", 0)
                minute_key = data.get("minute_key", 0)
                minute_count = data.get("minute_count", 0)

                # Check session total limit
                if total >= MAX_MESSAGES_PER_SESSION:
                    return False, f"Session limit reached ({MAX_MESSAGES_PER_SESSION} messages)"

                # Check per-minute limit (reset if new minute)
                if minute_key == current_minute:
                    if minute_count >= MAX_MESSAGES_PER_MINUTE:
                        return False, f"Rate limit reached ({MAX_MESSAGES_PER_MINUTE}/min)"
                    new_minute_count = minute_count + 1
                else:
                    new_minute_count = 1

                transaction.update(doc_ref, {
                    "total_messages": total + 1,
                    "minute_key": current_minute,
                    "minute_count": new_minute_count,
                    "last_request": now,
                })
            else:
                transaction.set(doc_ref, {
                    "total_messages": 1,
                    "minute_key": current_minute,
                    "minute_count": 1,
                    "first_request": now,
                    "last_request": now,
                })

            return True, ""

        transaction = db.transaction()
        return update_in_transaction(transaction)

    except Exception as e:
        logger.error(f"Rate limit check failed, allowing request: {e}")
        return True, ""
