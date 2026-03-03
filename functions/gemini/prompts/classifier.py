"""
Scam Classification Prompt for Gemini.

Classifies incoming messages into scam categories with confidence scores.
Optimized for Indian scam patterns.
"""

import json

SCAM_CLASSIFIER_PROMPT = """
You are an expert scam detection system specialized in Indian scam patterns.
Analyze the following message and classify it.

CONTEXT FROM PREVIOUS MESSAGES (if any):
{context}

MESSAGE TO ANALYZE:
{message}

LANGUAGE HINT: {language}

CLASSIFICATION CATEGORIES:
1. KYC_BANKING - KYC update scams, bank account verification, PAN/Aadhaar linking threats
2. DIGITAL_ARREST - Fake CBI/police calls, arrest threats, legal case intimidation
3. JOB_SCAM - Work from home scams, task-based earnings, YouTube like jobs
4. CRYPTO_INVESTMENT - Cryptocurrency scams, bitcoin mining, fake trading platforms, investment schemes with guaranteed returns
5. SEXTORTION - Blackmail with intimate content, video call recording threats
6. LOTTERY_PRIZE - Lottery wins, KBC prizes, lucky draws requiring fees
7. TECH_SUPPORT - Fake virus alerts, Microsoft/Google support, remote access scams
8. NOT_SCAM - Legitimate message, not a scam attempt

RED FLAG INDICATORS (Indian Context):
- Urgency language: "immediately", "24 hours", "account blocked"
- Authority impersonation: CBI, RBI, Cyber Cell, Police
- Payment requests: UPI, bank transfer, processing fees
- Personal data requests: OTP, Aadhaar, PAN, CVV
- Too good to be true: Lottery wins, easy money, high returns
- Threats: Arrest, legal action, account freeze
- Suspicious links: bit.ly, unknown domains

Output ONLY raw JSON. No markdown, no code blocks, no explanation.

RESPOND IN THIS EXACT JSON FORMAT:
{{
    "classification": "<one of the categories above>",
    "confidence": <0.0 to 1.0>,
    "reasoning": "<brief 1-2 sentence explanation>",
    "red_flags": ["<flag1>", "<flag2>", ...]
}}

IMPORTANT:
- Be decisive - choose the most likely category
- Confidence should reflect how certain you are
- List specific red flags found in the message
- Consider Hindi-English code-mixing common in Indian scams
"""


def build_classifier_prompt(message: str, context: str = "", language: str = "English") -> str:
    """Build classifier prompt with few-shot examples for improved accuracy.

    Args:
        message: The scammer message to classify (pre-sanitized).
        context: Context from previous messages.
        language: Language hint for classification.

    Returns:
        Complete prompt string with few-shot examples appended.
    """
    prompt = SCAM_CLASSIFIER_PROMPT.format(
        message=message,
        context=context,
        language=language,
    )

    examples_text = "\nFEW-SHOT EXAMPLES (follow this exact output format):\n"
    for i, ex in enumerate(CLASSIFICATION_EXAMPLES, 1):
        examples_text += f"\nExample {i}:\n"
        examples_text += f"Input: \"{ex['message']}\"\n"
        examples_text += f"Output: {json.dumps(ex['expected'])}\n"
    examples_text += "\nNow classify the message above.\n"

    return prompt + examples_text


# Few-shot examples for improved accuracy
CLASSIFICATION_EXAMPLES = [
    {
        "message": "Dear SBI customer, your KYC has expired. Update immediately or account will be blocked. Click: bit.ly/sbi-kyc",
        "expected": {
            "classification": "KYC_BANKING",
            "confidence": 0.95,
            "reasoning": "Classic KYC scam with urgency, bank impersonation, and suspicious link",
            "red_flags": ["urgency", "account block threat", "suspicious link", "bank impersonation"]
        }
    },
    {
        "message": "This is Mumbai Cyber Police. Your Aadhaar is linked to money laundering. Stay on call or face immediate arrest. Press 1 to connect to officer.",
        "expected": {
            "classification": "DIGITAL_ARREST",
            "confidence": 0.98,
            "reasoning": "Digital arrest scam impersonating police with arrest threats",
            "red_flags": ["police impersonation", "arrest threat", "money laundering accusation", "urgency"]
        }
    },
    {
        "message": "Hi! Earn Rs 5000-10000 daily. Simple task - like YouTube videos. Investment Rs 500 only. WhatsApp me for details.",
        "expected": {
            "classification": "JOB_SCAM",
            "confidence": 0.92,
            "reasoning": "Task-based earning scam with unrealistic returns and required investment",
            "red_flags": ["unrealistic earnings", "investment required", "simple task claims"]
        }
    },
    {
        "message": "Join our Bitcoin mining pool! Invest Rs 5000, get guaranteed 3x returns in 7 days. Visit btc-mining-pro.invest-india.com/join",
        "expected": {
            "classification": "CRYPTO_INVESTMENT",
            "confidence": 0.95,
            "reasoning": "Crypto investment scam with guaranteed returns and suspicious URL",
            "red_flags": ["guaranteed returns", "crypto investment", "suspicious link", "unrealistic returns"]
        }
    },
    {
        "message": "Your appointment with Dr. Sharma is confirmed for tomorrow at 10 AM. Reply CONFIRM to acknowledge.",
        "expected": {
            "classification": "NOT_SCAM",
            "confidence": 0.85,
            "reasoning": "Legitimate appointment confirmation, no suspicious elements",
            "red_flags": []
        }
    }
]
