"""
Pytest configuration and fixtures for ScamShield AI tests.
"""

import os
import sys
import pytest

# Add functions directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "functions"))


@pytest.fixture
def sample_guvi_request():
    """Sample GUVI request for testing."""
    return {
        "sessionId": "test-session-001",
        "message": {
            "sender": "scammer",
            "text": "Dear customer, your SBI account KYC expired. Update now or account will be blocked.",
            "timestamp": 1770005528731,
        },
        "conversationHistory": [],
        "metadata": {"channel": "SMS", "language": "English", "locale": "IN"},
    }


@pytest.fixture
def sample_multi_turn_request():
    """Sample multi-turn GUVI request with history."""
    return {
        "sessionId": "test-session-002",
        "message": {
            "sender": "scammer",
            "text": "Send Rs 1000 to update_kyc@oksbi to complete verification",
            "timestamp": 1770005600000,
        },
        "conversationHistory": [
            {
                "sender": "scammer",
                "text": "Your account will be blocked",
                "timestamp": 1770005500000,
            },
            {
                "sender": "honeypot",
                "text": "What? Why blocked?",
                "timestamp": 1770005520000,
            },
            {
                "sender": "scammer",
                "text": "KYC expired. Pay fee to update.",
                "timestamp": 1770005550000,
            },
            {
                "sender": "honeypot",
                "text": "How much fee? Where to pay?",
                "timestamp": 1770005580000,
            },
        ],
        "metadata": {"channel": "SMS", "language": "English", "locale": "IN"},
    }


@pytest.fixture
def mock_session():
    """Mock session state for testing."""
    from functions.guvi.models import SessionState, ExtractedIntelligence
    from datetime import datetime

    return SessionState(
        guvi_session_id="test-session-001",
        persona="sharma_uncle",
        scam_type="KYC_BANKING",
        confidence=0.85,
        state="ENGAGING",
        message_count=5,
        started_at=datetime.utcnow(),
        last_activity=datetime.utcnow(),
        callback_sent=False,
        extracted_evidence=ExtractedIntelligence(),
    )
