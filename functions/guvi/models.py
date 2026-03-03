"""
GUVI Hackathon API Models

Pydantic models that EXACTLY match the GUVI hackathon specification.
All field names use the exact casing from GUVI documentation.
"""

from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Literal, Union
from datetime import datetime


# ============== REQUEST MODELS ==============


class GuviMessage(BaseModel):
    """Single message in the conversation."""

    sender: str  # Accept any sender value (scammer, honeypot, user, bot, etc.)
    text: str
    timestamp: Union[int, str, float]  # Unix timestamp - accept various formats

    @field_validator("timestamp")
    @classmethod
    def validate_timestamp(cls, v: Union[int, str, float]) -> Union[int, float]:
        """Coerce timestamp to numeric and validate reasonable range."""
        try:
            numeric = float(v)
        except (ValueError, TypeError):
            # Try ISO 8601 parsing as fallback (evaluator may send ISO strings)
            try:
                dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
                numeric = dt.timestamp()
            except (ValueError, TypeError):
                raise ValueError(f"Timestamp must be numeric or ISO 8601, got: {v!r}")
        if numeric < 0:
            raise ValueError(f"Timestamp must be non-negative, got: {numeric}")
        return int(numeric) if numeric == int(numeric) else numeric


class GuviMetadata(BaseModel):
    """Metadata about the conversation channel and language."""

    channel: str  # "SMS", "WhatsApp", "Email", etc.
    language: str  # "English", "Hindi", etc.
    locale: str  # "IN" for India


class GuviRequest(BaseModel):
    """
    GUVI Hackathon incoming request format.

    This is what GUVI's evaluation system sends to our honeypot endpoint.
    """

    sessionId: str = Field(..., description="Unique session identifier from GUVI")
    message: GuviMessage = Field(..., description="The latest scammer message")
    conversationHistory: List[GuviMessage] = Field(
        default_factory=list, description="Previous messages in this session"
    )
    metadata: GuviMetadata = Field(..., description="Channel and language info")
    source: str = Field(default="guvi", description="Request source: 'guvi' or 'testing'")


# ============== INTELLIGENCE & METRICS MODELS ==============


class ExtractedIntelligence(BaseModel):
    """
    Intelligence extracted during the honeypot conversation.

    Field names MUST be camelCase to match GUVI spec.
    """

    bankAccounts: List[str] = Field(
        default_factory=list,
        description="Extracted bank account numbers (9-18 digits)",
    )
    upiIds: List[str] = Field(
        default_factory=list,
        description="Extracted UPI IDs (format: name@bank)",
    )
    phishingLinks: List[str] = Field(
        default_factory=list,
        description="Suspicious URLs detected in conversation",
    )
    phoneNumbers: List[str] = Field(
        default_factory=list,
        description="Phone numbers (Indian format: 10 digits or landline)",
    )
    emailAddresses: List[str] = Field(
        default_factory=list,
        description="Email addresses extracted from scammer",
    )
    suspiciousKeywords: List[str] = Field(
        default_factory=list,
        description="Scam indicators found (e.g., 'KYC', 'OTP', 'block')",
    )
    # Extended evidence types (opt/evidence-extraction-v2)
    ifscCodes: List[str] = Field(
        default_factory=list,
        description="IFSC codes (format: 4-letter bank code + 0 + 6 chars)",
    )
    cryptoWallets: List[str] = Field(
        default_factory=list,
        description="Cryptocurrency wallet addresses",
    )
    aadhaarNumbers: List[str] = Field(
        default_factory=list,
        description="Aadhaar numbers (12 digits, Verhoeff-validated)",
    )
    panNumbers: List[str] = Field(
        default_factory=list,
        description="PAN card numbers (format: ABCDE1234F)",
    )
    amounts: List[str] = Field(
        default_factory=list,
        description="Monetary amounts mentioned (e.g., '50000', '5 lakh')",
    )
    caseIds: List[str] = Field(
        default_factory=list,
        description="FIR numbers, case references, complaint/ticket numbers",
    )
    policyNumbers: List[str] = Field(
        default_factory=list,
        description="Insurance/policy numbers",
    )
    orderNumbers: List[str] = Field(
        default_factory=list,
        description="Order/tracking/shipment numbers",
    )


class EngagementMetrics(BaseModel):
    """Engagement tracking metrics for GUVI scoring."""

    engagementDurationSeconds: float = Field(default=0.0)
    totalMessagesExchanged: int = Field(default=0)


# ============== RESPONSE MODELS ==============


class GuviResponse(BaseModel):
    """
    GUVI Hackathon response format.

    Our honeypot must return this structure. Optional scoring fields
    (scamDetected, extractedIntelligence, engagementMetrics, agentNotes)
    are worth up to 40 points in GUVI's evaluation rubric.
    """

    status: Literal["success", "error"] = "success"
    reply: str = Field(..., description="Honeypot AI response to engage scammer")
    sessionId: Optional[str] = Field(default=None, description="Echo back GUVI session ID")
    scamDetected: Optional[bool] = None
    scamType: Optional[str] = Field(default=None, description="Classified scam type")
    confidenceLevel: Optional[float] = Field(
        default=None, description="Scam detection confidence (0.0-1.0)"
    )
    extractedIntelligence: Optional[ExtractedIntelligence] = None
    engagementMetrics: Optional[EngagementMetrics] = None
    totalMessagesExchanged: Optional[int] = Field(
        default=None, description="Top-level message count for evaluator"
    )
    engagementDurationSeconds: Optional[float] = Field(
        default=None, description="Top-level duration for evaluator"
    )
    agentNotes: Optional[str] = None


class GuviErrorResponse(BaseModel):
    """Error response format."""

    status: Literal["error"] = "error"
    reply: str = ""
    error: str = Field(..., description="Error description")


# ============== CALLBACK MODELS ==============


class GuviCallbackPayload(BaseModel):
    """
    Payload sent to GUVI's updateHoneyPotFinalResult endpoint.

    MUST be sent when:
    1. Scam is definitively detected
    2. Session reaches conclusion
    3. High-value intelligence extracted
    """

    sessionId: str
    status: Literal["success"] = "success"
    scamDetected: bool
    scamType: Optional[str] = Field(default=None, description="Classified scam type")
    confidenceLevel: Optional[float] = Field(
        default=None, description="Scam detection confidence (0.0-1.0)"
    )
    totalMessagesExchanged: int
    engagementDurationSeconds: Optional[float] = Field(
        default=None, description="Seconds since session started"
    )
    engagementMetrics: EngagementMetrics = Field(default_factory=EngagementMetrics)
    extractedIntelligence: ExtractedIntelligence
    agentNotes: str = Field(
        ...,
        description="Summary of scam type, tactics observed, and confidence",
    )


# ============== INTERNAL SESSION STATE ==============


class SessionState(BaseModel):
    """
    Internal session state (stored in Firestore).

    Maps GUVI sessionId to our internal conversation tracking.
    """

    guvi_session_id: str
    persona: str = "sharma_uncle"
    scam_type: Optional[str] = None
    confidence: float = 0.0
    state: str = "INITIAL"
    message_count: int = 0
    started_at: datetime = Field(default_factory=datetime.utcnow)
    last_activity: datetime = Field(default_factory=datetime.utcnow)
    callback_sent: bool = False
    extracted_evidence: ExtractedIntelligence = Field(
        default_factory=ExtractedIntelligence
    )

    # Self-correction tracking
    strategy_state: str = "BUILDING_TRUST"  # BUILDING_TRUST, EXTRACTING, DIRECT_PROBE, PIVOTING
    messages_since_evidence: int = 0  # Counter for stalled conversations
    high_value_extracted: bool = False  # True if UPI/bank already obtained
    extraction_attempts: int = 0  # How many times we've tried to extract info
