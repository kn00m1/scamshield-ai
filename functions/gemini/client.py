"""
Google Gemini API Client for ScamShield AI.

Handles:
- Scam classification
- Persona response generation
- Evidence extraction via LLM

Uses the new google.genai SDK (replacing deprecated google.generativeai)
"""

import os
import json
import logging
import re
import threading
from typing import Dict, Any, Optional, List, TYPE_CHECKING

if TYPE_CHECKING:
    from engine.context import PipelineContext

import pybreaker
from google import genai
from google.genai import types

# Import prompts at module level to avoid Firebase import issues
from gemini.prompts.classifier import build_classifier_prompt
from gemini.prompts.extractor import build_extractor_prompt
from utils.sanitizer import sanitize_message, sanitize_history


logger = logging.getLogger(__name__)

# Model IDs in preference order — falls back automatically if primary is unavailable
GEMINI_PRIMARY_MODEL = "gemini-3-flash-preview"
GEMINI_FALLBACK_MODEL = "gemini-2.0-flash"

# Circuit breaker: opens after 5 failures in 60s, stays open for 30s
gemini_breaker = pybreaker.CircuitBreaker(
    fail_max=5,
    reset_timeout=30,
    name="gemini_api",
)

# Module-level singleton (reuses HTTP connections across requests within same instance)
_gemini_client: Optional["GeminiClient"] = None
_gemini_lock = threading.Lock()


def get_gemini_client() -> "GeminiClient":
    """Get or create a singleton GeminiClient (reuses connections across requests)."""
    global _gemini_client
    if _gemini_client is None:
        with _gemini_lock:
            if _gemini_client is None:
                _gemini_client = GeminiClient()
    return _gemini_client


class GeminiClient:
    """
    Client for Google Gemini API.

    Uses:
    - Gemini 3 Flash for fast classification and responses
    """

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize Gemini client.

        Args:
            api_key: Gemini API key. If None, reads from GEMINI_API_KEY env var.
        """
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY not found in environment")

        # Initialize the new genai client
        self.client = genai.Client(api_key=self.api_key)

        # Active model — starts with primary, falls back automatically if unavailable
        self._active_model = GEMINI_PRIMARY_MODEL

        # Safety settings - allow scam-related content for analysis
        self.safety_settings = [
            types.SafetySetting(
                category="HARM_CATEGORY_HARASSMENT",
                threshold="BLOCK_NONE"
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_HATE_SPEECH",
                threshold="BLOCK_NONE"
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_SEXUALLY_EXPLICIT",
                threshold="BLOCK_MEDIUM_AND_ABOVE"
            ),
            types.SafetySetting(
                category="HARM_CATEGORY_DANGEROUS_CONTENT",
                threshold="BLOCK_NONE"
            ),
        ]

    def _is_model_not_found(self, error: Exception) -> bool:
        """Check if the error indicates the model ID is not available."""
        err_str = str(error).lower()
        return "not found" in err_str or "404" in err_str or "does not exist" in err_str

    def _call_model(self, contents: str, config: types.GenerateContentConfig,
                    use_breaker: bool = True):
        """Call generate_content with automatic fallback if the model is unavailable."""
        for attempt in range(2):
            try:
                if use_breaker:
                    return gemini_breaker.call(
                        self.client.models.generate_content,
                        model=self._active_model,
                        contents=contents,
                        config=config,
                    )
                else:
                    return self.client.models.generate_content(
                        model=self._active_model,
                        contents=contents,
                        config=config,
                    )
            except pybreaker.CircuitBreakerError:
                raise
            except Exception as e:
                if attempt == 0 and self._is_model_not_found(e) and self._active_model != GEMINI_FALLBACK_MODEL:
                    logger.warning(
                        f"Model {self._active_model} unavailable, falling back to {GEMINI_FALLBACK_MODEL}"
                    )
                    self._active_model = GEMINI_FALLBACK_MODEL
                    continue
                raise

    def classify_scam(self, message: str, context: str = "", language: str = "English") -> Dict[str, Any]:
        """
        Classify a message as scam or not.

        Uses Gemini Flash for speed.

        Returns:
            {
                "classification": "KYC_BANKING" | "DIGITAL_ARREST" | etc.,
                "confidence": 0.0-1.0,
                "reasoning": "...",
                "red_flags": ["flag1", "flag2"]
            }
        """
        prompt = build_classifier_prompt(
            message=sanitize_message(message),
            context=sanitize_message(context),
            language=language,
        )

        try:
            response = self._call_model(
                contents=prompt,
                config=types.GenerateContentConfig(
                    max_output_tokens=500,
                    response_mime_type="application/json",
                    response_schema={
                        "type": "object",
                        "properties": {
                            "classification": {"type": "string"},
                            "confidence": {"type": "number"},
                            "reasoning": {"type": "string"},
                            "red_flags": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["classification", "confidence"],
                    },
                    safety_settings=self.safety_settings,
                ),
            )

            # Parse JSON response
            result = self._parse_json_response(response.text)

            # If parsing failed or confidence is missing, use keyword fallback
            if not result or result.get("confidence") is None:
                logger.warning("Classification returned empty/invalid result, using fallback")
                fallback = self._keyword_fallback_classification(message)
                if not result:
                    result = fallback
                else:
                    # Use max() to take the higher confidence between LLM and keyword fallback
                    # This ensures obvious scam keywords aren't ignored when LLM under-estimates
                    llm_confidence = result.get("confidence", 0.0) or 0.0
                    fallback_confidence = fallback.get("confidence", 0.0)
                    result["confidence"] = max(llm_confidence, fallback_confidence)
                    result["classification"] = result.get("classification") or fallback.get("classification", "UNKNOWN")

            return result

        except pybreaker.CircuitBreakerError:
            logger.warning("Gemini circuit breaker OPEN — using keyword fallback")
            fallback = self._keyword_fallback_classification(message)
            fallback["reasoning"] = "Circuit breaker open — keyword-only classification"
            return fallback

        except Exception as e:
            logger.error(f"Classification error: {e}")
            # Fallback: use keyword-based confidence if LLM fails
            fallback = self._keyword_fallback_classification(message)
            return {
                "classification": fallback.get("classification", "UNKNOWN"),
                "confidence": fallback.get("confidence", 0.0),
                "reasoning": f"Fallback classification (LLM error: {str(e)[:50]})",
                "red_flags": fallback.get("red_flags", [])
            }

    def _keyword_fallback_classification(self, message: str) -> Dict[str, Any]:
        """
        Fallback keyword-based classification when LLM fails.
        Ensures we still get reasonable confidence for obvious scams.
        """
        message_lower = message.lower()
        red_flags = []
        confidence = 0.0
        classification = "UNKNOWN"

        # High-confidence scam indicators
        scam_keywords = {
            "kyc": 0.3, "otp": 0.3, "account blocked": 0.3, "verify": 0.2,
            "urgent": 0.2, "immediately": 0.2, "expire": 0.2, "suspend": 0.2,
            "compromised": 0.3, "upi pin": 0.3, "bank account": 0.2,
            "arrest": 0.4, "police": 0.3, "cbi": 0.4, "cyber cell": 0.3,
            "lottery": 0.4, "prize": 0.3, "winner": 0.3, "claim": 0.2,
            "bitcoin": 0.3, "crypto": 0.3, "mining": 0.2, "guaranteed returns": 0.4,
            "trading": 0.2, "invest": 0.2, "double your money": 0.4,
        }

        for keyword, weight in scam_keywords.items():
            if keyword in message_lower:
                confidence += weight
                red_flags.append(keyword)

        confidence = min(confidence, 0.95)  # Cap at 95%

        # Determine classification based on keywords
        if "kyc" in message_lower or "account" in message_lower or "bank" in message_lower:
            classification = "KYC_BANKING"
        elif "arrest" in message_lower or "police" in message_lower or "cbi" in message_lower:
            classification = "DIGITAL_ARREST"
        elif "lottery" in message_lower or "prize" in message_lower or "winner" in message_lower:
            classification = "LOTTERY_PRIZE"
        elif "bitcoin" in message_lower or "crypto" in message_lower or "mining" in message_lower or "guaranteed returns" in message_lower:
            classification = "CRYPTO_INVESTMENT"
        elif "job" in message_lower or "earn" in message_lower or "work from home" in message_lower:
            classification = "JOB_SCAM"

        return {
            "classification": classification,
            "confidence": confidence,
            "red_flags": red_flags[:5]
        }

    def generate_persona_response(
        self,
        persona_prompt: str,
        scammer_message: str,
        conversation_history: List[Dict[str, str]],
        scam_type: str = "UNKNOWN",
        language: str = "English",
        known_scammer_context: Optional[str] = None,
        strategy_context: Optional[str] = None,
        context: Optional["PipelineContext"] = None,
    ) -> str:
        """
        Generate a response in persona character.

        Uses Gemini for nuanced, culturally-appropriate responses.

        Args:
            persona_prompt: The persona's system prompt
            scammer_message: Latest message from scammer
            conversation_history: Previous messages
            scam_type: Detected scam type
            language: Preferred language
            known_scammer_context: Context about this being a repeat scammer
            strategy_context: Self-correction strategy adjustment

        Returns:
            Persona's response string
        """
        # Build conversation context (sanitize all messages)
        safe_history = sanitize_history(conversation_history[-10:])
        history_text = "\n".join([
            f"{'Scammer' if m.get('sender') == 'scammer' else 'You'}: {m.get('text', '')}"
            for m in safe_history
        ])
        scammer_message = sanitize_message(scammer_message)

        # Include known scammer context if this is a repeat offender
        scammer_alert = ""
        if known_scammer_context:
            scammer_alert = f"""
{known_scammer_context}
"""

        # Include strategy adjustment from self-correction
        strategy_section = ""
        if strategy_context:
            strategy_section = f"""
{strategy_context}
"""

        # Include dynamic prompt sections from pipeline stages
        dynamic_sections = ""
        if context is not None:
            sections_text = context.get_prompt_sections()
            if sections_text:
                dynamic_sections = f"\n{sections_text}\n"

        full_prompt = f"""
{persona_prompt}
{scammer_alert}
{strategy_section}
{dynamic_sections}
DETECTED SCAM TYPE: {scam_type}
PREFERRED LANGUAGE: {language}

CONVERSATION HISTORY:
{history_text}

SCAMMER'S LATEST MESSAGE:
{scammer_message}

CRITICAL INSTRUCTIONS FOR YOUR RESPONSE:
1. Respond ONLY as the persona character - no explanations, no meta-commentary
2. Write 1-3 natural sentences like a REAL person would text on WhatsApp/SMS
3. Include realistic elements: typos, incomplete thoughts, Hindi-English mix
4. Show genuine emotion: confusion, worry, fear, curiosity
5. MUST include 2-3 questions (each ending with ?) to keep the conversation going and extract information
6. MUST reference at least 2 red flags or concerns (urgency demands, OTP requests, fee demands, authority claims, threats, suspicious links, payment pressure)
7. MUST attempt to extract at least 2 pieces of scammer info (name, employee ID, department, phone, email, office address, badge number, supervisor name, case number)
8. Vary question types across turns — don't repeat the same question
9. NEVER reveal you know it's a scam
10. Sound like a real Indian person texting — use appropriate persona speech patterns
11. DO NOT output any headers, bullet points, or text from the instructions above
12. DO NOT say words like "Extraction", "Technique", "Goal", "Internal", "Rules"
{f"13. IMPORTANT: This is a KNOWN SCAMMER - be more demanding and extract their employee ID, supervisor name, office location" if known_scammer_context else ""}
{f"14. FOLLOW THE STRATEGY TACTICS above - adjust your approach accordingly" if strategy_context else ""}

══════════════════════════════════════════════════════════════════════════════
RESPOND BELOW THIS LINE ONLY - Write ONLY the persona's message, nothing else:
══════════════════════════════════════════════════════════════════════════════
"""

        try:
            response = self._call_model(
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    temperature=0.8,  # Higher temp for natural variation
                    max_output_tokens=1000,  # Increased to prevent truncation
                    safety_settings=self.safety_settings,
                ),
            )

            return response.text.strip()

        except pybreaker.CircuitBreakerError:
            logger.warning("Gemini circuit breaker OPEN — using fallback response")
            return "Ek minute ruko, network problem aa raha hai. Thodi der mein message karta hoon."

        except Exception as e:
            logger.error(f"Persona response error: {e}")
            # Fallback response
            return "Ek minute, samajh nahi aaya. Phir se batao?"

    def extract_evidence_llm(self, conversation: str) -> Dict[str, Any]:
        """
        Use LLM to extract evidence from conversation.

        Complements regex extraction for natural language patterns.
        """
        prompt = build_extractor_prompt(conversation=conversation)

        try:
            response = self._call_model(
                contents=prompt,
                config=types.GenerateContentConfig(
                    max_output_tokens=500,
                    response_mime_type="application/json",
                    safety_settings=self.safety_settings,
                ),
                use_breaker=False,
            )

            return self._parse_json_response(response.text)

        except Exception as e:
            logger.error(f"Evidence extraction error: {e}")
            return {
                "upi_ids": [],
                "bank_accounts": [],
                "phone_numbers": [],
                "urls": [],
                "names_aliases": []
            }

    def _parse_json_response(self, text: str) -> Dict[str, Any]:
        """
        Parse JSON from LLM response, handling markdown code blocks and trailing content.
        """
        # Remove markdown code blocks if present
        text = text.strip()
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

        # Attempt 1: raw_decode — stops at first valid JSON object, ignores trailing content.
        # This handles cases where Gemini appends extra text after the closing brace.
        try:
            result, _ = json.JSONDecoder().raw_decode(text)
            return result
        except json.JSONDecodeError:
            pass

        # Attempt 2: greedy brace match (handles nested structures with trailing garbage)
        json_match = re.search(r'\{[\s\S]*\}', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass

        # Attempt 3: non-greedy match (last resort for simple flat objects)
        json_match = re.search(r'\{[^{}]*\}', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass

        logger.warning(f"Failed to parse JSON: {text[:200]}...")
        return {}
