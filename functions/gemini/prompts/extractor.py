"""
Evidence Extraction Prompt for Gemini.

Extracts scammer identifiers from conversations.
"""

import json

EVIDENCE_EXTRACTOR_PROMPT = """
You are extracting scammer identifiers from a conversation for law enforcement.

CONVERSATION:
{conversation}

EXTRACT ALL OF THE FOLLOWING IF PRESENT:

1. UPI IDs - Format: name@bank (e.g., fraud@oksbi, scam@paytm)
2. Bank Account Numbers - 9-18 digit numbers
3. IFSC Codes - Format: XXXX0XXXXXX (e.g., SBIN0001234)
4. Phone Numbers - Indian 10-digit starting with 6-9
5. WhatsApp Numbers - With or without +91
6. Email Addresses
7. URLs/Links - Especially suspicious shortened ones
8. Cryptocurrency Wallets - Bitcoin, Ethereum addresses
9. Telegram Links/Usernames
10. Names/Aliases - Names used by the scammer

Output ONLY raw JSON. No markdown, no code blocks, no explanation.

RESPOND IN THIS EXACT JSON FORMAT:
{{
    "upi_ids": ["<upi1>", "<upi2>"],
    "bank_accounts": [
        {{"number": "<account>", "ifsc": "<ifsc_if_found>", "beneficiary": "<name_if_found>"}}
    ],
    "phone_numbers": ["<phone1>", "<phone2>"],
    "emails": ["<email1>"],
    "urls": ["<url1>", "<url2>"],
    "crypto_wallets": ["<wallet1>"],
    "telegram": ["<username_or_link>"],
    "names_aliases": ["<name1>", "<name2>"],
    "other_identifiers": ["<any_other_ids>"]
}}

IMPORTANT:
- Only include identifiers actually found in the text
- For UPI IDs, ensure format is name@bank
- For phone numbers, normalize to 10 digits (remove +91, spaces)
- Mark empty arrays [] for categories with no matches
- Do NOT make up or guess identifiers
"""

# Few-shot examples for improved extraction accuracy
EXTRACTION_EXAMPLES = [
    {
        "conversation": (
            "Scammer: Sir your KYC expired. Send Rs 500 to kycupdate@oksbi to update."
            " Call me 9876543210 for help.\n"
            "Victim: Ok sir, which bank is this?"
        ),
        "expected": {
            "upi_ids": ["kycupdate@oksbi"],
            "bank_accounts": [],
            "phone_numbers": ["9876543210"],
            "emails": [],
            "urls": [],
            "crypto_wallets": [],
            "telegram": [],
            "names_aliases": [],
            "other_identifiers": [],
        },
    },
    {
        "conversation": (
            "Scammer: Transfer settlement amount to account 50100123456789"
            " IFSC HDFC0001234 beneficiary name Ravi Kumar.\n"
            "Victim: Sir I will check with my bank manager first."
        ),
        "expected": {
            "upi_ids": [],
            "bank_accounts": [
                {
                    "number": "50100123456789",
                    "ifsc": "HDFC0001234",
                    "beneficiary": "Ravi Kumar",
                }
            ],
            "phone_numbers": [],
            "emails": [],
            "urls": [],
            "crypto_wallets": [],
            "telegram": [],
            "names_aliases": ["Ravi Kumar"],
            "other_identifiers": [],
        },
    },
    {
        "conversation": (
            "Scammer: Join our team for easy money! Apply at bit.ly/ez-job or"
            " message @hiring_boss on Telegram. Contact hr@fakecorp.in for details.\n"
            "Victim: Sounds interesting, tell me more about the job."
        ),
        "expected": {
            "upi_ids": [],
            "bank_accounts": [],
            "phone_numbers": [],
            "emails": ["hr@fakecorp.in"],
            "urls": ["bit.ly/ez-job"],
            "crypto_wallets": [],
            "telegram": ["@hiring_boss"],
            "names_aliases": [],
            "other_identifiers": [],
        },
    },
]


def build_extractor_prompt(conversation: str) -> str:
    """Build evidence extractor prompt with few-shot examples.

    Args:
        conversation: Conversation text to extract evidence from.

    Returns:
        Complete prompt string with few-shot examples appended.
    """
    prompt = EVIDENCE_EXTRACTOR_PROMPT.format(conversation=conversation)

    examples_text = "\nFEW-SHOT EXAMPLES (follow this exact output format):\n"
    for i, ex in enumerate(EXTRACTION_EXAMPLES, 1):
        examples_text += f"\nExample {i}:\n"
        examples_text += f"Conversation: \"{ex['conversation']}\"\n"
        examples_text += f"Output: {json.dumps(ex['expected'])}\n"
    examples_text += "\nNow extract evidence from the conversation above.\n"

    return prompt + examples_text
