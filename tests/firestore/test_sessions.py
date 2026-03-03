"""
Tests for Firestore session management.

Covers merge_evidence_locally, get_session/save_session in-memory fallback,
is_callback_sent, _normalize_evidence_key, and find_matching_evidence.
"""

from unittest.mock import patch

import pytest
from functions.firestore.sessions import (
    _FIELD_LIMITS,
    EVIDENCE_FIELDS,
    _memory_evidence_index,
    _memory_sessions,
    _normalize_evidence_key,
    find_matching_evidence,
    get_session,
    is_callback_sent,
    merge_evidence_locally,
    save_session,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clear_memory():
    """Clear in-memory stores between tests."""
    _memory_sessions.clear()
    _memory_evidence_index.clear()
    yield
    _memory_sessions.clear()
    _memory_evidence_index.clear()


@pytest.fixture
def _force_memory_fallback():
    """Force Firestore to be unavailable so in-memory fallback is used."""
    with patch("functions.firestore.sessions._get_db", return_value=None):
        yield


# ---------------------------------------------------------------------------
# merge_evidence_locally tests
# ---------------------------------------------------------------------------


class TestMergeEvidenceLocally:
    """Test local evidence merging (set union)."""

    def test_basic_merge(self):
        """Merging two evidence dicts produces union of lists."""
        existing = {"upiIds": ["a@oksbi"], "bankAccounts": [], "phoneNumbers": []}
        new = {"upiIds": ["b@paytm"], "bankAccounts": ["123"], "phoneNumbers": []}

        result = merge_evidence_locally(existing, new)

        assert sorted(result["upiIds"]) == sorted(["a@oksbi", "b@paytm"])
        assert result["bankAccounts"] == ["123"]

    def test_deduplication(self):
        """Duplicate items should be removed."""
        existing = {"upiIds": ["a@oksbi", "b@paytm"]}
        new = {"upiIds": ["a@oksbi", "c@ybl"]}

        result = merge_evidence_locally(existing, new)

        assert len(result["upiIds"]) == 3
        assert set(result["upiIds"]) == {"a@oksbi", "b@paytm", "c@ybl"}

    def test_field_limits_enforced(self):
        """Fields with caps should be truncated."""
        # suspiciousKeywords has a limit of 15
        existing = {"suspiciousKeywords": [f"kw{i}" for i in range(10)]}
        new = {"suspiciousKeywords": [f"kw{i}" for i in range(10, 25)]}

        result = merge_evidence_locally(existing, new)

        limit = _FIELD_LIMITS.get("suspiciousKeywords", 999)
        assert len(result["suspiciousKeywords"]) <= limit

    def test_all_evidence_fields_present(self):
        """Result should contain all standard evidence fields."""
        result = merge_evidence_locally({}, {})

        for field in EVIDENCE_FIELDS:
            assert field in result
            assert isinstance(result[field], list)

    def test_empty_merge(self):
        """Merging two empty dicts returns all empty lists."""
        result = merge_evidence_locally({}, {})

        for field in EVIDENCE_FIELDS:
            assert result[field] == []


# ---------------------------------------------------------------------------
# get_session / save_session (in-memory fallback) tests
# ---------------------------------------------------------------------------


class TestSessionMemoryFallback:
    """Test session operations with Firestore unavailable (in-memory)."""

    def test_get_nonexistent_session(self, _force_memory_fallback):
        """Getting a nonexistent session returns None."""
        result = get_session("nonexistent")
        assert result is None

    def test_save_and_get_session(self, _force_memory_fallback):
        """Saved session can be retrieved."""
        save_session("s1", {"scam_type": "KYC_BANKING", "confidence": 0.8})
        result = get_session("s1")

        assert result is not None
        assert result["scam_type"] == "KYC_BANKING"
        assert result["confidence"] == 0.8

    def test_save_session_merge(self, _force_memory_fallback):
        """Saving to existing session merges fields."""
        save_session("s1", {"scam_type": "KYC_BANKING"})
        save_session("s1", {"confidence": 0.9})

        result = get_session("s1")
        assert result["scam_type"] == "KYC_BANKING"
        assert result["confidence"] == 0.9

    def test_save_session_adds_timestamps(self, _force_memory_fallback):
        """Saved sessions should have created_at and updated_at."""
        save_session("s1", {"scam_type": "UNKNOWN"})
        result = get_session("s1")

        assert "created_at" in result
        assert "updated_at" in result


# ---------------------------------------------------------------------------
# is_callback_sent tests
# ---------------------------------------------------------------------------


class TestIsCallbackSent:
    """Test callback-sent check."""

    def test_callback_sent_true(self, _force_memory_fallback):
        """Returns True when callback_sent is True."""
        save_session("s1", {"callback_sent": True})
        assert is_callback_sent("s1") is True

    def test_callback_sent_false(self, _force_memory_fallback):
        """Returns False when callback_sent is False."""
        save_session("s1", {"callback_sent": False})
        assert is_callback_sent("s1") is False

    def test_callback_sent_no_session(self, _force_memory_fallback):
        """Returns False when session doesn't exist."""
        assert is_callback_sent("nonexistent") is False


# ---------------------------------------------------------------------------
# _normalize_evidence_key tests
# ---------------------------------------------------------------------------


class TestNormalizeEvidenceKey:
    """Test evidence key normalization."""

    def test_basic_normalization(self):
        """Key should be type:normalized_value."""
        result = _normalize_evidence_key("upi", "Fraud@OkSBI")
        assert result == "upi:fraud@oksbi"

    def test_spaces_removed(self):
        """Spaces should be stripped from value."""
        result = _normalize_evidence_key("phone", "98765 43210")
        assert result == "phone:9876543210"

    def test_case_normalized(self):
        """Value should be lowercased."""
        result = _normalize_evidence_key("email", "Scammer@Gmail.COM")
        assert result == "email:scammer@gmail.com"

    def test_type_preserved(self):
        """Evidence type prefix should be preserved as-is."""
        result = _normalize_evidence_key("bank", "12345678901")
        assert result.startswith("bank:")


# ---------------------------------------------------------------------------
# find_matching_evidence tests
# ---------------------------------------------------------------------------


class TestFindMatchingEvidence:
    """Test cross-session evidence matching (in-memory)."""

    def test_no_matches_empty_index(self, _force_memory_fallback):
        """No matches when evidence index is empty."""
        result = find_matching_evidence({"upiIds": ["test@oksbi"]})
        assert result["matches"] == []
        assert result["total_matching_sessions"] == 0
        assert result["is_known_scammer"] is False

    def test_single_match(self, _force_memory_fallback):
        """Single matching UPI across sessions."""
        # Seed the index
        key = _normalize_evidence_key("upi", "fraud@oksbi")
        _memory_evidence_index[key] = {
            "type": "upi",
            "value": "fraud@oksbi",
            "sessions": ["session-old"],
            "scam_types": ["KYC_BANKING"],
        }

        result = find_matching_evidence(
            {"upiIds": ["fraud@oksbi"]},
            exclude_session="session-new",
        )

        assert len(result["matches"]) == 1
        assert result["total_matching_sessions"] == 1
        assert result["is_known_scammer"] is True

    def test_multi_match(self, _force_memory_fallback):
        """Multiple evidence types matching."""
        key_upi = _normalize_evidence_key("upi", "fraud@oksbi")
        key_phone = _normalize_evidence_key("phone", "9876543210")
        _memory_evidence_index[key_upi] = {
            "type": "upi",
            "value": "fraud@oksbi",
            "sessions": ["s1", "s2"],
            "scam_types": ["KYC_BANKING"],
        }
        _memory_evidence_index[key_phone] = {
            "type": "phone",
            "value": "9876543210",
            "sessions": ["s1"],
            "scam_types": ["KYC_BANKING"],
        }

        result = find_matching_evidence(
            {"upiIds": ["fraud@oksbi"], "phoneNumbers": ["9876543210"]},
            exclude_session="s3",
        )

        assert len(result["matches"]) == 2
        assert result["total_matching_sessions"] == 2  # s1 and s2

    def test_exclude_session_filters_self(self, _force_memory_fallback):
        """Excluded session should not appear in results."""
        key = _normalize_evidence_key("upi", "fraud@oksbi")
        _memory_evidence_index[key] = {
            "type": "upi",
            "value": "fraud@oksbi",
            "sessions": ["s1"],
            "scam_types": ["KYC_BANKING"],
        }

        result = find_matching_evidence(
            {"upiIds": ["fraud@oksbi"]},
            exclude_session="s1",
        )

        # s1 is excluded — no matches remain
        assert result["matches"] == []
        assert result["is_known_scammer"] is False

    def test_empty_evidence_returns_empty(self, _force_memory_fallback):
        """No search keys → empty result."""
        result = find_matching_evidence({})
        assert result["matches"] == []
        assert result["total_matching_sessions"] == 0
