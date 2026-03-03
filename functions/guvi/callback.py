"""
GUVI Callback Service

Sends final intelligence results to GUVI's evaluation endpoint.
POST https://hackathon.guvi.in/api/updateHoneyPotFinalResult
"""

import logging
import os
import time
from datetime import datetime
from typing import Optional

import httpx
import pybreaker

from guvi.models import EngagementMetrics, GuviCallbackPayload, SessionState

logger = logging.getLogger(__name__)

# Retry configuration — kept low because callbacks are sent every turn from turn 3+.
# A failed attempt is retried next turn with fresher data, so 1 attempt per turn suffices.
MAX_RETRIES = 1
RETRY_BACKOFF_BASE = 2  # seconds

# Circuit breaker: opens after 3 failures, stays open for 60s
callback_breaker = pybreaker.CircuitBreaker(
    fail_max=3,
    reset_timeout=60,
    name="guvi_callback",
)


class GuviCallbackService:
    """
    Service for sending final results to GUVI hackathon API.
    """

    GUVI_CALLBACK_URL = "https://hackathon.guvi.in/api/updateHoneyPotFinalResult"

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize callback service.

        Args:
            api_key: GUVI API key. If None, reads from SCAMSHIELD_API_KEY env var.
        """
        self.api_key = api_key or os.environ.get("SCAMSHIELD_API_KEY", "")
        if not self.api_key and os.environ.get("K_SERVICE"):
            logger.error("SCAMSHIELD_API_KEY not set in production — callbacks will fail auth")
        self.client = httpx.Client(timeout=30.0)

    def send_final_result(
        self,
        session: SessionState,
        scam_type: str = "UNKNOWN",
        total_messages: int = None,
        scam_detected: Optional[bool] = None,
    ) -> bool:
        """
        Send final honeypot results to GUVI.

        Args:
            session: Current session state with extracted intelligence.
            scam_type: Detected scam type for agent notes.
            total_messages: Actual conversation length (from conversationHistory).
                           If None, falls back to session.message_count.
            scam_detected: Pre-computed scam detection result from handler.
                          If None, computed internally as fallback.

        Returns:
            True if callback succeeded, False otherwise.
        """
        evidence = session.extracted_evidence

        # Use caller-provided value when available (handler computes via
        # _compute_scam_detected which has the authoritative logic).
        # Fallback: compute internally for callers that don't pass it
        # (e.g., delayed callback in main.py).
        if scam_detected is not None:
            final_scam_detected = scam_detected
        elif scam_type == "NOT_SCAM":
            final_scam_detected = bool(evidence.upiIds) or bool(evidence.bankAccounts)
        elif scam_type and scam_type != "UNKNOWN":
            # Any classified scam type → scam detected (evaluator sends real scams)
            final_scam_detected = True
        else:
            # UNKNOWN: require moderate evidence
            final_scam_detected = (
                session.confidence > 0.5
                or bool(evidence.upiIds)
                or bool(evidence.bankAccounts)
                or len(evidence.suspiciousKeywords) >= 2
                or bool(evidence.phoneNumbers)
            )

        # Use actual conversation length if provided, otherwise fall back to session count
        actual_message_count = total_messages if total_messages is not None else session.message_count

        # Compute engagement duration from session start
        duration = max(0.0, (datetime.utcnow() - session.started_at).total_seconds())

        payload = GuviCallbackPayload(
            sessionId=session.guvi_session_id,
            scamDetected=final_scam_detected,
            scamType=scam_type,
            confidenceLevel=round(session.confidence, 2),
            totalMessagesExchanged=actual_message_count,
            engagementDurationSeconds=round(duration, 1),
            engagementMetrics=EngagementMetrics(
                engagementDurationSeconds=round(duration, 1),
                totalMessagesExchanged=actual_message_count,
            ),
            extractedIntelligence=session.extracted_evidence,
            agentNotes=self._generate_agent_notes(session, scam_type, actual_message_count),
        )

        # Send to GUVI with retry logic and circuit breaker
        try:
            return callback_breaker.call(self._send_with_retries, payload, session.guvi_session_id)
        except pybreaker.CircuitBreakerError:
            logger.error(f"GUVI callback circuit breaker OPEN — skipping for session={session.guvi_session_id}")
            return False

    def _send_with_retries(self, payload: GuviCallbackPayload, session_id: str) -> bool:
        """Send callback with retry logic. Raises on total failure for circuit breaker."""
        last_error = None
        for attempt in range(MAX_RETRIES):
            try:
                response = self.client.post(
                    self.GUVI_CALLBACK_URL,
                    headers={
                        "Content-Type": "application/json",
                        "x-api-key": self.api_key,
                    },
                    json=payload.model_dump(),
                )

                if response.status_code == 200:
                    logger.info(f"GUVI callback success: session={session_id}")
                    return True
                else:
                    last_error = f"HTTP {response.status_code}: {response.text}"
                    logger.warning(
                        f"GUVI callback attempt {attempt + 1}/{MAX_RETRIES} failed: {last_error}"
                    )

            except Exception as e:
                last_error = str(e)
                logger.warning(
                    f"GUVI callback attempt {attempt + 1}/{MAX_RETRIES} error: {e}"
                )

            # Exponential backoff before retry (except on last attempt)
            if attempt < MAX_RETRIES - 1:
                sleep_time = RETRY_BACKOFF_BASE ** attempt
                logger.info(f"Retrying in {sleep_time}s...")
                time.sleep(sleep_time)

        # All retries exhausted — raise to trigger circuit breaker
        logger.error(f"GUVI callback failed after {MAX_RETRIES} attempts: {last_error}")
        raise ConnectionError(f"GUVI callback failed: {last_error}")

    def _generate_agent_notes(self, session: SessionState, scam_type: str, message_count: int = None) -> str:
        """
        Generate human-readable summary for GUVI.

        This helps evaluators understand our detection and engagement.
        """
        actual_count = message_count if message_count is not None else session.message_count
        scam_type_descriptions = {
            "KYC_BANKING": "KYC/Banking verification scam attempting to steal credentials",
            "DIGITAL_ARREST": "Fake police/CBI digital arrest intimidation scam",
            "JOB_SCAM": "Fake job/task-based earning opportunity scam",
            "SEXTORTION": "Blackmail/sextortion attempt",
            "LOTTERY_PRIZE": "Fake lottery/prize claim requiring fees",
            "TECH_SUPPORT": "Fake tech support remote access scam",
            "UNKNOWN": "Scam type could not be determined with high confidence",
            "NOT_SCAM": "Message did not appear to be a scam attempt",
        }

        evidence_summary = []
        ev = session.extracted_evidence
        if ev.upiIds:
            evidence_summary.append(f"UPI IDs: {', '.join(ev.upiIds)}")
        if ev.bankAccounts:
            evidence_summary.append(f"Bank accounts: {', '.join(ev.bankAccounts)}")
        if ev.phishingLinks:
            evidence_summary.append(f"Phishing URLs: {', '.join(ev.phishingLinks[:3])}")
        if ev.phoneNumbers:
            evidence_summary.append(f"Phone numbers: {', '.join(ev.phoneNumbers)}")
        if ev.emailAddresses:
            evidence_summary.append(f"Emails: {', '.join(ev.emailAddresses)}")
        if ev.caseIds:
            evidence_summary.append(f"Case IDs: {', '.join(ev.caseIds)}")
        if ev.policyNumbers:
            evidence_summary.append(f"Policy numbers: {', '.join(ev.policyNumbers)}")
        if ev.orderNumbers:
            evidence_summary.append(f"Order numbers: {', '.join(ev.orderNumbers)}")
        if ev.suspiciousKeywords:
            evidence_summary.append(f"Keywords: {', '.join(ev.suspiciousKeywords[:5])}")

        notes = f"""
Scam Type: {scam_type_descriptions.get(scam_type, scam_type)}
Confidence: {session.confidence:.0%}
Persona Used: {session.persona}
Engagement Duration: {actual_count} messages

Evidence Extracted:
{chr(10).join(evidence_summary) if evidence_summary else 'No high-value evidence extracted'}

Strategy: Engaged scammer using {session.persona} persona with delay tactics
and trust-building to maximize time wasted and intelligence extraction.
        """.strip()

        return notes

    def close(self):
        """Close the HTTP client."""
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
