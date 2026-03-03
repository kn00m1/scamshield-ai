"""
OIDC token verification for Cloud Tasks callbacks.

Validates that incoming requests are from Cloud Tasks (not arbitrary callers)
by verifying the OIDC Bearer token against Google's public keys.
"""

import logging
import os

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

logger = logging.getLogger(__name__)


def verify_cloud_tasks_token(request) -> tuple[bool, str]:
    """Verify the OIDC token sent by Cloud Tasks.

    Args:
        request: The incoming HTTP request object (must have .headers).

    Returns:
        (True, "") if valid or skipped (dev mode).
        (False, error_message) if verification fails.
    """
    if not os.environ.get("K_SERVICE"):
        logger.debug("Skipping OIDC verification (local dev)")
        return True, ""

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        logger.warning("Missing or malformed Authorization header on callback")
        return False, "Unauthorized"

    token = auth_header[len("Bearer "):]

    try:
        claims = id_token.verify_oauth2_token(token, google_requests.Request())
    except Exception as e:
        logger.warning(f"OIDC token verification failed: {e}")
        return False, "Unauthorized"

    project_id = os.environ.get("FIREBASE_PROJECT_ID", "your-gcp-project-id")
    expected_sa = f"{project_id}@appspot.gserviceaccount.com"
    if claims.get("email") != expected_sa:
        logger.warning(
            f"OIDC token email mismatch: got {claims.get('email')}, expected {expected_sa}"
        )
        return False, "Unauthorized"

    return True, ""
