"""
Tests for rate limiter module.

Tests fail-open behavior when Firestore is unavailable and constant values.
The rate limiter imports firebase_admin inside check_rate_limit(), making it
tricky to mock. We test fail-open by temporarily replacing the module.
"""

import importlib
import sys
from unittest.mock import MagicMock

# Ensure firebase_admin is mocked if not already
sys.modules.setdefault("firebase_admin", MagicMock())
sys.modules.setdefault("firebase_admin.firestore", MagicMock())

from functions.utils.rate_limiter import (  # noqa: E402
    MAX_MESSAGES_PER_MINUTE,
    MAX_MESSAGES_PER_SESSION,
)


class TestRateLimiterConstants:
    """Test rate limiter configuration constants."""

    def test_session_limit(self):
        """Session limit should be 100 messages."""
        assert MAX_MESSAGES_PER_SESSION == 100

    def test_minute_limit(self):
        """Per-minute limit should be 10 messages."""
        assert MAX_MESSAGES_PER_MINUTE == 10


class TestRateLimiterFailOpen:
    """Test that rate limiter allows requests when Firestore is unavailable."""

    def test_firebase_completely_unavailable(self):
        """If firebase_admin import raises, request should be allowed."""
        # Save current mock and replace with one that raises on any attr access
        saved = sys.modules.get("firebase_admin")
        try:
            # Replace firebase_admin with a broken module
            broken = MagicMock()
            broken.get_app.side_effect = ValueError("No app")
            broken.initialize_app.side_effect = Exception("Cannot init")
            sys.modules["firebase_admin"] = broken

            # Re-import to pick up the broken module
            mod = importlib.import_module("functions.utils.rate_limiter")
            importlib.reload(mod)

            allowed, reason = mod.check_rate_limit("test-fail-open")
            assert allowed is True
            assert reason == ""
        finally:
            # Restore original mock
            if saved is not None:
                sys.modules["firebase_admin"] = saved
            # Reload with original mock
            importlib.reload(importlib.import_module("functions.utils.rate_limiter"))

    def test_collection_name(self):
        """Rate limits use the expected Firestore collection."""
        from functions.utils.rate_limiter import RATE_LIMIT_COLLECTION

        assert RATE_LIMIT_COLLECTION == "rate_limits"
