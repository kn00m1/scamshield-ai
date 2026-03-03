"""
Tests for NOT_SCAM handling in the orchestrator.

Covers strategy adjustment, reclassification triggers,
and interaction with callback scam_detected logic.
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from engine.orchestrator import Orchestrator, determine_strategy_adjustment
from guvi.models import ExtractedIntelligence, GuviMetadata, SessionState

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def not_scam_session():
    """Session classified as NOT_SCAM with high confidence."""
    return SessionState(
        guvi_session_id="test-not-scam-001",
        persona="sharma_uncle",
        scam_type="NOT_SCAM",
        confidence=0.9,
        state="ENGAGING",
        message_count=5,
        started_at=datetime.utcnow(),
        last_activity=datetime.utcnow(),
        callback_sent=False,
        extracted_evidence=ExtractedIntelligence(),
        strategy_state="BUILDING_TRUST",
        messages_since_evidence=5,
    )


@pytest.fixture
def scam_session():
    """Session classified as KYC_BANKING scam."""
    return SessionState(
        guvi_session_id="test-scam-001",
        persona="sharma_uncle",
        scam_type="KYC_BANKING",
        confidence=0.85,
        state="ENGAGING",
        message_count=5,
        started_at=datetime.utcnow(),
        last_activity=datetime.utcnow(),
        callback_sent=False,
        extracted_evidence=ExtractedIntelligence(),
        strategy_state="BUILDING_TRUST",
        messages_since_evidence=3,
    )


@pytest.fixture
def empty_evidence():
    """Empty evidence object."""
    return ExtractedIntelligence()


@pytest.fixture
def evidence_with_upi():
    """Evidence with a UPI ID extracted."""
    return ExtractedIntelligence(upiIds=["fraud@oksbi"])


# ---------------------------------------------------------------------------
# Strategy adjustment tests
# ---------------------------------------------------------------------------


class TestStrategyAdjustmentNotScam:
    """Verify strategy stays at BUILDING_TRUST for NOT_SCAM conversations."""

    def test_strategy_no_escalation_for_not_scam(self, not_scam_session, empty_evidence):
        """NOT_SCAM should stay at BUILDING_TRUST regardless of message count."""
        result = determine_strategy_adjustment(
            session=not_scam_session,
            evidence=empty_evidence,
            scammer_message="Hello, I am Rohit's friend. How are you uncle?",
            scam_type="NOT_SCAM",
        )

        assert result["new_strategy"] == "BUILDING_TRUST"
        assert result["adjustment_reason"] is None
        assert "natural conversation" in result["tactics_suggestion"]

    def test_strategy_no_extraction_for_not_scam_high_message_count(self, empty_evidence):
        """NOT_SCAM should NOT escalate to EXTRACTING even after many messages."""
        session = SessionState(
            guvi_session_id="test-not-scam-002",
            confidence=0.9,
            message_count=20,
            strategy_state="BUILDING_TRUST",
        )

        result = determine_strategy_adjustment(
            session=session,
            evidence=empty_evidence,
            scammer_message="Let's meet for tea sometime.",
            scam_type="NOT_SCAM",
        )

        assert result["new_strategy"] == "BUILDING_TRUST"
        assert result["new_strategy"] != "EXTRACTING"
        assert result["new_strategy"] != "DIRECT_PROBE"

    def test_strategy_escalates_normally_for_scam(self, scam_session, empty_evidence):
        """Regular scam sessions should still escalate as before."""
        result = determine_strategy_adjustment(
            session=scam_session,
            evidence=empty_evidence,
            scammer_message="Your KYC is expired, you must update immediately.",
            scam_type="KYC_BANKING",
        )

        # With msg_count=5 and confidence=0.85, should escalate to EXTRACTING
        assert result["new_strategy"] == "EXTRACTING"
        assert result["adjustment_reason"] is not None

    def test_strategy_default_unknown_scam_type(self, scam_session, empty_evidence):
        """Default scam_type='UNKNOWN' should use normal escalation logic."""
        result = determine_strategy_adjustment(
            session=scam_session,
            evidence=empty_evidence,
            scammer_message="You must pay the fine now.",
        )

        # Default scam_type is UNKNOWN, should still escalate
        assert result["new_strategy"] == "EXTRACTING"


# ---------------------------------------------------------------------------
# Reclassification tests
# ---------------------------------------------------------------------------


class TestReclassificationForNotScam:
    """Verify that NOT_SCAM sessions get reclassified on subsequent messages."""

    @patch("engine.orchestrator.GeminiClient")
    def test_reclassification_triggers_for_not_scam(self, mock_gemini_cls):
        """NOT_SCAM sessions should re-run classification on each message."""
        mock_gemini = MagicMock()
        # First call returns NOT_SCAM, simulating re-classification
        mock_gemini.classify_scam.return_value = {
            "classification": "KYC_BANKING",
            "confidence": 0.85,
        }
        mock_gemini.generate_persona_response.return_value = "Test response"

        session = SessionState(
            guvi_session_id="test-reclass-001",
            scam_type="NOT_SCAM",
            confidence=0.9,
            state="ENGAGING",
            message_count=3,
        )

        orchestrator = Orchestrator(gemini_client=mock_gemini)
        result = orchestrator.process(
            session=session,
            new_message="Send Rs 1000 to update_kyc@oksbi to complete verification",
            conversation_history=[],
            metadata=GuviMetadata(channel="SMS", language="English", locale="IN"),
        )

        # Classifier should have been called (reclassification triggered)
        mock_gemini.classify_scam.assert_called_once()
        # Result should reflect the new classification
        assert result.scam_type == "KYC_BANKING"
        assert result.confidence == 0.85

    @patch("engine.orchestrator.GeminiClient")
    def test_no_reclassification_for_known_scam_type(self, mock_gemini_cls):
        """Sessions with a definitive scam_type should NOT be reclassified."""
        mock_gemini = MagicMock()
        mock_gemini.generate_persona_response.return_value = "Test response"

        session = SessionState(
            guvi_session_id="test-no-reclass-001",
            scam_type="KYC_BANKING",
            confidence=0.85,
            state="ENGAGING",
            message_count=3,
        )

        orchestrator = Orchestrator(gemini_client=mock_gemini)
        result = orchestrator.process(
            session=session,
            new_message="Pay the fine now",
            conversation_history=[],
            metadata=GuviMetadata(channel="SMS", language="English", locale="IN"),
        )

        # Classifier should NOT have been called (already classified as KYC_BANKING)
        mock_gemini.classify_scam.assert_not_called()
        assert result.scam_type == "KYC_BANKING"


# ---------------------------------------------------------------------------
# Callback scam_detected tests (integration with callback.py)
# ---------------------------------------------------------------------------


class TestCallbackNotScam:
    """Verify callback sends scamDetected=False for NOT_SCAM sessions."""

    def test_callback_scam_detected_false_for_not_scam(self):
        """NOT_SCAM session with no evidence → scamDetected=False."""
        from guvi.callback import GuviCallbackService, callback_breaker

        service = GuviCallbackService(api_key="test-key")
        service.client = MagicMock()
        mock_response = MagicMock(status_code=200)
        service.client.post.return_value = mock_response

        callback_breaker.close()

        session = SessionState(
            guvi_session_id="not-scam-cb-001",
            confidence=0.9,
            extracted_evidence=ExtractedIntelligence(),
        )

        service.send_final_result(session, scam_type="NOT_SCAM", total_messages=5)

        call_args = service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["scamDetected"] is False

    def test_callback_scam_detected_true_for_not_scam_with_upi(self):
        """NOT_SCAM session WITH UPI evidence → scamDetected=True (safety net)."""
        from guvi.callback import GuviCallbackService, callback_breaker

        service = GuviCallbackService(api_key="test-key")
        service.client = MagicMock()
        mock_response = MagicMock(status_code=200)
        service.client.post.return_value = mock_response

        callback_breaker.close()

        session = SessionState(
            guvi_session_id="not-scam-cb-002",
            confidence=0.9,
            extracted_evidence=ExtractedIntelligence(upiIds=["fraud@oksbi"]),
        )

        service.send_final_result(session, scam_type="NOT_SCAM", total_messages=5)

        call_args = service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        assert payload["scamDetected"] is True

    def test_callback_high_confidence_not_scam_still_false(self):
        """NOT_SCAM with high confidence but no evidence → scamDetected=False.

        This is the exact bug scenario: classifier returns NOT_SCAM 0.9,
        but old code treated confidence > 0.7 as scam.
        """
        from guvi.callback import GuviCallbackService, callback_breaker

        service = GuviCallbackService(api_key="test-key")
        service.client = MagicMock()
        mock_response = MagicMock(status_code=200)
        service.client.post.return_value = mock_response

        callback_breaker.close()

        session = SessionState(
            guvi_session_id="not-scam-cb-003",
            confidence=0.9,  # High confidence it's NOT a scam
            extracted_evidence=ExtractedIntelligence(
                suspiciousKeywords=["hello", "friend", "tea"],
                phoneNumbers=["9876543210"],
            ),
        )

        service.send_final_result(session, scam_type="NOT_SCAM", total_messages=8)

        call_args = service.client.post.call_args
        payload = call_args.kwargs.get("json") or call_args[1].get("json")
        # Even with phone numbers and keywords, NOT_SCAM should be False
        # (only UPI/bank accounts override NOT_SCAM)
        assert payload["scamDetected"] is False
