"""
ScamShield AI - Firebase Cloud Functions Entry Point

Main entry point for all Firebase Cloud Functions.
Exports the guvi_honeypot function for GUVI hackathon evaluation.
"""

import json
import logging

from firebase_functions import https_fn
from utils.logging import setup_logging

# Configure structured JSON logging
setup_logging()

logger = logging.getLogger(__name__)

# Import and export the GUVI honeypot function
from guvi.handler import guvi_honeypot


# ============== DELAYED CALLBACK FUNCTION ==============


@https_fn.on_request(
    timeout_sec=30,
    memory=256,
    region="asia-south1",
    secrets=["SCAMSHIELD_API_KEY"],
)
def send_delayed_callback(request: https_fn.Request) -> https_fn.Response:
    """
    Cloud Tasks callback handler - sends final results to GUVI.

    Called by Cloud Tasks after 10 seconds of inactivity (no new messages).
    This ensures the callback includes ALL accumulated evidence from the
    entire conversation, not just evidence from early messages.

    The task is scheduled on each incoming message, and cancelled/rescheduled
    when the next message arrives. This way, the callback only fires after
    the conversation has truly ended.
    """
    from firestore.sessions import get_session, mark_callback_sent
    from guvi.callback import GuviCallbackService
    from guvi.models import SessionState, ExtractedIntelligence

    # Only allow POST
    if request.method != "POST":
        return https_fn.Response(
            '{"error": "Method not allowed"}',
            status=405,
            content_type="application/json",
        )

    # Verify OIDC token from Cloud Tasks
    from utils.oidc import verify_cloud_tasks_token

    ok, err_msg = verify_cloud_tasks_token(request)
    if not ok:
        return https_fn.Response(
            json.dumps({"error": err_msg}),
            status=403,
            content_type="application/json",
        )

    try:
        # Parse request
        if request.is_json:
            data = request.get_json()
        else:
            data = json.loads(request.data.decode("utf-8"))

        session_id = data.get("sessionId")
        if not session_id:
            logger.error("Missing sessionId in callback request")
            return https_fn.Response(
                '{"error": "Missing sessionId"}',
                status=400,
                content_type="application/json",
            )

        logger.info(f"Processing delayed callback for session {session_id}")

        # Get session from Firestore
        session_data = get_session(session_id)
        if not session_data:
            logger.warning(f"Session {session_id} not found")
            return https_fn.Response(
                '{"status": "skipped", "reason": "session_not_found"}',
                status=200,
                content_type="application/json",
            )

        # Check if callback already sent
        if session_data.get("callback_sent", False):
            logger.info(f"Callback already sent for session {session_id}")
            return https_fn.Response(
                '{"status": "skipped", "reason": "already_sent"}',
                status=200,
                content_type="application/json",
            )

        # Build SessionState for callback service
        evidence = ExtractedIntelligence(
            **session_data.get("extracted_evidence", {})
        )

        # Parse started_at with fallback chain: started_at → created_at → now
        from datetime import datetime

        started_at_raw = session_data.get("started_at") or session_data.get("created_at")
        if isinstance(started_at_raw, str):
            try:
                started_at = datetime.fromisoformat(started_at_raw)
            except ValueError:
                started_at = datetime.utcnow()
        elif isinstance(started_at_raw, datetime):
            started_at = started_at_raw
        else:
            started_at = datetime.utcnow()

        session = SessionState(
            guvi_session_id=session_id,
            persona=session_data.get("persona", "Unknown"),
            scam_type=session_data.get("scam_type"),
            confidence=session_data.get("confidence", 0.0),
            state=session_data.get("state", "ENGAGED"),
            message_count=session_data.get("message_count", 0),
            started_at=started_at,
            callback_sent=False,
            extracted_evidence=evidence,
        )

        # Send callback with ALL accumulated evidence
        callback_service = GuviCallbackService()
        scam_type = session_data.get("scam_type", "UNKNOWN")
        message_count = session_data.get("message_count", 0)

        success = callback_service.send_final_result(
            session=session,
            scam_type=scam_type,
            total_messages=message_count,
        )

        if success:
            mark_callback_sent(session_id)
            logger.info(f"Delayed callback sent successfully for session {session_id}")
            return https_fn.Response(
                '{"status": "sent"}',
                status=200,
                content_type="application/json",
            )
        else:
            logger.error(f"Failed to send callback for session {session_id}")
            return https_fn.Response(
                '{"status": "failed", "reason": "callback_failed"}',
                status=500,
                content_type="application/json",
            )

    except Exception as e:
        logger.exception(f"Error in delayed callback: {e}")
        return https_fn.Response(
            json.dumps({"error": str(e)}),
            status=500,
            content_type="application/json",
        )


# Export for Firebase
__all__ = ["guvi_honeypot", "send_delayed_callback"]
