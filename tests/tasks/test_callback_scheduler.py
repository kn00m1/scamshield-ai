"""
Tests for Cloud Tasks callback scheduler.

Covers OIDC token inclusion, task name sanitization,
and schedule/cancel behavior.
"""

from unittest.mock import MagicMock, patch

import pytest

from tasks.callback_scheduler import (
    CLOUD_TASKS_SA_EMAIL,
    PROJECT_ID,
    _sanitize_task_name,
    cancel_callback_task,
    schedule_callback_task,
)

# ---------------------------------------------------------------------------
# Task name sanitization
# ---------------------------------------------------------------------------


class TestSanitizeTaskName:
    """Test task name character sanitization."""

    @pytest.mark.parametrize(
        "session_id,expected",
        [
            ("simple-id", "simple-id"),
            ("has.dots.here", "has-dots-here"),
            ("under_score", "under_score"),
            ("abc/def", "abc-def"),
            ("special!@#chars", "special---chars"),
        ],
    )
    def test_sanitization(self, session_id, expected):
        assert _sanitize_task_name(session_id) == expected


# ---------------------------------------------------------------------------
# OIDC token in task creation
# ---------------------------------------------------------------------------


class TestScheduleCallbackTask:
    """Test that scheduled tasks include OIDC authentication."""

    @patch("tasks.callback_scheduler._get_tasks_client")
    def test_task_includes_oidc_token(self, mock_get_client):
        """Scheduled task must include oidc_token with correct SA and audience."""
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client
        mock_client.queue_path.return_value = (
            f"projects/{PROJECT_ID}/locations/asia-south1/queues/callback-queue"
        )

        schedule_callback_task("test-session-001")

        # Verify create_task was called
        mock_client.create_task.assert_called_once()
        call_kwargs = mock_client.create_task.call_args
        task = call_kwargs.kwargs.get("task") or call_kwargs[1].get("task")

        # Verify OIDC token fields
        oidc = task["http_request"]["oidc_token"]
        assert oidc["service_account_email"] == CLOUD_TASKS_SA_EMAIL
        assert "send_delayed_callback" in oidc["audience"]

    @patch("tasks.callback_scheduler._get_tasks_client")
    def test_task_oidc_audience_matches_url(self, mock_get_client):
        """OIDC audience must match the callback URL exactly."""
        mock_client = MagicMock()
        mock_get_client.return_value = mock_client
        mock_client.queue_path.return_value = (
            f"projects/{PROJECT_ID}/locations/asia-south1/queues/callback-queue"
        )

        schedule_callback_task("test-session-002")

        call_kwargs = mock_client.create_task.call_args
        task = call_kwargs.kwargs.get("task") or call_kwargs[1].get("task")

        assert task["http_request"]["oidc_token"]["audience"] == task["http_request"]["url"]

    @patch("tasks.callback_scheduler._get_tasks_client")
    def test_returns_false_when_client_unavailable(self, mock_get_client):
        """Returns False if Cloud Tasks client is unavailable."""
        mock_get_client.return_value = None
        assert schedule_callback_task("test-session") is False


class TestCancelCallbackTask:
    """Test task cancellation."""

    @patch("tasks.callback_scheduler._get_tasks_client")
    def test_cancel_returns_true_when_client_unavailable(self, mock_get_client):
        """Returns True (nothing to cancel) when client is unavailable."""
        mock_get_client.return_value = None
        assert cancel_callback_task("test-session") is True
