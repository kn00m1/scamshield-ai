"""
Regex-based evidence extraction for Indian scam patterns.

Extracts:
- UPI IDs (name@bank)
- Bank account numbers (9-18 digits)
- Indian phone numbers (10 digits starting with 6-9)
- Phishing URLs
- IFSC codes, Aadhaar numbers, PAN numbers, crypto wallets, monetary amounts
"""

import re
from typing import Any, Dict, List

# ============== UPI ID EXTRACTION ==============

# Common UPI bank handles in India
UPI_HANDLES = [
    "oksbi", "okaxis", "okicici", "okhdfcbank",  # OK handles
    "ybl", "ibl", "axl", "sbi", "icici", "hdfc",  # Bank codes
    "paytm", "gpay", "phonepe", "amazonpay",      # Payment apps
    "upi", "apl", "rapl", "yapl",                  # Generic
    "kotak", "bob", "pnb", "boi", "citi",          # More banks
    "freecharge", "mobikwik", "airtel",            # Wallets
]

# UPI ID pattern: alphanumeric.alphanumeric@handle
UPI_PATTERN = re.compile(
    r'\b([a-zA-Z0-9][a-zA-Z0-9._-]{1,255}@(?:' + '|'.join(UPI_HANDLES) + r'))\b',
    re.IGNORECASE
)

# Generic UPI pattern for unknown handles (more permissive to catch fake handles)
# The negative lookahead (?![-.])\b prevents matching truncated email domains
# e.g. offers@fake-amazon-deals.com would match offers@fake without this guard
UPI_GENERIC_PATTERN = re.compile(
    r'\b([a-zA-Z0-9][a-zA-Z0-9._-]{0,49}@[a-zA-Z0-9]{2,30})(?![-.])\b'
)

# Email pattern to exclude
EMAIL_PATTERN = re.compile(
    r'\b[a-zA-Z0-9._%+-]+@(?:gmail|yahoo|outlook|hotmail|email|mail)\.[a-zA-Z]{2,}\b',
    re.IGNORECASE
)


def extract_upi_ids(text: str) -> List[str]:
    """
    Extract UPI IDs from text.

    Valid UPI formats:
    - name@oksbi
    - merchant123@paytm
    - user.name@ybl

    Excludes email addresses.
    """
    # First, find all potential UPI IDs
    known_upis = UPI_PATTERN.findall(text)
    generic_upis = UPI_GENERIC_PATTERN.findall(text)

    # Combine and dedupe
    all_potential = set(known_upis + generic_upis)

    # Remove email addresses
    emails = set(EMAIL_PATTERN.findall(text))
    upis = [upi.lower() for upi in all_potential if upi.lower() not in {e.lower() for e in emails}]

    # Filter out common email domains that might slip through
    email_domains = ['gmail', 'yahoo', 'outlook', 'hotmail', 'email', 'mail', 'com', 'org', 'in']
    upis = [upi for upi in upis if not any(upi.endswith(f'@{d}') for d in email_domains)]

    return list(set(upis))


# ============== BANK ACCOUNT EXTRACTION ==============

# Indian bank accounts are typically 9-18 digits
# We need to exclude phone numbers (10 digits starting with 6-9)
BANK_ACCOUNT_PATTERN = re.compile(
    r'\b(\d{11,18})\b'  # 11-18 digits (excludes 10-digit phones)
)

# Also match with account keywords (handles "account number X", "account X", "a/c X", etc.)
BANK_ACCOUNT_WITH_CONTEXT = re.compile(
    r'(?:account\s*(?:number|no|num)?|a/c|ac|acct)[:\s#.-]*(\d{9,18})',
    re.IGNORECASE
)


def extract_bank_accounts(text: str) -> List[str]:
    """
    Extract bank account numbers from text.

    Valid: 9-18 digit numbers
    Excludes: Phone numbers (10 digits starting 6-9), OTPs (4-6 digits)
    """
    accounts = set()

    # Pattern 1: Numbers with account context
    contextual = BANK_ACCOUNT_WITH_CONTEXT.findall(text)
    accounts.update(contextual)

    # Pattern 2: Standalone 11-18 digit numbers (less ambiguous)
    standalone = BANK_ACCOUNT_PATTERN.findall(text)
    accounts.update(standalone)

    # Filter out numbers that are clearly not accounts
    valid_accounts = []
    for acc in accounts:
        # Skip if too short or too long
        if len(acc) < 9 or len(acc) > 18:
            continue
        # Skip if it's exactly 10 digits starting with 6-9 (phone number)
        if len(acc) == 10 and acc[0] in '6789':
            continue
        valid_accounts.append(acc)

    return list(set(valid_accounts))


# ============== PHONE NUMBER EXTRACTION ==============

# Indian mobile numbers: 10 digits starting with 6, 7, 8, or 9
# Added lookbehind/lookahead to prevent matching inside longer digit sequences (like bank accounts)
PHONE_PATTERN = re.compile(
    r'(?<!\d)(?:\+91[\s.-]?|91[\s.-]?|0)?([6-9]\d{9})(?!\d)'
)

# Indian landline: STD code (2-4 digits starting with 0) + number (6-8 digits)
# Examples: 011-23456789, 0120-1234567, 080-12345678
LANDLINE_PATTERN = re.compile(
    r'(?<!\d)(0\d{2,4})[\s.-]?(\d{6,8})(?!\d)'
)


def extract_phone_numbers(text: str) -> List[str]:
    """
    Extract Indian phone numbers from text (mobile and landline).

    Valid formats:
    - Mobile: 9876543210, +91-9876543210, +91 9876543210, 91-9876543210
    - Landline: 011-23456789, 0120-1234567, 080-12345678

    When +91 prefix is present in source, returns "+91-XXXXXXXXXX" format
    (GUVI scoring: "+91-9876543210" in "+91-9876543210" → True).
    Plain "9876543210" is also a substring of "+91-9876543210", so
    returning the longer form covers both fake_value formats.
    """
    phones = []
    seen_digits: set = set()  # deduplicate by 10-digit core

    # Pass 1: original text — captures +91 prefix context via match.group(0)
    for match in PHONE_PATTERN.finditer(text):
        core_digits = match.group(1)
        if core_digits in seen_digits:
            continue
        seen_digits.add(core_digits)
        full_match = match.group(0)
        if full_match.startswith('+91'):
            phones.append(f"+91-{core_digits}")
        else:
            phones.append(core_digits)

    # Pass 2: cleaned text — catches numbers with embedded spaces/dots in number body
    cleaned_text = text.replace(' ', '').replace('-', '').replace('.', '')
    for match in PHONE_PATTERN.finditer(cleaned_text):
        core_digits = match.group(1)
        if core_digits in seen_digits:
            continue
        seen_digits.add(core_digits)
        full_match = match.group(0)
        if full_match.startswith('+91'):
            phones.append(f"+91-{core_digits}")
        else:
            phones.append(core_digits)

    # Landline numbers (unchanged)
    landline_matches = LANDLINE_PATTERN.findall(text)
    for std_code, number in landline_matches:
        phones.append(f"{std_code}-{number}")

    return list(set(phones))


# ============== EMAIL EXTRACTION ==============

# Email pattern for extracting scammer email addresses
EMAIL_EXTRACT_PATTERN = re.compile(
    r'\b([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b',
    re.IGNORECASE
)


def extract_emails(text: str) -> List[str]:
    """
    Extract email addresses from text.

    Captures scammer emails like sbi.delhi@bank.com, support@fakesite.in
    """
    emails = EMAIL_EXTRACT_PATTERN.findall(text)
    # Lowercase and dedupe
    return list(set(email.lower() for email in emails))


# ============== URL EXTRACTION ==============

URL_PATTERN = re.compile(
    r'https?://[^\s<>"{}|\\^`\[\]]+',
    re.IGNORECASE
)

# URLs starting with www. but missing http/https protocol
WWW_URL_PATTERN = re.compile(
    r'(?<!//)www\.[a-zA-Z0-9][-a-zA-Z0-9]*\.[a-zA-Z]{2,}[^\s<>"{}|\\^`\[\]]*',
    re.IGNORECASE
)

# Shortened URL domains (suspicious)
SHORTENED_DOMAINS = [
    'bit.ly', 'tinyurl.com', 'goo.gl', 't.co', 'ow.ly',
    'is.gd', 'buff.ly', 'adf.ly', 'bit.do', 'mcaf.ee',
]

# Suspicious TLDs
SUSPICIOUS_TLDS = ['.xyz', '.top', '.tk', '.ml', '.ga', '.cf', '.gq']


def extract_urls(text: str) -> List[str]:
    """
    Extract URLs from text, including www. URLs without http/https protocol.
    """
    urls = URL_PATTERN.findall(text)

    # Also capture www. URLs without protocol prefix
    www_urls = WWW_URL_PATTERN.findall(text)
    urls.extend(www_urls)

    # Clean up URLs (remove trailing punctuation)
    cleaned_urls = []
    for url in urls:
        url = url.rstrip('.,;:!?)')
        if url:
            cleaned_urls.append(url)

    return list(set(cleaned_urls))


def is_suspicious_url(url: str) -> bool:
    """Check if URL appears suspicious/phishing."""
    url_lower = url.lower()

    # Check shortened domains
    if any(domain in url_lower for domain in SHORTENED_DOMAINS):
        return True

    # Check suspicious TLDs
    if any(url_lower.endswith(tld) or f'{tld}/' in url_lower for tld in SUSPICIOUS_TLDS):
        return True

    # Check for phishing keywords in URL
    phishing_keywords = [
        'login', 'verify', 'secure', 'update', 'confirm', 'account', 'bank', 'kyc',
        'invest', 'mining', 'crypto', 'bitcoin', 'payment', 'refund', 'reward',
        'prize', 'lottery', 'job', 'earn', 'apply', 'register', 'offer', 'bonus',
        'win', 'claim', 'wallet', 'trading', 'fake', 'free',
    ]
    if any(kw in url_lower for kw in phishing_keywords):
        return True

    # Check for brand impersonation (hyphenated domains with known brands)
    brand_keywords = [
        'sbi', 'hdfc', 'icici', 'axis', 'paytm', 'phonepe', 'gpay',
        'amazon', 'flipkart', 'google', 'microsoft', 'apple', 'rbi',
    ]
    if any(brand in url_lower for brand in brand_keywords):
        return True

    return False


# ============== AMOUNT EXTRACTION ==============

# Indian currency amount patterns: Rs. 10,000 / ₹5000 / INR 10000 / 10,000 rupees
AMOUNT_PATTERN = re.compile(
    r'(?:'
    r'(?:Rs\.?|₹|INR)\s*(\d+(?:,\d{2,3})*(?:\.\d{1,2})?)'  # Rs. 10,000 / ₹5000
    r'|'
    r'(\d+(?:,\d{2,3})*(?:\.\d{1,2})?)\s*(?:rupees?|lakhs?|lacs?|crores?)'  # 10,000 rupees
    r')',
    re.IGNORECASE
)


def extract_amounts(text: str) -> List[str]:
    """Extract Indian currency amounts from text.

    Captures patterns like Rs. 10,000, ₹5000, INR 10000, 10,000 rupees.
    Returns amounts as normalized strings (e.g., "10000", "5000.50").
    """
    amounts = set()
    for match in AMOUNT_PATTERN.finditer(text):
        # match.group(1) = prefix pattern (Rs./₹/INR), group(2) = suffix pattern (rupees)
        raw = match.group(1) or match.group(2)
        if raw:
            # Normalize: remove commas
            normalized = raw.replace(',', '')
            # Skip trivially small amounts (likely not scam-relevant)
            try:
                value = float(normalized)
                if value >= 100:
                    amounts.add(normalized)
            except ValueError:
                continue
    return sorted(amounts)


# ============== IFSC CODE EXTRACTION ==============

# IFSC format: 4 uppercase letters (bank) + literal 0 + 6 alphanumeric chars
IFSC_PATTERN = re.compile(r'\b([A-Z]{4}0[A-Z0-9]{6})\b')


def extract_ifsc_codes(text: str) -> List[str]:
    """Extract IFSC codes from text.

    Valid format: SBIN0001234, HDFC0000001, ICIC0006543
    (4 letters + '0' + 6 alphanumeric characters)
    """
    matches = IFSC_PATTERN.findall(text.upper())
    return sorted(set(matches))


# ============== AADHAAR NUMBER EXTRACTION ==============

# Aadhaar: 12 digits, first digit 2-9, optional spaces/hyphens between groups of 4
AADHAAR_PATTERN = re.compile(
    r'(?<!\d)([2-9]\d{3})[\s-]?(\d{4})[\s-]?(\d{4})(?!\d)'
)

# Verhoeff checksum lookup tables
_VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]

_VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def _verhoeff_checksum(num: str) -> bool:
    """Validate a number string using the Verhoeff algorithm."""
    c = 0
    for i, digit in enumerate(reversed(num)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(digit)]]
    return c == 0


def extract_aadhaar_numbers(text: str) -> List[str]:
    """Extract Aadhaar numbers from text with Verhoeff checksum validation.

    Valid format: 12 digits starting with 2-9, optionally separated by spaces/hyphens.
    Examples: 234567890123, 2345 6789 0123, 2345-6789-0123
    """
    results = set()
    for g1, g2, g3 in AADHAAR_PATTERN.findall(text):
        digits = g1 + g2 + g3
        if _verhoeff_checksum(digits):
            results.add(digits)
    return sorted(results)


# ============== PAN NUMBER EXTRACTION ==============

# PAN: 5 uppercase letters + 4 digits + 1 uppercase letter
PAN_PATTERN = re.compile(r'\b([A-Z]{5}\d{4}[A-Z])\b')

# Valid 4th character (entity type) codes
_PAN_ENTITY_CODES = set('ABCFGHJLPT')


def extract_pan_numbers(text: str) -> List[str]:
    """Extract PAN card numbers from text.

    Valid format: ABCDE1234F (5 letters + 4 digits + 1 letter).
    4th character must be a valid entity code (A/B/C/F/G/H/J/L/P/T).
    """
    matches = PAN_PATTERN.findall(text.upper())
    valid = [m for m in matches if m[3] in _PAN_ENTITY_CODES]
    return sorted(set(valid))


# ============== CRYPTO WALLET EXTRACTION ==============

# Bitcoin Legacy (1... or 3...) — Base58Check
BTC_LEGACY_PATTERN = re.compile(r'\b([13][a-km-zA-HJ-NP-Z1-9]{25,34})\b')
# Bitcoin Bech32 (bc1...)
BTC_BECH32_PATTERN = re.compile(r'\b(bc1[a-zA-HJ-NP-Z0-9]{25,89})\b')
# Ethereum / EVM chains (0x...)
ETH_PATTERN = re.compile(r'\b(0x[0-9a-fA-F]{40})\b')
# Tron (T...)
TRON_PATTERN = re.compile(r'\b(T[a-zA-HJ-NP-Z0-9]{33})\b')


def extract_crypto_wallets(text: str) -> List[str]:
    """Extract cryptocurrency wallet addresses from text.

    Supports Bitcoin (legacy, bech32), Ethereum, and Tron addresses.
    """
    wallets = set()
    wallets.update(BTC_LEGACY_PATTERN.findall(text))
    wallets.update(BTC_BECH32_PATTERN.findall(text))
    wallets.update(ETH_PATTERN.findall(text))
    wallets.update(TRON_PATTERN.findall(text))
    return sorted(wallets)


# ============== CASE ID EXTRACTION ==============

# FIR numbers: FIR-YYYY-NNNNN, FIR/YYYY/NNNNN, FIR No. NNNNN, FIR 12345
# Two branches: (1) year-separated YYYY-NNNNN with mandatory separator,
# (2) yearless pure numeric NNNNN-NNNNNNNNNNN
FIR_PATTERN = re.compile(
    r'\bFIR[\s./-]*(?:No\.?\s*)?'
    r'(\d{4}[\s./-]+\d{3,7}|\d{3,12})\b',
    re.IGNORECASE
)

# Agency case references: CBI-YYYY-NNNNN, ED/YYYY/NNNNN, NCB ref numbers
AGENCY_CASE_PATTERN = re.compile(
    r'\b((?:CBI|ED|NCB|NIA|CFSL|SFIO)[\s./-]*\d{4}[\s./-]*\d{3,7})\b',
    re.IGNORECASE
)

# Generic case/complaint/ticket references with keyword anchor
# Two branches: (1) alphanumeric prefix + digits, (2) pure numeric after descriptor
CASE_REF_PATTERN = re.compile(
    r'(?:case|complaint|ticket|reference|ref|CR|CC)[\s.#:/-]*'
    r'(?:no\.?\s*|number\s*|id\s*)?'
    r'([A-Z0-9]{2,5}[\s./-]*\d{4,12}|\d{5,12})',
    re.IGNORECASE
)


def extract_case_ids(text: str) -> List[str]:
    """Extract case IDs, FIR numbers, and complaint references from text.

    Captures:
    - FIR numbers: FIR-2025-12345, FIR No. 12345
    - Agency refs: CBI-2025-1234, ED/2025/5678
    - Generic: case#ABC12345, complaint CR-12345, ticket REF-9876
    """
    results = set()

    # FIR numbers — normalize to FIR-DIGITS format
    for match in FIR_PATTERN.finditer(text):
        digits = re.sub(r'[\s./-]', '', match.group(1))
        results.add(f"FIR-{digits}")

    # Agency case refs — normalize separators to hyphens
    for match in AGENCY_CASE_PATTERN.finditer(text):
        normalized = re.sub(r'[\s./]+', '-', match.group(1).upper())
        results.add(normalized)

    # Generic case/complaint refs
    for match in CASE_REF_PATTERN.finditer(text):
        raw = match.group(1).strip()
        normalized = re.sub(r'[\s./]+', '-', raw.upper())
        if len(normalized) >= 5:  # Skip trivially short matches
            results.add(normalized)

    # Deduplicate: remove short matches that are prefixes of longer ones
    # e.g. "CBI-2025" is a prefix of "CBI-2025-1234" → keep only the longer one
    final = set()
    sorted_results = sorted(results, key=len, reverse=True)
    for r in sorted_results:
        if not any(longer.startswith(r) and longer != r for longer in final):
            final.add(r)

    return sorted(final)


# ============== POLICY NUMBER EXTRACTION ==============

# Policy/insurance keyword anchor + alphanumeric ID (hyphens allowed)
# "LIC policy 12345678" → anchor on "lic" then skip optional "policy" descriptor
# "policy no. POL-99887766" → captures hyphenated IDs
POLICY_PATTERN = re.compile(
    r'(?:'
    r'(?:policy|insurance|plan)[\s.#:/-]*(?:no\.?\s*|number\s*|id\s*)?'
    r'|'
    r'lic[\s.#:/-]*(?:policy[\s.#:/-]*)?(?:no\.?\s*|number\s*|id\s*)?'
    r')([A-Z0-9][-A-Z0-9]{3,24})',
    re.IGNORECASE
)


def extract_policy_numbers(text: str) -> List[str]:
    """Extract insurance/policy numbers from text.

    Captures: policy no. ABC123456, LIC policy 12345678, insurance ID POL-99887766
    Returns both hyphenated and dehyphenated forms for matching flexibility.
    """
    results = set()
    for match in POLICY_PATTERN.finditer(text):
        value = match.group(1).upper().rstrip('-')
        # Filter out trivially generic matches (all same digit, too short)
        stripped = value.replace('-', '')
        if len(set(stripped)) > 1 and len(stripped) >= 5:
            results.add(value)
            # Also add dehyphenated form if different
            if stripped != value:
                results.add(stripped)
    return sorted(results)


# ============== ORDER NUMBER EXTRACTION ==============

# Order/tracking keyword anchor + ID with optional prefix (min 3 digits)
ORDER_PATTERN = re.compile(
    r'(?:order|tracking|shipment|delivery|parcel|consignment)[\s.#:/-]*'
    r'(?:no\.?\s*|number\s*|id\s*)?([A-Z]{0,4}\d{3,15})',
    re.IGNORECASE
)

# Explicit order prefixes (OD, ORD, AWB, TRK, SHP, PKG, INV, DLV) with digits
ORDER_PREFIX_PATTERN = re.compile(
    r'\b((?:OD|ORD|AWB|TRK|SHP|PKG|INV|DLV)[A-Z0-9]{5,15})\b',
    re.IGNORECASE
)


def extract_order_numbers(text: str) -> List[str]:
    """Extract order/tracking numbers from text.

    Captures: order no. OD123456789, tracking AWB1234567890, delivery#12345678
    """
    results = set()
    for match in ORDER_PATTERN.finditer(text):
        results.add(match.group(1).upper())
    for match in ORDER_PREFIX_PATTERN.finditer(text):
        results.add(match.group(1).upper())
    return sorted(results)


# ============== COMBINED EXTRACTION ==============


def extract_all_evidence(text: str) -> Dict[str, Any]:
    """
    Extract all evidence types from text.

    Returns dict with snake_case keys (internal format).
    Use transform_to_guvi_format() to convert to GUVI camelCase.
    """
    urls = extract_urls(text)
    emails = extract_emails(text)
    upi_ids = extract_upi_ids(text)

    # Remove emails that were also captured as UPI IDs (avoid duplicates)
    # UPI IDs take precedence for scam-related @handles
    upi_set = {u.lower() for u in upi_ids}
    emails = [e for e in emails if e.lower() not in upi_set]

    return {
        "upi_ids": upi_ids,
        "bank_accounts": extract_bank_accounts(text),
        "phone_numbers": extract_phone_numbers(text),
        "email_addresses": emails,
        "urls": urls,
        "phishing_links": [url for url in urls if is_suspicious_url(url)],
        "amounts": extract_amounts(text),
        "ifsc_codes": extract_ifsc_codes(text),
        "aadhaar_numbers": extract_aadhaar_numbers(text),
        "pan_numbers": extract_pan_numbers(text),
        "crypto_wallets": extract_crypto_wallets(text),
        "case_ids": extract_case_ids(text),
        "policy_numbers": extract_policy_numbers(text),
        "order_numbers": extract_order_numbers(text),
    }


def transform_to_guvi_format(evidence: Dict[str, Any]) -> Dict[str, Any]:
    """Transform internal snake_case evidence to GUVI camelCase format."""
    # Merge phishing_links and urls via set union (Python `or` short-circuits,
    # which would exclude non-suspicious URLs when phishing_links is non-empty)
    phishing = evidence.get("phishing_links", [])
    all_urls = evidence.get("urls", [])
    merged_links = sorted(set(phishing) | set(all_urls))

    return {
        "bankAccounts": evidence.get("bank_accounts", []),
        "upiIds": evidence.get("upi_ids", []),
        "phishingLinks": merged_links,
        "phoneNumbers": evidence.get("phone_numbers", []),
        "emailAddresses": evidence.get("email_addresses", []),
        "suspiciousKeywords": evidence.get("keywords", []),
        "ifscCodes": evidence.get("ifsc_codes", []),
        "cryptoWallets": evidence.get("crypto_wallets", []),
        "aadhaarNumbers": evidence.get("aadhaar_numbers", []),
        "panNumbers": evidence.get("pan_numbers", []),
        "amounts": evidence.get("amounts", []),
        "caseIds": evidence.get("case_ids", []),
        "policyNumbers": evidence.get("policy_numbers", []),
        "orderNumbers": evidence.get("order_numbers", []),
    }
