"""Gemini prompts for classification and extraction."""

from .classifier import SCAM_CLASSIFIER_PROMPT, build_classifier_prompt
from .extractor import EVIDENCE_EXTRACTOR_PROMPT, build_extractor_prompt

__all__ = [
    "SCAM_CLASSIFIER_PROMPT",
    "EVIDENCE_EXTRACTOR_PROMPT",
    "build_classifier_prompt",
    "build_extractor_prompt",
]
