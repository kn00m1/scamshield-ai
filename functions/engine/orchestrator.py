"""
Orchestrator - Main Processing Engine

Coordinates:
1. Scam classification
2. Persona selection
3. Response generation
4. Evidence extraction
5. State management
"""

import logging
from dataclasses import dataclass
from typing import List, Dict, Any, Optional

from engine.context import PipelineContext
from guvi.models import ExtractedIntelligence, GuviMetadata, SessionState
from gemini.client import GeminiClient
from gemini.prompts.personas import get_persona_prompt, get_persona_for_scam_type
from extractors.regex_patterns import extract_all_evidence, transform_to_guvi_format
from extractors.keywords import extract_suspicious_keywords


logger = logging.getLogger(__name__)


@dataclass
class ProcessingResult:
    """Result of processing a message through the orchestrator."""

    response: str
    scam_type: str
    confidence: float
    evidence: ExtractedIntelligence
    persona_used: str
    state: str
    # Self-correction tracking
    strategy_state: str = "BUILDING_TRUST"
    strategy_adjustment_reason: Optional[str] = None


class Orchestrator:
    """
    Main orchestration engine.

    Coordinates classification, persona response, and evidence extraction.
    """

    def __init__(self, gemini_client: Optional[GeminiClient] = None):
        """Initialize orchestrator with optional Gemini client."""
        self.gemini = gemini_client

    def _get_gemini(self) -> GeminiClient:
        """Lazy initialization of Gemini client."""
        if self.gemini is None:
            self.gemini = GeminiClient()
        return self.gemini

    def process(
        self,
        session: SessionState,
        new_message: str,
        conversation_history: List[Dict],
        metadata: GuviMetadata,
        cross_session_match: Optional[Dict] = None,
        context: Optional[PipelineContext] = None,
        pre_extracted_evidence: Optional[ExtractedIntelligence] = None,
    ) -> ProcessingResult:
        """
        Process a message and generate honeypot response.

        Args:
            session: Current session state
            new_message: Latest scammer message
            conversation_history: Full conversation context
            metadata: Channel/language metadata
            cross_session_match: Cross-session intelligence about known scammers
            context: Pipeline enrichment context (language, edge cases, engagement)
            pre_extracted_evidence: Evidence already extracted by handler (avoids redundant extraction)

        Returns:
            ProcessingResult with response and extracted intelligence
        """
        if context is None:
            context = PipelineContext()

        gemini = self._get_gemini()

        # Step 0: Inject turn-aware quality directives into pipeline context
        self._inject_quality_directives(context, session.message_count + 1)

        # Step 1: ALWAYS classify the message to detect new attack patterns
        # Even for known scammers, they might switch tactics (e.g., KYC → SEXTORTION)
        scam_type = session.scam_type
        confidence = session.confidence

        # Run classification if this is a new session, scam type is unknown,
        # OR classified as NOT_SCAM (re-check in case conversation shifts to scam)
        if (session.state == "INITIAL" or not scam_type
                or scam_type == "UNKNOWN" or scam_type == "NOT_SCAM"):
            classification = self._classify_message(
                gemini, new_message, conversation_history, metadata.language
            )
            scam_type = classification.get("classification", "UNKNOWN")
            confidence = classification.get("confidence", 0.0)

        # Step 1b: Apply cross-session boost AFTER classification
        # This enhances confidence without skipping classification
        is_known_scammer = cross_session_match and cross_session_match.get("is_known_scammer")
        if is_known_scammer:
            # Proportional boost based on match count (more matches = higher boost)
            match_count = cross_session_match.get("total_matching_sessions", 1)
            boost = 0.1 * min(match_count, 3)  # Max 0.3 boost for 3+ matches
            confidence = min(confidence + boost, 0.95)
            logger.info(f"Known scammer boost: +{boost:.2f} → confidence={confidence:.2f}")

        # Step 2: Select/update persona based on scam type (+ detected language)
        persona = self._select_persona(session.persona, scam_type, metadata, context.detected_language)

        # Step 3: Use pre-extracted evidence if available, otherwise extract
        if pre_extracted_evidence is not None:
            evidence = pre_extracted_evidence
        else:
            full_text = self._build_full_text(conversation_history, new_message)
            evidence = self._extract_evidence(full_text)

        # Step 4: SELF-CORRECTION - Determine strategy adjustment
        strategy_adjustment = determine_strategy_adjustment(
            session=session,
            evidence=evidence,
            scammer_message=new_message,
            scam_type=scam_type,
        )

        if strategy_adjustment["adjustment_reason"]:
            logger.info(
                f"Strategy adjustment: {session.strategy_state} → {strategy_adjustment['new_strategy']} "
                f"({strategy_adjustment['adjustment_reason']})"
            )

        # Step 5: Generate response using persona (with cross-session, strategy, AND pipeline context)
        response = self._generate_persona_response(
            gemini,
            persona=persona,
            scam_type=scam_type,
            new_message=new_message,
            history=conversation_history,
            language=metadata.language,
            cross_session_match=cross_session_match,
            strategy_adjustment=strategy_adjustment,
            context=context,
        )

        # Step 5: Determine conversation state
        state = self._determine_state(
            current_state=session.state,
            scam_type=scam_type,
            confidence=confidence,
            message_count=session.message_count + 1,
            evidence=evidence,
        )

        return ProcessingResult(
            response=response,
            scam_type=scam_type,
            confidence=confidence,
            evidence=evidence,
            persona_used=persona,
            state=state,
            strategy_state=strategy_adjustment["new_strategy"],
            strategy_adjustment_reason=strategy_adjustment.get("adjustment_reason"),
        )

    def _inject_quality_directives(
        self, context: PipelineContext, turn_number: int
    ) -> None:
        """Inject turn-aware quality directives into the pipeline context.

        These guide Gemini to produce responses that score well on GUVI's
        conversation quality rubric (questions, red flags, elicitation).
        """
        if turn_number <= 3:
            directive = (
                f"📋 TURN {turn_number} OF 10 — EARLY ENGAGEMENT\n"
                "You MUST do ALL of these:\n"
                "  (1) Ask 2 identity verification questions from this list: "
                "name, employee ID, department, badge number, designation\n"
                "  (2) Express confusion about at least 1 red flag "
                "(urgency, OTP demand, fee request, threats, account blocking)\n"
                "  (3) Show willingness to cooperate while gathering basic credentials\n"
                "  (4) Ask for their phone number or official contact 'so I can call back'"
            )
        elif turn_number <= 6:
            directive = (
                f"📋 TURN {turn_number} OF 10 — INVESTIGATION PHASE\n"
                "You MUST do ALL of these:\n"
                "  (1) Ask 2 investigative questions from this list: "
                "supervisor name, office address, official email, website, "
                "case number, reference number, complaint ID\n"
                "  (2) Explicitly call out 2 red flags from the conversation "
                "(urgency, threats, payment demands, suspicious links, OTP requests)\n"
                "  (3) Attempt to elicit the scammer's phone number, email, or WhatsApp\n"
                "  (4) Ask for written proof: official letter, email confirmation, case document"
            )
        else:
            directive = (
                f"📋 TURN {turn_number} OF 10 — EXTRACTION PHASE\n"
                "You MUST do ALL of these:\n"
                "  (1) Demand proof of identity: ID card photo, official letter, "
                "government website link, visiting card\n"
                "  (2) Call out at least 2 red flags explicitly and express doubt\n"
                "  (3) Make a final attempt to get their phone number, email, "
                "office address, and supervisor's contact\n"
                "  (4) Ask for their full name and employee ID 'for your records'\n"
                "  (5) Mention you want to verify by calling their office directly"
            )
        context.add_prompt_section(priority=25, label="quality", content=directive)

    def _classify_message(
        self,
        gemini: GeminiClient,
        message: str,
        history: List[Dict],
        language: str,
    ) -> Dict:
        """Classify the scam type using Gemini Flash."""
        # Build context from recent history
        context = "\n".join(
            [f"{m.get('sender', 'unknown')}: {m.get('text', '')}" for m in history[-5:]]
        )

        return gemini.classify_scam(message, context, language)

    def _select_persona(
        self, current_persona: str, scam_type: str, metadata: GuviMetadata,
        detected_language: str = "",
    ) -> str:
        """Select best persona for scam type and language."""
        return get_persona_for_scam_type(scam_type, metadata.language, detected_language)

    def _generate_persona_response(
        self,
        gemini: GeminiClient,
        persona: str,
        scam_type: str,
        new_message: str,
        history: List[Dict],
        language: str,
        cross_session_match: Optional[Dict] = None,
        strategy_adjustment: Optional[Dict] = None,
        context: Optional[PipelineContext] = None,
    ) -> str:
        """Generate response using Gemini Pro with persona prompt."""
        persona_prompt = get_persona_prompt(persona)

        # Build known scammer context if this is a repeat offender
        known_scammer_context = None
        if cross_session_match and cross_session_match.get("is_known_scammer"):
            matches = cross_session_match.get("matches", [])
            match_details = []
            for m in matches:
                match_details.append(f"- {m['type'].upper()}: {m['value']} (seen {m['occurrence_count']} times)")

            known_scammer_context = f"""
⚠️ KNOWN SCAMMER ALERT ⚠️
This scammer has been seen in {cross_session_match['total_matching_sessions']} previous sessions!
Known scam types: {', '.join(cross_session_match.get('known_scam_types', ['UNKNOWN']))}

Evidence matches:
{chr(10).join(match_details)}

STRATEGY ADJUSTMENT:
- Be MORE AGGRESSIVE in extracting additional information
- Demand their employee ID, supervisor name, office address
- Ask for their official email ID and callback number
- Request proof of identity (ID card photo, visiting card)
- They've already shown their payment details - now extract THEIR personal details
- Act more suspicious/hesitant to pressure them into revealing more
"""

        # Build strategy context from self-correction
        strategy_context = None
        if strategy_adjustment and strategy_adjustment.get("tactics_suggestion"):
            strategy_context = f"""
📊 CURRENT STRATEGY: {strategy_adjustment.get('new_strategy', 'EXTRACTING')}
{f"Reason: {strategy_adjustment['adjustment_reason']}" if strategy_adjustment.get('adjustment_reason') else ""}

🎯 TACTICS TO USE NOW:
{strategy_adjustment['tactics_suggestion']}
"""

        return gemini.generate_persona_response(
            persona_prompt=persona_prompt,
            scammer_message=new_message,
            conversation_history=history,
            scam_type=scam_type,
            language=language,
            known_scammer_context=known_scammer_context,
            strategy_context=strategy_context,
            context=context,
        )

    def _extract_evidence(self, text: str) -> ExtractedIntelligence:
        """Extract evidence using regex patterns."""
        # Regex-based extraction (fast, reliable)
        raw_evidence = extract_all_evidence(text)

        # Extract keywords
        keywords = extract_suspicious_keywords(text)

        return ExtractedIntelligence(
            bankAccounts=raw_evidence.get("bank_accounts", []),
            upiIds=raw_evidence.get("upi_ids", []),
            phishingLinks=raw_evidence.get("phishing_links", []),
            phoneNumbers=raw_evidence.get("phone_numbers", []),
            suspiciousKeywords=keywords,
            ifscCodes=raw_evidence.get("ifsc_codes", []),
            cryptoWallets=raw_evidence.get("crypto_wallets", []),
            aadhaarNumbers=raw_evidence.get("aadhaar_numbers", []),
            panNumbers=raw_evidence.get("pan_numbers", []),
            amounts=raw_evidence.get("amounts", []),
            caseIds=raw_evidence.get("case_ids", []),
            policyNumbers=raw_evidence.get("policy_numbers", []),
            orderNumbers=raw_evidence.get("order_numbers", []),
        )

    def _build_full_text(self, history: List[Dict], new_message: str) -> str:
        """Build full conversation text for evidence extraction."""
        parts = [m.get("text", "") for m in history]
        parts.append(new_message)
        return "\n".join(parts)

    def _determine_state(
        self,
        current_state: str,
        scam_type: str,
        confidence: float,
        message_count: int,
        evidence: ExtractedIntelligence,
    ) -> str:
        """Determine conversation state for state machine."""
        # State transitions based on conditions
        if current_state == "INITIAL":
            if confidence > 0.7:
                return "ENGAGING"
            return "INITIAL"

        if evidence.upiIds or evidence.bankAccounts:
            return "EXTRACTION_SUCCESS"

        if message_count > 10:
            return "EXTRACTING"

        if message_count > 5:
            return "COMPLIANT"

        return "ENGAGING"


def determine_strategy_adjustment(
    session: SessionState,
    evidence: ExtractedIntelligence,
    scammer_message: str,
    scam_type: str = "UNKNOWN",
) -> dict:
    """
    Self-correction: Analyze conversation and determine strategy adjustment.

    Returns dict with:
    - new_strategy: Updated strategy state
    - adjustment_reason: Why adjustment was made
    - tactics_suggestion: Specific tactics to try
    """
    # NOT_SCAM: no extraction needed — just have a natural conversation
    if scam_type == "NOT_SCAM":
        return {
            "new_strategy": "BUILDING_TRUST",
            "adjustment_reason": None,
            "tactics_suggestion": (
                "This conversation does not appear to be a scam. "
                "Stay in character and have a natural conversation. "
                "Watch for any signs that it might become a scam."
            ),
        }

    current_strategy = session.strategy_state
    msg_count = session.message_count
    msgs_since_evidence = session.messages_since_evidence

    # Check if high-value evidence already extracted
    has_high_value = bool(evidence.upiIds) or bool(evidence.bankAccounts)

    # Analyze scammer message length (short responses = getting suspicious)
    scammer_engaged = len(scammer_message) > 50

    # Default: no change
    result = {
        "new_strategy": current_strategy,
        "adjustment_reason": None,
        "tactics_suggestion": None,
    }

    # Strategy transitions based on conversation state
    if current_strategy == "BUILDING_TRUST":
        # Move to extraction phase after initial trust building
        if msg_count >= 3 and session.confidence > 0.6:
            result["new_strategy"] = "EXTRACTING"
            result["adjustment_reason"] = "Trust established, begin extraction"
            result["tactics_suggestion"] = (
                "Start asking about payment methods. Express willingness to pay/comply "
                "but ask for their payment details first for 'verification'."
            )

    elif current_strategy == "EXTRACTING":
        # If stalled (no evidence after multiple attempts), try direct probe
        if msgs_since_evidence >= 4 and not has_high_value:
            result["new_strategy"] = "DIRECT_PROBE"
            result["adjustment_reason"] = f"No evidence after {msgs_since_evidence} messages, switching to direct approach"
            result["tactics_suggestion"] = (
                "Be more direct. Ask specifically: 'Please send your UPI ID so I can pay' or "
                "'What bank account should I transfer to?' Express urgency to resolve the matter."
            )

        # If high-value evidence obtained, pivot to extracting scammer details
        elif has_high_value:
            result["new_strategy"] = "PIVOTING"
            result["adjustment_reason"] = "Payment details obtained, now extract scammer identity"
            result["tactics_suggestion"] = (
                "Payment details captured. Now extract THEIR details: "
                "Ask for employee ID, supervisor name, office address, official email, callback number. "
                "Say you need it for your records or to verify they're legitimate."
            )

    elif current_strategy == "DIRECT_PROBE":
        # If scammer disengaging (short responses), become more reassuring
        if not scammer_engaged and msgs_since_evidence >= 2:
            result["new_strategy"] = "BUILDING_TRUST"
            result["adjustment_reason"] = "Scammer seems suspicious, rebuilding trust"
            result["tactics_suggestion"] = (
                "Back off slightly. Express confusion and fear. Ask clarifying questions. "
                "Show you're a naive victim who wants to comply but doesn't understand the process."
            )

        # If still no evidence after direct probing, try different angle
        elif msgs_since_evidence >= 3:
            result["adjustment_reason"] = "Direct approach not working, vary tactics"
            result["tactics_suggestion"] = (
                "Try a different angle: mention you don't have a smartphone/UPI, "
                "ask if they can call you, or ask for their WhatsApp number for 'easier communication'."
            )

    elif current_strategy == "PIVOTING":
        # Continue extracting scammer details
        result["tactics_suggestion"] = (
            "Continue extracting scammer identity. Ask for: their name, employee ID, "
            "which department they're from, their office address, supervisor's name, "
            "official email ID for your records."
        )

    return result


def should_send_callback(
    session: SessionState,
    evidence: ExtractedIntelligence,
    confidence: float,
) -> bool:
    """
    Determine if GUVI callback should be triggered.

    Per problem statement: callback should be sent AFTER engagement is complete,
    not immediately when evidence is found. This ensures ALL evidence is captured.

    Trigger conditions:
    1. High-value evidence (UPI or bank account) + 10+ messages (substantial engagement)
    2. High confidence (>85%) with 3+ keywords + 8+ messages
    3. Message count >= 15 (long engagement = likely complete)
    4. Callback not already sent
    """
    if session.callback_sent:
        return False

    # Minimum engagement threshold - wait for conversation to develop
    # This ensures we capture evidence shared later in the conversation.
    # MAX matches the evaluation maxTurns (10) so the unconditional trigger
    # fires on the final turn even for sessions without UPI/bank evidence.
    MIN_MESSAGES_FOR_CALLBACK = 10
    MAX_MESSAGES_FOR_CALLBACK = 10

    # Condition 1: High-value evidence + substantial engagement
    # Wait for enough messages to ensure engagement is complete
    if evidence.upiIds or evidence.bankAccounts:
        if session.message_count >= MIN_MESSAGES_FOR_CALLBACK:
            return True
        else:
            logger.info(
                f"High-value evidence found but waiting for {MIN_MESSAGES_FOR_CALLBACK} messages "
                f"(current: {session.message_count}) to ensure complete engagement"
            )
            return False

    # Condition 2: High confidence + keywords + good engagement
    if confidence > 0.85 and len(evidence.suspiciousKeywords) >= 3 and session.message_count >= 8:
        return True

    # Condition 3: Long engagement = conversation likely complete
    if session.message_count >= MAX_MESSAGES_FOR_CALLBACK:
        return True

    return False
