"""
Tests for GUVI Pydantic models.

Ensures our models match GUVI's exact specification.
"""

import pytest
from functions.guvi.models import (
    GuviRequest,
    GuviResponse,
    GuviCallbackPayload,
    ExtractedIntelligence,
    EngagementMetrics,
    GuviMessage,
    GuviMetadata,
)


class TestGuviRequest:
    """Test GUVI request model validation."""

    def test_valid_request(self):
        """Test parsing a valid GUVI request."""
        data = {
            "sessionId": "wertyu-dfghj-ertyui",
            "message": {
                "sender": "scammer",
                "text": "Your SBI account has been blocked. Click here to update KYC.",
                "timestamp": 1770005528731,
            },
            "conversationHistory": [],
            "metadata": {"channel": "SMS", "language": "English", "locale": "IN"},
        }

        request = GuviRequest.model_validate(data)

        assert request.sessionId == "wertyu-dfghj-ertyui"
        assert request.message.sender == "scammer"
        assert request.metadata.channel == "SMS"

    def test_source_defaults_to_guvi(self):
        """Source defaults to 'guvi' when not provided (backward compatibility)."""
        data = {
            "sessionId": "test-session",
            "message": {"sender": "scammer", "text": "hello", "timestamp": 1770005528731},
            "metadata": {"channel": "SMS", "language": "English", "locale": "IN"},
        }
        request = GuviRequest.model_validate(data)
        assert request.source == "guvi"

    def test_source_accepts_testing(self):
        """Source accepts 'testing' from dashboard Testing page."""
        data = {
            "sessionId": "test-session",
            "source": "testing",
            "message": {"sender": "scammer", "text": "hello", "timestamp": 1770005528731},
            "metadata": {"channel": "SMS", "language": "English", "locale": "IN"},
        }
        request = GuviRequest.model_validate(data)
        assert request.source == "testing"

    def test_request_with_history(self):
        """Test request with conversation history."""
        data = {
            "sessionId": "abc123",
            "message": {
                "sender": "scammer",
                "text": "Please share OTP",
                "timestamp": 1770005528731,
            },
            "conversationHistory": [
                {"sender": "scammer", "text": "Hello", "timestamp": 1770005500000},
                {"sender": "honeypot", "text": "Yes?", "timestamp": 1770005510000},
            ],
            "metadata": {"channel": "WhatsApp", "language": "Hindi", "locale": "IN"},
        }

        request = GuviRequest.model_validate(data)

        assert len(request.conversationHistory) == 2
        assert request.conversationHistory[0].sender == "scammer"


class TestGuviMessageTimestamp:
    """Test GuviMessage timestamp validation with various formats."""

    def test_numeric_timestamp(self):
        """Numeric timestamps work as before."""
        msg = GuviMessage(sender="scammer", text="test", timestamp=1770005528731)
        assert msg.timestamp == 1770005528731

    def test_string_numeric_timestamp(self):
        """String numeric timestamps are coerced."""
        msg = GuviMessage(sender="scammer", text="test", timestamp="1770005528731")
        assert msg.timestamp == 1770005528731

    def test_float_timestamp(self):
        """Float timestamps are accepted."""
        msg = GuviMessage(sender="scammer", text="test", timestamp=1770005528731.5)
        assert msg.timestamp == 1770005528731.5

    def test_iso_timestamp_with_z(self):
        """ISO 8601 timestamps with Z suffix are parsed to epoch."""
        msg = GuviMessage(sender="scammer", text="test", timestamp="2025-02-11T10:30:00Z")
        assert isinstance(msg.timestamp, (int, float))
        assert msg.timestamp > 0

    def test_iso_timestamp_with_offset(self):
        """ISO 8601 timestamps with timezone offset are parsed."""
        msg = GuviMessage(sender="scammer", text="test", timestamp="2025-02-11T10:30:00+00:00")
        assert isinstance(msg.timestamp, (int, float))
        assert msg.timestamp > 0

    def test_iso_timestamp_with_ist_offset(self):
        """ISO 8601 timestamps with IST offset are parsed."""
        msg = GuviMessage(sender="scammer", text="test", timestamp="2025-02-11T16:00:00+05:30")
        assert isinstance(msg.timestamp, (int, float))
        assert msg.timestamp > 0

    def test_invalid_timestamp_raises(self):
        """Non-numeric, non-ISO strings raise validation error."""
        with pytest.raises(Exception):
            GuviMessage(sender="scammer", text="test", timestamp="not-a-timestamp")

    def test_negative_timestamp_raises(self):
        """Negative timestamps are rejected."""
        with pytest.raises(Exception):
            GuviMessage(sender="scammer", text="test", timestamp=-100)


class TestGuviResponse:
    """Test GUVI response model."""

    def test_success_response(self):
        """Test success response format."""
        response = GuviResponse(
            status="success",
            reply="Arey bhai, mujhe samajh nahi aa raha. Kya karna hai?",
        )

        output = response.model_dump()

        assert output["status"] == "success"
        assert "samajh" in output["reply"]

    def test_response_json_serialization(self):
        """Test JSON serialization matches GUVI spec."""
        response = GuviResponse(status="success", reply="Test reply")
        json_str = response.model_dump_json()

        assert '"status": "success"' in json_str or '"status":"success"' in json_str
        assert '"reply"' in json_str

    def test_response_includes_scoring_fields(self):
        """Test response includes required and optional scoring fields."""
        response = GuviResponse(status="success", reply="Test")
        output = response.model_dump()

        # Required fields
        assert "status" in output
        assert "reply" in output
        # Optional scoring fields present (None when not set)
        assert "scamDetected" in output
        assert "extractedIntelligence" in output
        assert "engagementMetrics" in output
        assert "agentNotes" in output
        # Milestone 1 top-level fields (None when not set)
        assert "sessionId" in output
        assert "scamType" in output
        assert "confidenceLevel" in output
        assert "totalMessagesExchanged" in output
        assert "engagementDurationSeconds" in output

    def test_response_with_all_scoring_fields(self):
        """Test response with all scoring fields populated."""
        response = GuviResponse(
            status="success",
            reply="Test reply",
            sessionId="sess-001",
            scamDetected=True,
            scamType="KYC_BANKING",
            confidenceLevel=0.92,
            extractedIntelligence=ExtractedIntelligence(upiIds=["fraud@oksbi"]),
            engagementMetrics=EngagementMetrics(
                engagementDurationSeconds=45.5,
                totalMessagesExchanged=8,
            ),
            totalMessagesExchanged=8,
            engagementDurationSeconds=45.5,
            agentNotes="KYC scam detected",
        )
        output = response.model_dump()

        assert output["sessionId"] == "sess-001"
        assert output["scamDetected"] is True
        assert output["scamType"] == "KYC_BANKING"
        assert output["confidenceLevel"] == 0.92
        assert output["extractedIntelligence"]["upiIds"] == ["fraud@oksbi"]
        assert output["engagementMetrics"]["engagementDurationSeconds"] == 45.5
        assert output["engagementMetrics"]["totalMessagesExchanged"] == 8
        assert output["totalMessagesExchanged"] == 8
        assert output["engagementDurationSeconds"] == 45.5
        assert output["agentNotes"] == "KYC scam detected"


class TestEngagementMetrics:
    """Test engagement metrics model."""

    def test_default_values(self):
        """Test default empty engagement metrics."""
        metrics = EngagementMetrics()
        assert metrics.engagementDurationSeconds == 0.0
        assert metrics.totalMessagesExchanged == 0

    def test_with_values(self):
        """Test engagement metrics with real values."""
        metrics = EngagementMetrics(
            engagementDurationSeconds=120.5,
            totalMessagesExchanged=15,
        )
        assert metrics.engagementDurationSeconds == 120.5
        assert metrics.totalMessagesExchanged == 15

    def test_serialization_camel_case(self):
        """Test JSON serialization uses camelCase."""
        metrics = EngagementMetrics(
            engagementDurationSeconds=10.0,
            totalMessagesExchanged=3,
        )
        output = metrics.model_dump()
        assert "engagementDurationSeconds" in output
        assert "totalMessagesExchanged" in output


class TestGuviCallback:
    """Test GUVI callback payload."""

    def test_callback_with_intelligence(self):
        """Test callback payload with extracted intelligence."""
        intelligence = ExtractedIntelligence(
            bankAccounts=["1234567890123"],
            upiIds=["fraud@oksbi"],
            phishingLinks=["http://bit.ly/fake-sbi"],
            phoneNumbers=["9876543210"],
            suspiciousKeywords=["KYC", "blocked", "urgent"],
        )

        payload = GuviCallbackPayload(
            sessionId="abc123",
            scamDetected=True,
            totalMessagesExchanged=18,
            extractedIntelligence=intelligence,
            agentNotes="KYC banking scam detected with 95% confidence",
        )

        output = payload.model_dump()

        assert output["scamDetected"] is True
        assert output["totalMessagesExchanged"] == 18
        assert "fraud@oksbi" in output["extractedIntelligence"]["upiIds"]

    def test_callback_uses_camel_case(self):
        """Test that callback uses camelCase field names."""
        payload = GuviCallbackPayload(
            sessionId="test",
            scamDetected=True,
            totalMessagesExchanged=5,
            extractedIntelligence=ExtractedIntelligence(),
            agentNotes="Test",
        )

        output = payload.model_dump()

        # Verify camelCase (not snake_case)
        assert "sessionId" in output
        assert "status" in output
        assert output["status"] == "success"
        assert "scamDetected" in output
        assert "totalMessagesExchanged" in output
        assert "engagementMetrics" in output
        assert "extractedIntelligence" in output
        assert "agentNotes" in output

        # Verify intelligence fields are camelCase
        intel = output["extractedIntelligence"]
        assert "bankAccounts" in intel
        assert "upiIds" in intel
        assert "phishingLinks" in intel
        assert "phoneNumbers" in intel
        assert "suspiciousKeywords" in intel

    def test_callback_with_engagement_metrics(self):
        """Test callback payload with engagement metrics."""
        metrics = EngagementMetrics(
            engagementDurationSeconds=120.5,
            totalMessagesExchanged=15,
        )
        payload = GuviCallbackPayload(
            sessionId="test",
            scamDetected=True,
            totalMessagesExchanged=15,
            engagementMetrics=metrics,
            extractedIntelligence=ExtractedIntelligence(),
            agentNotes="Test notes",
        )
        output = payload.model_dump()

        assert output["status"] == "success"
        assert output["engagementMetrics"]["engagementDurationSeconds"] == 120.5
        assert output["engagementMetrics"]["totalMessagesExchanged"] == 15

    def test_callback_default_engagement_metrics(self):
        """Test callback uses default EngagementMetrics when not provided."""
        payload = GuviCallbackPayload(
            sessionId="test",
            scamDetected=False,
            totalMessagesExchanged=1,
            extractedIntelligence=ExtractedIntelligence(),
            agentNotes="Test",
        )
        output = payload.model_dump()

        assert output["engagementMetrics"]["engagementDurationSeconds"] == 0.0
        assert output["engagementMetrics"]["totalMessagesExchanged"] == 0

    def test_callback_includes_new_fields(self):
        """Test callback payload includes scamType, confidenceLevel, engagementDurationSeconds."""
        payload = GuviCallbackPayload(
            sessionId="test",
            scamDetected=True,
            scamType="KYC_BANKING",
            confidenceLevel=0.92,
            totalMessagesExchanged=10,
            engagementDurationSeconds=120.5,
            extractedIntelligence=ExtractedIntelligence(),
            agentNotes="KYC scam",
        )
        output = payload.model_dump()

        assert output["scamType"] == "KYC_BANKING"
        assert output["confidenceLevel"] == 0.92
        assert output["engagementDurationSeconds"] == 120.5

    def test_callback_new_fields_optional(self):
        """New callback fields should be optional (None when not provided)."""
        payload = GuviCallbackPayload(
            sessionId="test",
            scamDetected=False,
            totalMessagesExchanged=1,
            extractedIntelligence=ExtractedIntelligence(),
            agentNotes="Test",
        )
        output = payload.model_dump()

        assert output["scamType"] is None
        assert output["confidenceLevel"] is None
        assert output["engagementDurationSeconds"] is None


class TestExtractedIntelligence:
    """Test intelligence extraction model."""

    def test_empty_intelligence(self):
        """Test default empty intelligence."""
        intel = ExtractedIntelligence()

        assert intel.bankAccounts == []
        assert intel.upiIds == []
        assert intel.phishingLinks == []
        assert intel.phoneNumbers == []
        assert intel.suspiciousKeywords == []

    def test_intelligence_with_values(self):
        """Test intelligence with extracted values."""
        intel = ExtractedIntelligence(
            upiIds=["fraud@oksbi", "scam@paytm"],
            phoneNumbers=["9876543210"],
        )

        assert len(intel.upiIds) == 2
        assert "fraud@oksbi" in intel.upiIds

    def test_intelligence_includes_new_evidence_types(self):
        """Test that ExtractedIntelligence includes caseIds, policyNumbers, orderNumbers."""
        intel = ExtractedIntelligence(
            caseIds=["FIR-202512345"],
            policyNumbers=["ABC123456"],
            orderNumbers=["OD123456789"],
        )
        assert intel.caseIds == ["FIR-202512345"]
        assert intel.policyNumbers == ["ABC123456"]
        assert intel.orderNumbers == ["OD123456789"]

    def test_intelligence_new_fields_default_empty(self):
        """New evidence fields default to empty lists."""
        intel = ExtractedIntelligence()
        assert intel.caseIds == []
        assert intel.policyNumbers == []
        assert intel.orderNumbers == []
