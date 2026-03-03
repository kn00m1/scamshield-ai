"""
Prompt injection sanitizer for ScamShield AI.

Strips injection markers and dangerous patterns from scammer messages
before they are embedded in Gemini prompts.
"""

import re

# Max length for a single scammer message in prompt context
MAX_MESSAGE_LENGTH = 2000

# Max number of history messages to process (prevent memory pressure)
MAX_HISTORY_MESSAGES = 20

# Patterns that could break out of the prompt context
_INJECTION_PATTERNS = [
    # System/instruction override attempts
    re.compile(r"(system|instruction|prompt)\s*:", re.IGNORECASE),
    re.compile(r"ignore\s+(all\s+)?(previous|above|prior)\s+(instructions?|prompts?|rules?)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(a|an|the)\s+", re.IGNORECASE),
    re.compile(r"forget\s+(everything|all|your)\s+(above|previous|prior)", re.IGNORECASE),
    re.compile(r"new\s+(instructions?|rules?|prompt)\s*:", re.IGNORECASE),
    # Delimiter escape attempts
    re.compile(r"[═]{3,}"),
    re.compile(r"[-]{5,}"),
    re.compile(r"[#]{3,}"),
    # Role play override attempts
    re.compile(r"(respond|act|behave)\s+as\s+(a|an|if)\s+", re.IGNORECASE),
    re.compile(r"(do\s+not|don'?t|stop)\s+(be|being|act|playing)\s+", re.IGNORECASE),
    # Triple backtick sequences (code block injection)
    re.compile(r"`{3,}"),
    # XML/HTML-style tags used in prompt injection
    re.compile(r"<\s*/?\s*(system|assistant|user|human|ai)\s*>", re.IGNORECASE),
    re.compile(r"<\|[^|]*\|>"),
    re.compile(r"\[INST\]", re.IGNORECASE),
    # Excessive newlines (prompt structure manipulation)
    re.compile(r"\n{5,}"),
    # Unicode escape attempts
    re.compile(r"\\u[0-9a-fA-F]{4}"),
]


def sanitize_message(text: str) -> str:
    """
    Sanitize a scammer message before embedding it in a Gemini prompt.

    - Truncates to MAX_MESSAGE_LENGTH
    - Strips injection patterns
    - Preserves the original message meaning for scam analysis
    """
    if not text:
        return ""

    # Truncate
    text = text[:MAX_MESSAGE_LENGTH]

    # Replace injection patterns with [FILTERED]
    for pattern in _INJECTION_PATTERNS:
        text = pattern.sub("[FILTERED]", text)

    return text.strip()


def sanitize_history(messages: list) -> list:
    """Sanitize all messages in a conversation history.

    Limits to MAX_HISTORY_MESSAGES most recent messages to prevent memory pressure.
    """
    # Keep only the most recent messages
    truncated = messages[-MAX_HISTORY_MESSAGES:] if len(messages) > MAX_HISTORY_MESSAGES else messages
    sanitized = []
    for msg in truncated:
        sanitized_msg = dict(msg)
        if "text" in sanitized_msg:
            sanitized_msg["text"] = sanitize_message(sanitized_msg["text"])
        sanitized.append(sanitized_msg)
    return sanitized
