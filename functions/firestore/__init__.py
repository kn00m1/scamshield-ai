"""
Firestore database operations for ScamShield AI.
"""

from .sessions import (
    get_session,
    save_session,
    accumulate_evidence,
    increment_message_count,
)

__all__ = [
    "get_session",
    "save_session",
    "accumulate_evidence",
    "increment_message_count",
]
