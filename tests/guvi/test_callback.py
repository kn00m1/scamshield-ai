"""
Tests for GUVI callback service.

Covers send_final_result, retry logic, circuit breaker,
scamDetected conditions, and agent notes generation.
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pybreaker  # noqa: F401 — needed at runtime by callback module
import pytest

# Import via the module path used by the source code (not functions. prefix)
# to avoid Pydantic class identity mismatch between two import paths.
from guvi.callback import MAX_RETRIES, GuviCallbackService, callback_breaker
from guvi.models import ExtractedIntelligence, SessionState

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def callback_service():
    """Fresh callback service with mocked HTTP client."""
    service = GuviCallbackService(api_key="test-api-key")
    service.client = MagicMock()
    return service


@pytest.fixture
def session_with_evidence():
    """Session with UPI and bank evidence for testing scamDetected logic."""
    return SessionState(
        guvi_session_id="test-session-001",
        persona="sharma_uncle",
        scam_type="KYC_BANKING",
        confidence=0.85,
        state="EXTRACTING",
        message_count=10,
        started_at=datetime.utcnow(),
        last_activity=datetime.utcnow(),
        callback_sent=False,
        extracted_evidence=ExtractedIntelligence(
            upiIds=["fraud@oksbi"],
            bankAccounts=["12345678901234"],
            phoneNumbers=["9876543210"],
            suspiciousKeywords=["KYC", "blocked", "urgent"],
        ),
    )


@pytest.fixture
def session_no_evidence():
    """Session with no evidence for testing scamDetected=False."""
    return SessionState(
        guvi_session_id="test-session-002",
        persona="sharma_uncle",
        scam_type="UNKNOWN",
        confidence=0.3,
        state="INITIAL",
        message_count=2,
        started_at=datetime.utcnow(),
        last_activity=datetime.utcnow(),
        callback_sent=False,
        extracted_evidence=ExtractedIntelligence(),
    )


# ---------------------------------------------------------------------------
# send_final_result tests
# ---------------------------------------------------------------------------


class TestSendFinalResult:
    """Test the main callback send method."""

    def test_successful_send(self, callback_service, session_with_evidence):
        """Successful HTTP 200 returns True."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        callback_service.client.post.return_value = mock_response

        # Reset circuit breaker state
        callback_breaker.close()

        result = callback_service.send_final_result(
            session=session_with_evidence,
            scam_type="KYC_BANKING",
            total_messages=10,
        )

        assert result is True
        callback_service.client.post.assert_called_once()

    def test_http_500_raises_after_single_attempt(self, callback_service, session_with_evidence):
        """HTTP 500 raises after MAX_RETRIES=1 attempt (no retry — next turn retries with fresher data)."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"
        callback_service.client.post.return_value = mock_response

        callback_breaker.close()

        with patch("guvi.callback.time.sleep"):
            # _send_with_retries raises ConnectionError after exhausting retries,
            # which propagates through the circuit breaker
            with pytest.raises(ConnectionError):
                callback_service.send_final_result(
                    session=session_with_evidence,
                    scam_type="KYC_BANKING",
                    total_messages=10,
                )
            assert callback_service.client.post.call_count == MAX_RETRIES

    def test_connection_error_raises_after_single_attempt(self, callback_service, session_with_evidence):
        """Connection error raises after MAX_RETRIES=1 attempt."""
        callback_service.client.post.side_effect = ConnectionError("Network unreachable")

        callback_breaker.close()

        with patch("guvi.callback.time.sleep"):
            with pytest.raises(ConnectionError):
                callback_service.send_final_result(
                    session=session_with_evidence,
                    scam_type="KYC_BANKING",
                    total_messages=10,
                )
            assert callback_service.client.post.call_count == MAX_RETRIES


class TestScamDetectedLogic:
    """Test all 5 scamDetected conditions."""

    def test_high_confidence_detected(self, callback_service):
        """Confidence > 0.7 → scamDetected=True."""
        session = SessionState(
            guvi_session_id="t1",
            confidence=0.8,
            extracted_evidence=ExtractedIntelligence(),
        )
        mock_response = MagicMock(status_code=200)
        callback_service.client.post.return_value = mock_response

        callback_breaker.close()

        callback_service.send_final_result(session, "KYC_BANKING", 5)

        call_args = callback_service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["scamDetected"] is True

    def test_upi_detected(self, callback_service):
        """UPI ID present → scamDetected=True regardless of confidence."""
        session = SessionState(
            guvi_session_id="t2",
            confidence=0.3,
            extracted_evidence=ExtractedIntelligence(upiIds=["fraud@oksbi"]),
        )
        mock_response = MagicMock(status_code=200)
        callback_service.client.post.return_value = mock_response

        callback_breaker.close()

        callback_service.send_final_result(session, "UNKNOWN", 5)

        call_args = callback_service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["scamDetected"] is True

    def test_bank_account_detected(self, callback_service):
        """Bank account present → scamDetected=True."""
        session = SessionState(
            guvi_session_id="t3",
            confidence=0.3,
            extracted_evidence=ExtractedIntelligence(bankAccounts=["12345678901"]),
        )
        mock_response = MagicMock(status_code=200)
        callback_service.client.post.return_value = mock_response

        callback_breaker.close()

        callback_service.send_final_result(session, "UNKNOWN", 5)

        call_args = callback_service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["scamDetected"] is True

    def test_keywords_detected(self, callback_service):
        """3+ suspicious keywords → scamDetected=True."""
        session = SessionState(
            guvi_session_id="t4",
            confidence=0.3,
            extracted_evidence=ExtractedIntelligence(
                suspiciousKeywords=["KYC", "OTP", "blocked"]
            ),
        )
        mock_response = MagicMock(status_code=200)
        callback_service.client.post.return_value = mock_response

        callback_breaker.close()

        callback_service.send_final_result(session, "UNKNOWN", 5)

        call_args = callback_service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["scamDetected"] is True

    def test_medium_confidence_plus_phone(self, callback_service):
        """Confidence > 0.5 + phone number → scamDetected=True."""
        session = SessionState(
            guvi_session_id="t5",
            confidence=0.6,
            extracted_evidence=ExtractedIntelligence(phoneNumbers=["9876543210"]),
        )
        mock_response = MagicMock(status_code=200)
        callback_service.client.post.return_value = mock_response

        callback_breaker.close()

        callback_service.send_final_result(session, "UNKNOWN", 5)

        call_args = callback_service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["scamDetected"] is True

    def test_no_evidence_low_confidence_not_detected(self, callback_service):
        """Low confidence + no evidence → scamDetected=False."""
        session = SessionState(
            guvi_session_id="t6",
            confidence=0.3,
            extracted_evidence=ExtractedIntelligence(),
        )
        mock_response = MagicMock(status_code=200)
        callback_service.client.post.return_value = mock_response

        callback_breaker.close()

        callback_service.send_final_result(session, "UNKNOWN", 5)

        call_args = callback_service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["scamDetected"] is False

    def test_classified_scam_type_always_detected(self, callback_service):
        """Any classified scam type (not UNKNOWN/NOT_SCAM) → scamDetected=True regardless of confidence."""
        session = SessionState(
            guvi_session_id="t7",
            confidence=0.3,
            extracted_evidence=ExtractedIntelligence(),
        )
        mock_response = MagicMock(status_code=200)
        callback_service.client.post.return_value = mock_response

        callback_breaker.close()

        callback_service.send_final_result(session, "KYC_BANKING", 5)

        call_args = callback_service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["scamDetected"] is True

    def test_explicit_scam_detected_overrides_internal(self, callback_service):
        """Caller-provided scam_detected takes priority over internal logic."""
        session = SessionState(
            guvi_session_id="t8",
            confidence=0.3,
            extracted_evidence=ExtractedIntelligence(),
        )
        mock_response = MagicMock(status_code=200)
        callback_service.client.post.return_value = mock_response

        callback_breaker.close()

        # Internal logic for UNKNOWN + low confidence + no evidence → False
        # But caller passes True → should override
        callback_service.send_final_result(session, "UNKNOWN", 5, scam_detected=True)

        call_args = callback_service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["scamDetected"] is True

    def test_explicit_scam_detected_false_overrides(self, callback_service):
        """Caller can force scamDetected=False even for classified type."""
        session = SessionState(
            guvi_session_id="t9",
            confidence=0.85,
            extracted_evidence=ExtractedIntelligence(upiIds=["fraud@oksbi"]),
        )
        mock_response = MagicMock(status_code=200)
        callback_service.client.post.return_value = mock_response

        callback_breaker.close()

        # Internal logic for KYC_BANKING → True, but caller overrides to False
        callback_service.send_final_result(session, "KYC_BANKING", 5, scam_detected=False)

        call_args = callback_service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["scamDetected"] is False


class TestApiKeyResolution:
    """Test that callback service reads the correct env var."""

    def test_explicit_api_key(self):
        """Explicit api_key takes priority over env var."""
        service = GuviCallbackService(api_key="explicit-key")
        assert service.api_key == "explicit-key"

    def test_reads_scamshield_api_key_env(self, monkeypatch):
        """Falls back to SCAMSHIELD_API_KEY env var when no explicit key."""
        monkeypatch.setenv("SCAMSHIELD_API_KEY", "env-key")
        service = GuviCallbackService()
        assert service.api_key == "env-key"

    def test_empty_key_when_unset(self, monkeypatch):
        """Returns empty string when no key is available."""
        monkeypatch.delenv("SCAMSHIELD_API_KEY", raising=False)
        monkeypatch.delenv("K_SERVICE", raising=False)
        service = GuviCallbackService()
        assert service.api_key == ""

    def test_logs_error_in_production_when_missing(self, monkeypatch, caplog):
        """Logs error if key is missing and K_SERVICE is set (production)."""
        monkeypatch.delenv("SCAMSHIELD_API_KEY", raising=False)
        monkeypatch.setenv("K_SERVICE", "send_delayed_callback")
        import logging

        with caplog.at_level(logging.ERROR, logger="guvi.callback"):
            GuviCallbackService()
        assert "SCAMSHIELD_API_KEY not set" in caplog.text


class TestGenerateAgentNotes:
    """Test agent notes generation."""

    def test_agent_notes_contains_scam_type(self, callback_service, session_with_evidence):
        """Agent notes should mention the scam type."""
        notes = callback_service._generate_agent_notes(
            session_with_evidence, "KYC_BANKING", 10
        )
        assert "KYC" in notes

    def test_agent_notes_contains_evidence(self, callback_service, session_with_evidence):
        """Agent notes should summarize extracted evidence."""
        notes = callback_service._generate_agent_notes(
            session_with_evidence, "KYC_BANKING", 10
        )
        assert "UPI" in notes
        assert "Bank" in notes or "bank" in notes

    def test_agent_notes_no_evidence(self, callback_service, session_no_evidence):
        """Agent notes for empty evidence should indicate nothing extracted."""
        notes = callback_service._generate_agent_notes(
            session_no_evidence, "UNKNOWN", 2
        )
        assert "No high-value evidence" in notes

    def test_agent_notes_is_string(self, callback_service, session_with_evidence):
        """Agent notes should return a non-empty string."""
        notes = callback_service._generate_agent_notes(
            session_with_evidence, "KYC_BANKING", 10
        )
        assert isinstance(notes, str)
        assert len(notes) > 0
