"""
Tests for OIDC token verification on the delayed callback endpoint.

Covers dev bypass, missing header, wrong SA, valid token, and expired token.
"""

from unittest.mock import MagicMock, patch

from utils.oidc import verify_cloud_tasks_token


def _make_request(headers=None):
    """Build a mock request with headers."""
    req = MagicMock()
    req.headers = headers or {}
    return req


class TestVerifyCloudTasksToken:
    """Test the OIDC verification utility."""

    def test_dev_bypass_skips_verification(self, monkeypatch):
        """When K_SERVICE is not set, verification is skipped."""
        monkeypatch.delenv("K_SERVICE", raising=False)

        ok, err = verify_cloud_tasks_token(_make_request())
        assert ok is True
        assert err == ""

    def test_missing_auth_header_returns_error(self, monkeypatch):
        """Missing Authorization header fails in production."""
        monkeypatch.setenv("K_SERVICE", "send_delayed_callback")

        ok, err = verify_cloud_tasks_token(_make_request())
        assert ok is False
        assert err == "Unauthorized"

    def test_malformed_auth_header_returns_error(self, monkeypatch):
        """Auth header without 'Bearer ' prefix fails."""
        monkeypatch.setenv("K_SERVICE", "send_delayed_callback")

        ok, err = verify_cloud_tasks_token(_make_request(headers={"Authorization": "Basic abc"}))
        assert ok is False

    @patch("utils.oidc.id_token.verify_oauth2_token")
    @patch("utils.oidc.google_requests.Request")
    def test_wrong_sa_email_returns_error(self, mock_req_cls, mock_verify, monkeypatch):
        """Token with wrong service account email fails."""
        monkeypatch.setenv("K_SERVICE", "send_delayed_callback")
        monkeypatch.setenv("FIREBASE_PROJECT_ID", "your-gcp-project-id")
        mock_verify.return_value = {"email": "attacker@evil.iam.gserviceaccount.com"}

        ok, err = verify_cloud_tasks_token(
            _make_request(headers={"Authorization": "Bearer valid-token"})
        )
        assert ok is False

    @patch("utils.oidc.id_token.verify_oauth2_token")
    @patch("utils.oidc.google_requests.Request")
    def test_valid_token_returns_success(self, mock_req_cls, mock_verify, monkeypatch):
        """Valid OIDC token from correct SA succeeds."""
        monkeypatch.setenv("K_SERVICE", "send_delayed_callback")
        monkeypatch.setenv("FIREBASE_PROJECT_ID", "your-gcp-project-id")
        mock_verify.return_value = {
            "email": "your-gcp-project-id@appspot.gserviceaccount.com"
        }

        ok, err = verify_cloud_tasks_token(
            _make_request(headers={"Authorization": "Bearer valid-token"})
        )
        assert ok is True
        assert err == ""

    @patch("utils.oidc.id_token.verify_oauth2_token", side_effect=ValueError("Expired"))
    @patch("utils.oidc.google_requests.Request")
    def test_expired_token_returns_error(self, mock_req_cls, mock_verify, monkeypatch):
        """Expired or invalid token fails."""
        monkeypatch.setenv("K_SERVICE", "send_delayed_callback")

        ok, err = verify_cloud_tasks_token(
            _make_request(headers={"Authorization": "Bearer expired-token"})
        )
        assert ok is False
