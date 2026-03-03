"""
Indian Persona Prompts for Honeypot Engagement.

Each persona is designed to be culturally authentic and
effective at extracting scammer information while wasting their time.

Persona selection uses a two-tier lookup:
  1. SCAM_PERSONA_MAP — base mapping from scam type to persona
  2. LANGUAGE_PERSONA_OVERRIDES — language-based overrides
     (skipped for personas in LANGUAGE_OVERRIDE_EXEMPT)
"""

from .sharma_uncle import SHARMA_UNCLE_PROMPT
from .lakshmi_aunty import LAKSHMI_AUNTY_PROMPT
from .vikram_professional import VIKRAM_PROFESSIONAL_PROMPT

PERSONA_PROMPTS = {
    "sharma_uncle": SHARMA_UNCLE_PROMPT,
    "lakshmi_aunty": LAKSHMI_AUNTY_PROMPT,
    "vikram_professional": VIKRAM_PROFESSIONAL_PROMPT,
    # Stubs — populated when opt/engagement-depth merges its persona files
    "meera_aunty": SHARMA_UNCLE_PROMPT,           # fallback until real prompt lands
    "rajan_businessman": VIKRAM_PROFESSIONAL_PROMPT,  # fallback until real prompt lands
}

# ── Tier 1: base scam-type → persona mapping ──────────────────────────

SCAM_PERSONA_MAP = {
    "KYC_BANKING":      "sharma_uncle",
    "DIGITAL_ARREST":   "vikram_professional",
    "JOB_SCAM":         "rajan_businessman",
    "SEXTORTION":       "vikram_professional",
    "LOTTERY_PRIZE":    "lakshmi_aunty",
    "TECH_SUPPORT":     "meera_aunty",
    "INVESTMENT_SCAM":  "rajan_businessman",
    "INSURANCE_SCAM":   "sharma_uncle",
    "ROMANCE_SCAM":     "lakshmi_aunty",
    "LOAN_SCAM":        "rajan_businessman",
    "CUSTOM_DUTY":      "sharma_uncle",
    "CRYPTO_INVESTMENT": "vikram_professional",
}

# ── Tier 2: language-based overrides ──────────────────────────────────

LANGUAGE_PERSONA_OVERRIDES = {
    "tamil":   "lakshmi_aunty",
    "telugu":  "lakshmi_aunty",
    "bengali": "sharma_uncle",
}

# Personas that must never be overridden by language
# (DIGITAL_ARREST / SEXTORTION need vikram's authority)
LANGUAGE_OVERRIDE_EXEMPT = {"vikram_professional"}


def get_persona_prompt(persona_name: str) -> str:
    """Get the prompt for a specific persona."""
    return PERSONA_PROMPTS.get(
        persona_name,
        SHARMA_UNCLE_PROMPT  # Default
    )


def get_persona_for_scam_type(
    scam_type: str,
    language: str = "English",
    detected_language: str = "",
) -> str:
    """
    Select the best persona for a given scam type and language.

    Uses two-tier lookup:
      1. SCAM_PERSONA_MAP for the base persona
      2. LANGUAGE_PERSONA_OVERRIDES if the persona is not exempt
    """
    persona = SCAM_PERSONA_MAP.get(scam_type, "sharma_uncle")

    # Apply language override (use detected_language if available, else metadata language)
    lang = (detected_language or language).lower().strip()
    if lang in LANGUAGE_PERSONA_OVERRIDES and persona not in LANGUAGE_OVERRIDE_EXEMPT:
        persona = LANGUAGE_PERSONA_OVERRIDES[lang]

    return persona


__all__ = [
    "SHARMA_UNCLE_PROMPT",
    "LAKSHMI_AUNTY_PROMPT",
    "VIKRAM_PROFESSIONAL_PROMPT",
    "PERSONA_PROMPTS",
    "SCAM_PERSONA_MAP",
    "LANGUAGE_PERSONA_OVERRIDES",
    "LANGUAGE_OVERRIDE_EXEMPT",
    "get_persona_prompt",
    "get_persona_for_scam_type",
]
