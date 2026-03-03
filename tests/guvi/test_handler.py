"""
Tests for GUVI webhook handler — process_honeypot_request() and validate_api_key().

Mocks all external services: Gemini, Firestore, callback scheduler, rate limiter.
"""

import os
import sys
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Mock heavy transitive dependencies before importing handler.
# These modules are not installed in the test environment.
# ---------------------------------------------------------------------------

_MOCKED_MODULES = [
    "firebase_functions",
    "firebase_functions.https_fn",
    "firebase_admin",
    "firebase_admin.firestore",
    "google.genai",
    "google.genai.types",
    "google.cloud.tasks_v2",
    "google.protobuf.timestamp_pb2",
    "google.cloud.firestore_v1",
    "pybreaker",
    "pythonjsonlogger",
    "pythonjsonlogger.jsonlogger",
]
_saved = {}
for mod in _MOCKED_MODULES:
    if mod not in sys.modules:
        _saved[mod] = None
        sys.modules[mod] = MagicMock()

from functions.guvi.handler import (  # noqa: E402
    _compute_engagement_duration,
    _compute_scam_detected,
    _generate_per_turn_agent_notes,
    process_honeypot_request,
)
from functions.guvi.models import ExtractedIntelligence, SessionState  # noqa: E402

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def _patch_externals():
    """Patch all external services used by process_honeypot_request."""
    mock_gemini = MagicMock()
    mock_gemini.classify_scam.return_value = {
        "classification": "KYC_BANKING",
        "confidence": 0.85,
        "reasoning": "KYC scam detected",
        "red_flags": ["KYC", "blocked"],
    }
    mock_gemini.generate_persona_response.return_value = (
        "Arey bhai, mujhe samajh nahi aa raha"
    )

    # Use functions.guvi.handler prefix since that's the import path in this test
    _MOD = "functions.guvi.handler"
    patches = {
        "gemini": patch(f"{_MOD}.get_gemini_client", return_value=mock_gemini),
        "get_session": patch(f"{_MOD}.get_session", return_value=None),
        "save_session": patch(f"{_MOD}.save_session", return_value=True),
        "batch_update": patch(f"{_MOD}.batch_update_session", return_value=True),
        "merge_evidence": patch(
            f"{_MOD}.merge_evidence_locally",
            return_value=ExtractedIntelligence().model_dump(),
        ),
        "callback_service": patch(f"{_MOD}.GuviCallbackService"),
        "rate_limit": patch(f"{_MOD}.check_rate_limit", return_value=(True, "")),
        "store_evidence_index": patch(f"{_MOD}.store_evidence_index", return_value=True),
        "find_matching": patch(
            f"{_MOD}.find_matching_evidence",
            return_value={
                "matches": [],
                "total_matching_sessions": 0,
                "known_scam_types": [],
                "is_known_scammer": False,
            },
        ),
    }

    started = {k: p.start() for k, p in patches.items()}
    yield started, mock_gemini
    for p in patches.values():
        p.stop()


# ---------------------------------------------------------------------------
# process_honeypot_request tests
# ---------------------------------------------------------------------------


class TestProcessHoneypotRequest:
    """Test the core handler logic."""

    def test_valid_single_turn_request(self, sample_guvi_request, _patch_externals):
        """Valid single-turn request returns success response with all scoring fields."""
        result = process_honeypot_request(sample_guvi_request)

        assert result["status"] == "success"
        assert "reply" in result
        assert len(result["reply"]) > 0
        # Scoring fields present
        assert "scamDetected" in result
        assert isinstance(result["scamDetected"], bool)
        assert "extractedIntelligence" in result
        assert isinstance(result["extractedIntelligence"], dict)
        assert "engagementMetrics" in result
        assert isinstance(result["engagementMetrics"], dict)
        assert "agentNotes" in result
        assert isinstance(result["agentNotes"], str)
        # Milestone 1: Response Structure fields
        assert result["sessionId"] == "test-session-001"
        assert result["scamType"] is not None
        assert result["confidenceLevel"] is not None
        assert result["totalMessagesExchanged"] is not None
        assert result["engagementDurationSeconds"] is not None

    def test_valid_multi_turn_request(self, sample_multi_turn_request, _patch_externals):
        """Multi-turn request with UPI evidence returns success."""
        result = process_honeypot_request(sample_multi_turn_request)

        assert result["status"] == "success"
        assert "reply" in result

    def test_invalid_request_missing_session_id(self, _patch_externals):
        """Request missing sessionId returns 200 fallback with stalling reply."""
        bad_request = {
            "message": {"sender": "scammer", "text": "hello", "timestamp": 123},
            "metadata": {"channel": "SMS", "language": "English", "locale": "IN"},
        }
        result = process_honeypot_request(bad_request)
        assert result["status"] == "success"
        assert "network slow" in result["reply"]
        assert result["scamDetected"] is False
        assert "Error fallback" in result["agentNotes"]

    def test_invalid_request_missing_message(self, _patch_externals):
        """Request missing message field returns 200 fallback."""
        bad_request = {
            "sessionId": "test",
            "metadata": {"channel": "SMS", "language": "English", "locale": "IN"},
        }
        result = process_honeypot_request(bad_request)
        assert result["status"] == "success"
        assert result["sessionId"] == "test"
        assert "Error fallback" in result["agentNotes"]

    def test_rate_limited_request(self, sample_guvi_request, _patch_externals):
        """Rate-limited request returns success with scoring fields."""
        mocks, _ = _patch_externals
        mocks["rate_limit"].return_value = (False, "Rate limit reached")

        result = process_honeypot_request(sample_guvi_request)

        assert result["status"] == "success"
        assert "reply" in result
        # Scoring fields present even on rate-limited responses
        assert result["scamDetected"] is False
        assert result["extractedIntelligence"] is not None
        assert result["engagementMetrics"] is not None
        assert result["agentNotes"] is not None
        # sessionId echoed back even on rate-limited responses
        assert result["sessionId"] == "test-session-001"

    def test_callback_sent_on_turn_3(self, sample_guvi_request, _patch_externals):
        """Callback fires on turn 3 (actual_message_count >= CALLBACK_MIN_TURN)."""
        mocks, _ = _patch_externals
        # Simulate existing session at message_count=2 → actual_message_count=3
        mocks["get_session"].return_value = {
            "persona": "sharma_uncle",
            "scam_type": "KYC_BANKING",
            "confidence": 0.85,
            "state": "ENGAGING",
            "message_count": 2,
            "callback_sent": False,
            "extracted_evidence": {},
            "started_at": "2026-02-21T10:00:00",
        }
        mock_service_instance = MagicMock()
        mock_service_instance.send_final_result.return_value = True
        mocks["callback_service"].return_value = mock_service_instance

        process_honeypot_request(sample_guvi_request)

        mock_service_instance.send_final_result.assert_called_once()

    def test_callback_sent_on_turn_1(self, sample_guvi_request, _patch_externals):
        """Callback fires on turn 1 (CALLBACK_MIN_TURN=1 for GUVI evaluator coverage)."""
        mocks, _ = _patch_externals
        # Default: new session (get_session=None) → message_count=0 → actual=1
        mock_service_instance = MagicMock()
        mock_service_instance.send_final_result.return_value = True
        mocks["callback_service"].return_value = mock_service_instance

        process_honeypot_request(sample_guvi_request)

        mock_service_instance.send_final_result.assert_called_once()

    def test_callback_sent_on_turn_2(self, sample_guvi_request, _patch_externals):
        """Callback fires on turn 2 (every turn from CALLBACK_MIN_TURN=1 onward)."""
        mocks, _ = _patch_externals
        mocks["get_session"].return_value = {
            "persona": "sharma_uncle",
            "scam_type": "KYC_BANKING",
            "confidence": 0.85,
            "state": "ENGAGING",
            "message_count": 1,
            "callback_sent": False,
            "extracted_evidence": {},
            "started_at": "2026-02-21T10:00:00",
        }
        mock_service_instance = MagicMock()
        mock_service_instance.send_final_result.return_value = True
        mocks["callback_service"].return_value = mock_service_instance

        process_honeypot_request(sample_guvi_request)

        mock_service_instance.send_final_result.assert_called_once()

    def test_callback_sent_on_subsequent_turns(self, sample_guvi_request, _patch_externals):
        """Callback fires on every turn from turn 3 onward (turn 7 here)."""
        mocks, _ = _patch_externals
        mocks["get_session"].return_value = {
            "persona": "sharma_uncle",
            "scam_type": "KYC_BANKING",
            "confidence": 0.85,
            "state": "ENGAGING",
            "message_count": 6,
            "callback_sent": False,
            "extracted_evidence": {},
            "started_at": "2026-02-21T10:00:00",
        }
        mock_service_instance = MagicMock()
        mock_service_instance.send_final_result.return_value = True
        mocks["callback_service"].return_value = mock_service_instance

        process_honeypot_request(sample_guvi_request)

        mock_service_instance.send_final_result.assert_called_once()

    def test_callback_uses_merged_evidence_not_stale_session(
        self, sample_guvi_request, _patch_externals
    ):
        """Callback session must carry merged evidence from current turn, not stale Firestore data."""
        mocks, _ = _patch_externals
        # Simulate turn 3 so callback fires
        mocks["get_session"].return_value = {
            "persona": "sharma_uncle",
            "scam_type": "KYC_BANKING",
            "confidence": 0.85,
            "state": "ENGAGING",
            "message_count": 2,
            "callback_sent": False,
            "extracted_evidence": {},
            "started_at": "2026-02-21T10:00:00",
        }

        # Simulate merge returning a UPI ID found in the current turn
        merged = ExtractedIntelligence(upiIds=["fraud@oksbi"]).model_dump()
        mocks["merge_evidence"].return_value = merged

        mock_service_instance = MagicMock()
        mock_service_instance.send_final_result.return_value = True
        mocks["callback_service"].return_value = mock_service_instance

        process_honeypot_request(sample_guvi_request)

        # Extract the SessionState passed to send_final_result
        call_args = mock_service_instance.send_final_result.call_args
        session_arg = call_args[0][0]

        # Should carry the merged evidence (UPI from this turn), not the empty stale session
        assert session_arg.extracted_evidence.upiIds == ["fraud@oksbi"]

    def test_callback_passes_scam_detected(self, sample_guvi_request, _patch_externals):
        """Callback receives scam_detected computed by handler's _compute_scam_detected."""
        mocks, _ = _patch_externals
        mocks["get_session"].return_value = {
            "persona": "sharma_uncle",
            "scam_type": "KYC_BANKING",
            "confidence": 0.85,
            "state": "ENGAGING",
            "message_count": 2,
            "callback_sent": False,
            "extracted_evidence": {},
            "started_at": "2026-02-21T10:00:00",
        }
        mock_service_instance = MagicMock()
        mock_service_instance.send_final_result.return_value = True
        mocks["callback_service"].return_value = mock_service_instance

        process_honeypot_request(sample_guvi_request)

        call_args = mock_service_instance.send_final_result.call_args
        # scam_detected should be passed as keyword argument (KYC_BANKING → always True)
        assert call_args.kwargs.get("scam_detected") is True

    def test_source_stored_in_batch_update(self, sample_guvi_request, _patch_externals):
        """Source field should be included in the Firestore batch update."""
        mocks, _ = _patch_externals

        process_honeypot_request(sample_guvi_request)

        # batch_update_session is called with session_id and a dict of updates
        mocks["batch_update"].assert_called_once()
        _, call_kwargs = mocks["batch_update"].call_args
        if not call_kwargs:
            call_args = mocks["batch_update"].call_args[0]
            updates = call_args[1]
        else:
            updates = call_kwargs
        assert updates.get("source") == "guvi"

    def test_engagement_metrics_in_response(self, sample_guvi_request, _patch_externals):
        """Engagement metrics should have non-negative duration and correct message count."""
        result = process_honeypot_request(sample_guvi_request)

        metrics = result["engagementMetrics"]
        assert metrics["engagementDurationSeconds"] >= 0
        assert metrics["totalMessagesExchanged"] >= 1

    def test_testing_source_stored(self, _patch_externals):
        """Testing source should be passed through to Firestore."""
        mocks, _ = _patch_externals

        request_data = {
            "sessionId": "test-session-src",
            "source": "testing",
            "message": {
                "sender": "scammer",
                "text": "Your account is blocked",
                "timestamp": 1770005528731,
            },
            "conversationHistory": [],
            "metadata": {"channel": "SMS", "language": "English", "locale": "IN"},
        }
        process_honeypot_request(request_data)

        mocks["batch_update"].assert_called_once()
        call_args = mocks["batch_update"].call_args[0]
        updates = call_args[1]
        assert updates.get("source") == "testing"


# ---------------------------------------------------------------------------
# validate_api_key tests
# ---------------------------------------------------------------------------


class TestValidateApiKey:
    """Test API key validation logic."""

    def test_valid_key_passes(self):
        """Correct API key returns True."""
        from functions.guvi.handler import validate_api_key

        mock_request = MagicMock()
        mock_request.headers = {"x-api-key": "test-key-123"}

        with patch.dict(os.environ, {"SCAMSHIELD_API_KEY": "test-key-123"}, clear=False):
            assert validate_api_key(mock_request) is True

    def test_invalid_key_fails(self):
        """Wrong API key returns False."""
        from functions.guvi.handler import validate_api_key

        mock_request = MagicMock()
        mock_request.headers = {"x-api-key": "wrong-key"}

        with patch.dict(os.environ, {"SCAMSHIELD_API_KEY": "test-key-123"}, clear=False):
            assert validate_api_key(mock_request) is False

    def test_missing_key_header_fails(self):
        """Request without x-api-key header returns False."""
        from functions.guvi.handler import validate_api_key

        mock_request = MagicMock()
        mock_request.headers = {}

        with patch.dict(os.environ, {"SCAMSHIELD_API_KEY": "test-key-123"}, clear=False):
            assert validate_api_key(mock_request) is False

    def test_no_env_key_dev_mode_allows(self):
        """Missing SCAMSHIELD_API_KEY in dev allows all requests."""
        from functions.guvi.handler import validate_api_key

        mock_request = MagicMock()
        mock_request.headers = {}

        env = {k: v for k, v in os.environ.items() if k not in ("SCAMSHIELD_API_KEY", "K_SERVICE")}
        with patch.dict(os.environ, env, clear=True):
            assert validate_api_key(mock_request) is True

    def test_no_env_key_prod_mode_denies(self):
        """Missing SCAMSHIELD_API_KEY in prod (K_SERVICE set) denies all requests."""
        from functions.guvi.handler import validate_api_key

        mock_request = MagicMock()
        mock_request.headers = {"x-api-key": "anything"}

        env = {k: v for k, v in os.environ.items() if k != "SCAMSHIELD_API_KEY"}
        env["K_SERVICE"] = "guvi_honeypot"
        with patch.dict(os.environ, env, clear=True):
            assert validate_api_key(mock_request) is False


# ---------------------------------------------------------------------------
# _compute_scam_detected tests
# ---------------------------------------------------------------------------


class TestComputeScamDetected:
    """Test per-turn scamDetected computation logic."""

    def test_not_scam_with_upi_returns_true(self):
        """NOT_SCAM but with UPI evidence should still detect."""
        evidence = ExtractedIntelligence(upiIds=["fraud@oksbi"])
        assert _compute_scam_detected("NOT_SCAM", 0.3, evidence) is True

    def test_not_scam_with_bank_returns_true(self):
        """NOT_SCAM but with bank account should still detect."""
        evidence = ExtractedIntelligence(bankAccounts=["12345678901"])
        assert _compute_scam_detected("NOT_SCAM", 0.3, evidence) is True

    def test_not_scam_without_evidence_returns_false(self):
        """NOT_SCAM with no evidence is not detected."""
        evidence = ExtractedIntelligence()
        assert _compute_scam_detected("NOT_SCAM", 0.9, evidence) is False

    def test_high_confidence_returns_true(self):
        """Confidence > 0.7 triggers detection even without evidence."""
        evidence = ExtractedIntelligence()
        assert _compute_scam_detected("KYC_BANKING", 0.8, evidence) is True

    def test_classified_scam_type_always_true(self):
        """Any classified scam type (not UNKNOWN/NOT_SCAM) → always True."""
        evidence = ExtractedIntelligence()
        assert _compute_scam_detected("KYC_BANKING", 0.3, evidence) is True
        assert _compute_scam_detected("DIGITAL_ARREST", 0.1, evidence) is True
        assert _compute_scam_detected("JOB_SCAM", 0.0, evidence) is True
        assert _compute_scam_detected("LOTTERY_PRIZE", 0.7, evidence) is True
        assert _compute_scam_detected("SEXTORTION", 0.5, evidence) is True

    def test_three_keywords_returns_true(self):
        """3+ suspicious keywords triggers detection (UNKNOWN type)."""
        evidence = ExtractedIntelligence(
            suspiciousKeywords=["KYC", "OTP", "urgent"]
        )
        assert _compute_scam_detected("UNKNOWN", 0.3, evidence) is True

    def test_medium_confidence_with_phone(self):
        """Confidence > 0.5 + phone numbers triggers detection (UNKNOWN type)."""
        evidence = ExtractedIntelligence(phoneNumbers=["9876543210"])
        assert _compute_scam_detected("UNKNOWN", 0.6, evidence) is True

    def test_unknown_type_low_confidence_no_evidence(self):
        """UNKNOWN with low confidence and no evidence → False."""
        evidence = ExtractedIntelligence()
        assert _compute_scam_detected("UNKNOWN", 0.3, evidence) is False

    def test_unknown_type_moderate_confidence(self):
        """UNKNOWN with confidence > 0.5 → True."""
        evidence = ExtractedIntelligence()
        assert _compute_scam_detected("UNKNOWN", 0.6, evidence) is True

    def test_unknown_with_two_keywords(self):
        """UNKNOWN with 2+ keywords → True."""
        evidence = ExtractedIntelligence(suspiciousKeywords=["KYC", "OTP"])
        assert _compute_scam_detected("UNKNOWN", 0.3, evidence) is True

    def test_unknown_with_phone_only(self):
        """UNKNOWN with phone number → True (phone counts as evidence)."""
        evidence = ExtractedIntelligence(phoneNumbers=["9876543210"])
        assert _compute_scam_detected("UNKNOWN", 0.3, evidence) is True


# ---------------------------------------------------------------------------
# _compute_engagement_duration tests
# ---------------------------------------------------------------------------


class TestComputeEngagementDuration:
    """Test engagement duration computation."""

    def test_returns_positive_duration(self):
        """Session started 30s ago should return ~30s."""
        from datetime import datetime, timedelta

        session = SessionState(
            guvi_session_id="test",
            started_at=datetime.utcnow() - timedelta(seconds=30),
        )
        duration = _compute_engagement_duration(session)
        assert 28.0 <= duration <= 35.0

    def test_future_start_clamps_to_zero(self):
        """If started_at is in the future, duration should be 0."""
        from datetime import datetime, timedelta

        session = SessionState(
            guvi_session_id="test",
            started_at=datetime.utcnow() + timedelta(seconds=60),
        )
        duration = _compute_engagement_duration(session)
        assert duration == 0.0


# ---------------------------------------------------------------------------
# _generate_per_turn_agent_notes tests
# ---------------------------------------------------------------------------


class TestGeneratePerTurnAgentNotes:
    """Test per-turn agent notes generation."""

    def test_basic_format(self):
        """Notes should contain scam type, confidence, persona, turn."""
        evidence = ExtractedIntelligence()
        notes = _generate_per_turn_agent_notes(
            "KYC_BANKING", 0.85, "sharma_uncle", evidence, 5
        )
        assert "KYC_BANKING" in notes
        assert "85%" in notes
        assert "sharma_uncle" in notes
        assert "Turn: 5" in notes

    def test_with_evidence(self):
        """Notes should include evidence summary when present."""
        evidence = ExtractedIntelligence(
            upiIds=["fraud@oksbi"],
            bankAccounts=["12345678901"],
        )
        notes = _generate_per_turn_agent_notes(
            "KYC_BANKING", 0.9, "sharma_uncle", evidence, 10
        )
        assert "UPI:" in notes
        assert "fraud@oksbi" in notes
        assert "Bank:" in notes

    def test_no_evidence_section(self):
        """Notes without evidence should not contain 'Evidence:' section."""
        evidence = ExtractedIntelligence()
        notes = _generate_per_turn_agent_notes(
            "NOT_SCAM", 0.2, "vikram", evidence, 1
        )
        assert "Evidence:" not in notes

    def test_phishing_links_truncated(self):
        """Only first 2 phishing links should appear in notes."""
        evidence = ExtractedIntelligence(
            phishingLinks=["http://a.xyz", "http://b.xyz", "http://c.xyz"]
        )
        notes = _generate_per_turn_agent_notes(
            "PHISHING", 0.7, "lakshmi_aunty", evidence, 3
        )
        assert "URLs:" in notes
        # Only first 2 links shown ([:2] in source)
        assert "http://c.xyz" not in notes
