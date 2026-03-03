"""
Suspicious keyword extraction for scam detection.

Identifies scam indicators in conversations.
"""

from typing import Dict, List, Set, Tuple
import re


# Suspicious keywords by category (Indian scam context)
KEYWORD_CATEGORIES = {
    "kyc": [
        "KYC", "kyc update", "kyc expired", "kyc verification",
        "PAN", "Aadhaar", "aadhar", "link expired", "update details",
    ],
    "banking": [
        "account blocked", "account suspended", "account freeze",
        "RBI", "NPCI", "bank verification", "credit limit",
        "debit blocked", "transaction failed", "unauthorized",
    ],
    "otp": [
        "OTP", "one time password", "verification code", "CVV",
        "PIN", "password", "secret code", "security code",
    ],
    "urgency": [
        "urgent", "immediately", "24 hours", "today only",
        "last warning", "final notice", "time running out",
        "act now", "don't delay", "hurry",
    ],
    "authority": [
        "police", "CBI", "cyber cell", "court", "legal action",
        "arrest", "warrant", "FIR", "crime branch", "ED",
        "enforcement", "NCB", "customs", "income tax",
    ],
    "money": [
        "transfer", "payment", "fee", "charges", "refund",
        "cashback", "deposit", "penalty", "fine", "tax",
    ],
    "job": [
        "work from home", "daily earning", "easy money",
        "task", "commission", "investment", "guaranteed returns",
        "part time", "full time job", "youtube likes",
    ],
    "lottery": [
        "winner", "prize", "lottery", "lucky draw", "KBC",
        "congratulations", "selected", "jackpot", "reward",
    ],
    "threat": [
        "arrest", "jail", "prison", "legal", "case filed",
        "drugs", "parcel", "money laundering", "hawala",
        "terrorism", "fraud case",
    ],
    "crypto": [
        "bitcoin", "BTC", "ethereum", "ETH", "USDT", "crypto",
        "blockchain", "mining", "trading", "wallet address",
        "guaranteed returns", "double your money",
    ],
    "action": [
        "click here", "click link", "download", "install",
        "share", "forward", "send money", "pay now",
    ],
}

# Pre-compile keyword regex patterns at module level (avoids ~80 compilations per call)
_KEYWORD_PATTERNS: Dict[str, List[Tuple[str, re.Pattern]]] = {}
for _cat, _kws in KEYWORD_CATEGORIES.items():
    _KEYWORD_PATTERNS[_cat] = [
        (kw, re.compile(r'\b' + re.escape(kw.lower()) + r'\b'))
        for kw in _kws
    ]


def extract_suspicious_keywords(text: str) -> List[str]:
    """
    Extract suspicious keywords from conversation text.

    Returns list of unique keywords found (max 15).
    Uses word boundary matching to avoid false positives
    (e.g., "ED" shouldn't match "compromised", "FIR" shouldn't match "confirm").
    """
    found_keywords: Set[str] = set()
    text_lower = text.lower()

    for category, patterns in _KEYWORD_PATTERNS.items():
        for keyword, pattern in patterns:
            if pattern.search(text_lower):
                found_keywords.add(keyword)

    # Sort by relevance (shorter keywords first as they're more specific)
    sorted_keywords = sorted(found_keywords, key=len)

    # Limit to 15 most relevant
    return sorted_keywords[:15]


def get_keyword_score(text: str) -> float:
    """
    Calculate a suspicion score based on keyword presence.

    Returns 0.0 to 1.0 score.
    """
    keywords = extract_suspicious_keywords(text)

    # Weight by category presence
    category_weights = {
        "authority": 0.15,
        "threat": 0.15,
        "urgency": 0.12,
        "otp": 0.12,
        "banking": 0.10,
        "kyc": 0.10,
        "money": 0.08,
        "action": 0.08,
        "crypto": 0.10,
        "job": 0.05,
        "lottery": 0.05,
    }

    score = 0.0
    text_lower = text.lower()

    for category, weight in category_weights.items():
        patterns = _KEYWORD_PATTERNS.get(category, [])
        if any(pattern.search(text_lower) for _, pattern in patterns):
            score += weight

    return min(score, 1.0)
