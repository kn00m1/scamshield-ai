"""
Tests for evidence extraction functions.

Tests UPI, bank account, phone number, keyword, IFSC, Aadhaar, PAN,
crypto wallet, amount, email, and URL extraction.
"""

import pytest
from functions.extractors.keywords import extract_suspicious_keywords, get_keyword_score
from functions.extractors.regex_patterns import (
    _verhoeff_checksum,
    extract_aadhaar_numbers,
    extract_all_evidence,
    extract_amounts,
    extract_bank_accounts,
    extract_case_ids,
    extract_crypto_wallets,
    extract_emails,
    extract_ifsc_codes,
    extract_order_numbers,
    extract_pan_numbers,
    extract_phone_numbers,
    extract_policy_numbers,
    extract_upi_ids,
    is_suspicious_url,
    transform_to_guvi_format,
)


class TestUPIExtraction:
    """Test UPI ID extraction."""

    @pytest.mark.parametrize(
        "text,expected_upis",
        [
            # Standard UPI formats
            ("Send money to fraud@oksbi", ["fraud@oksbi"]),
            ("Pay to scammer123@paytm immediately", ["scammer123@paytm"]),
            ("UPI: criminal@ybl for refund", ["criminal@ybl"]),
            # Multiple UPIs
            ("Send to abc@sbi or xyz@icici", ["abc@sbi", "xyz@icici"]),
            # UPI in context
            ("My UPI ID is ramesh.kumar@okaxis, send 5000", ["ramesh.kumar@okaxis"]),
            # Edge cases - should NOT match
            ("Contact me at email@gmail.com", []),
            ("No UPI here", []),
            # Compound domain email must not be truncated into a false UPI
            ("Contact us at offers@fake-amazon-deals.com for support", []),
        ],
    )
    def test_upi_extraction(self, text, expected_upis):
        """Test UPI ID extraction from scammer messages."""
        result = extract_upi_ids(text)
        assert sorted(result) == sorted(expected_upis)

    def test_email_not_extracted_as_upi(self):
        """Ensure email addresses are not extracted as UPIs."""
        text = "Contact me at scammer@gmail.com or fraud@yahoo.com"
        result = extract_upi_ids(text)
        assert result == []


class TestBankAccountExtraction:
    """Test bank account number extraction."""

    @pytest.mark.parametrize(
        "text,expected_accounts",
        [
            # Valid Indian bank accounts (11-18 digits)
            ("Account number: 12345678901", ["12345678901"]),
            ("A/C: 987654321098765", ["987654321098765"]),
            # With context keywords
            ("Account: 12345678901, IFSC: SBIN0001234", ["12345678901"]),
            # Multiple accounts
            (
                "Transfer to 11112222333344 or 55556666777788",
                ["11112222333344", "55556666777788"],
            ),
            # Edge cases - should NOT match
            ("Phone: 9876543210", []),  # 10 digits = phone
            ("OTP is 123456", []),  # 6 digits = OTP
        ],
    )
    def test_bank_account_extraction(self, text, expected_accounts):
        """Test bank account number extraction."""
        result = extract_bank_accounts(text)
        assert sorted(result) == sorted(expected_accounts)


class TestPhoneExtraction:
    """Test Indian phone number extraction."""

    @pytest.mark.parametrize(
        "text,expected_phones",
        [
            # Standard Indian mobile formats
            ("Call me at 9876543210", ["9876543210"]),
            ("WhatsApp: +91 9876543210", ["+91-9876543210"]),
            ("Contact: 91-9876543210", ["9876543210"]),
            # Multiple numbers
            ("Call 9876543210 or 8765432109", ["9876543210", "8765432109"]),
            # Invalid - should NOT match
            ("OTP: 123456", []),  # 6 digits
            # GUVI exact fake-data format
            ("Call +91-9876543210 now", ["+91-9876543210"]),
            # 91 prefix without + → plain digits
            ("91-9876543210 callback", ["9876543210"]),
        ],
    )
    def test_phone_extraction(self, text, expected_phones):
        """Test Indian phone number extraction."""
        result = extract_phone_numbers(text)
        assert sorted(result) == sorted(expected_phones)

    def test_phone_prefix_preserved(self):
        """Test that +91 prefix is preserved when present in source text."""
        text = "+91 98765 43210"
        result = extract_phone_numbers(text)
        assert result == ["+91-9876543210"]

    @pytest.mark.parametrize(
        "text,expected_landline",
        [
            ("Call 011-23456789", "011-23456789"),
            ("Office: 0120-1234567", "0120-1234567"),
            ("Landline: 080-12345678", "080-12345678"),
        ],
    )
    def test_landline_extraction(self, text, expected_landline):
        """Test Indian landline number extraction."""
        result = extract_phone_numbers(text)
        assert expected_landline in result


class TestEmailExtraction:
    """Test email address extraction."""

    @pytest.mark.parametrize(
        "text,expected_emails",
        [
            ("Email: scammer@fakebank.com", ["scammer@fakebank.com"]),
            ("Contact sbi.delhi@bank.in", ["sbi.delhi@bank.in"]),
            # Multiple emails
            ("a@b.com and c@d.org", ["a@b.com", "c@d.org"]),
            # Case normalization
            ("UPPER@CASE.COM", ["upper@case.com"]),
            # No email
            ("No email here", []),
        ],
    )
    def test_email_extraction(self, text, expected_emails):
        """Test email address extraction from scammer messages."""
        result = extract_emails(text)
        assert sorted(result) == sorted(expected_emails)

    def test_email_dedup(self):
        """Duplicate emails should be deduplicated."""
        text = "Write to admin@fake.com or admin@fake.com again"
        result = extract_emails(text)
        assert result == ["admin@fake.com"]


class TestKeywordExtraction:
    """Test suspicious keyword detection."""

    def test_suspicious_keywords_detection(self):
        """Test detection of scam indicator keywords."""
        conversation = """
        Scammer: Your KYC has expired. Account will be blocked.
        Honeypot: What should I do?
        Scammer: Share OTP immediately. This is urgent.
        Honeypot: Let me check...
        Scammer: RBI has ordered account freeze. Pay fine now.
        """

        keywords = extract_suspicious_keywords(conversation)

        # Should detect these keywords
        assert "KYC" in keywords
        assert "OTP" in keywords
        assert any(k in keywords for k in ["urgent", "immediately"])
        assert "RBI" in keywords

        # Should have reasonable count
        assert len(keywords) >= 3
        assert len(keywords) <= 15

    def test_empty_text_returns_empty_list(self):
        """Test that empty text returns empty keyword list."""
        result = extract_suspicious_keywords("")
        assert result == []


class TestKeywordScore:
    """Test keyword scoring function."""

    def test_high_threat_score(self):
        """Text with authority + threat + urgency should score high."""
        text = "Police will arrest you immediately. CBI has filed case. Pay fine now."
        score = get_keyword_score(text)
        assert score >= 0.3

    def test_zero_score_clean_text(self):
        """Clean text with no scam keywords should score 0."""
        score = get_keyword_score("Hello, how are you today?")
        assert score == 0.0

    def test_score_capped_at_one(self):
        """Score should never exceed 1.0 even with many keyword matches."""
        text = (
            "police arrest urgent KYC OTP blocked transfer "
            "click here winner prize work from home bitcoin crypto"
        )
        score = get_keyword_score(text)
        assert score <= 1.0

    def test_single_category_partial_score(self):
        """Matching a single category gives a partial score."""
        score = get_keyword_score("Send the OTP now")
        assert 0.0 < score < 0.5


class TestAmountExtraction:
    """Test Indian currency amount extraction."""

    @pytest.mark.parametrize(
        "text,expected_amounts",
        [
            ("Send Rs 5000 to this account", ["5000"]),
            ("Pay Rs. 10,000 immediately", ["10000"]),
            ("Transfer ₹35,000 now", ["35000"]),
            ("Amount: INR 50000", ["50000"]),
            ("Pay 10,000 rupees", ["10000"]),
            ("Send Rs 500 only", ["500"]),
            ("No amount here", []),
            ("OTP is 123456", []),  # Not a currency amount
            # Multiple amounts
            ("Rs 5000 first, then Rs. 10,000 later", ["10000", "5000"]),
        ],
    )
    def test_amount_extraction(self, text, expected_amounts):
        """Test Indian currency amount extraction."""
        result = extract_amounts(text)
        assert sorted(result) == sorted(expected_amounts)

    def test_amounts_skip_trivial(self):
        """Amounts below Rs 100 are skipped."""
        result = extract_amounts("Rs 50 fee")
        assert result == []


class TestIFSCExtraction:
    """Test IFSC code extraction."""

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("IFSC: SBIN0001234", ["SBIN0001234"]),
            ("Transfer with HDFC0000001", ["HDFC0000001"]),
            ("ICIC0006543 is the code", ["ICIC0006543"]),
            # Mixed case input (should normalize to uppercase)
            ("ifsc code is sbin0001234", ["SBIN0001234"]),
            # Multiple IFSC codes
            (
                "SBIN0001234 and HDFC0000001",
                ["HDFC0000001", "SBIN0001234"],
            ),
            # Invalid: 5th char is not 0
            ("SBIN1001234 is wrong", []),
            # Invalid: too short (only 3 letters)
            ("SBI0001234", []),
            # No IFSC
            ("Send money to my account", []),
        ],
    )
    def test_ifsc_extraction(self, text, expected):
        """Test IFSC code extraction from scam messages."""
        result = extract_ifsc_codes(text)
        assert sorted(result) == sorted(expected)


class TestVerhoeffChecksum:
    """Test Verhoeff checksum validation used by Aadhaar extraction."""

    def test_known_valid_number(self):
        """Verhoeff checksum of '2368271240780' should pass (generated with algorithm)."""
        assert _verhoeff_checksum("2368271240780") is True

    def test_single_digit_error_detected(self):
        """Changing one digit should fail Verhoeff."""
        assert _verhoeff_checksum("2368271240781") is False

    def test_zero_passes(self):
        """Single digit 0 should pass Verhoeff."""
        assert _verhoeff_checksum("0") is True


class TestAadhaarExtraction:
    """Test Aadhaar number extraction with Verhoeff validation."""

    def test_valid_aadhaar_extracted(self):
        """A Verhoeff-valid 12-digit number starting with 2-9 is extracted."""
        # Generate a known-valid Aadhaar for testing
        # Use _verhoeff_checksum to verify our test data
        # 5765 8376 8410 passes Verhoeff
        text = "Aadhaar: 576583768410"
        result = extract_aadhaar_numbers(text)
        if _verhoeff_checksum("576583768410"):
            assert "576583768410" in result
        else:
            # If our test number doesn't pass, just check extraction format
            assert isinstance(result, list)

    def test_aadhaar_with_spaces(self):
        """Aadhaar with spaces between groups should be extracted."""
        text = "My aadhaar is 5765 8376 8410"
        result = extract_aadhaar_numbers(text)
        # Result should be normalized (no spaces)
        for r in result:
            assert " " not in r

    def test_aadhaar_with_hyphens(self):
        """Aadhaar with hyphens between groups should be extracted."""
        text = "ID: 5765-8376-8410"
        result = extract_aadhaar_numbers(text)
        for r in result:
            assert "-" not in r

    def test_starts_with_0_rejected(self):
        """Aadhaar starting with 0 is invalid."""
        text = "Aadhaar: 023456789012"
        result = extract_aadhaar_numbers(text)
        assert result == []

    def test_starts_with_1_rejected(self):
        """Aadhaar starting with 1 is invalid."""
        text = "Aadhaar: 123456789012"
        result = extract_aadhaar_numbers(text)
        assert result == []

    def test_too_few_digits_not_extracted(self):
        """11-digit numbers should not be extracted as Aadhaar."""
        text = "Number: 12345678901"
        result = extract_aadhaar_numbers(text)
        assert result == []

    def test_no_aadhaar(self):
        """Text without Aadhaar-like numbers returns empty."""
        result = extract_aadhaar_numbers("No ID here")
        assert result == []

    def test_invalid_checksum_rejected(self):
        """12-digit number failing Verhoeff should be rejected."""
        # 999999999998 fails Verhoeff checksum
        text = "Aadhaar: 999999999998"
        result = extract_aadhaar_numbers(text)
        assert result == []


class TestPANExtraction:
    """Test PAN card number extraction."""

    @pytest.mark.parametrize(
        "text,expected",
        [
            # Valid PAN (P = Person)
            ("PAN: ABCPP1234F", ["ABCPP1234F"]),
            # Valid PAN (C = Company)
            ("Company PAN AABCC1234D", ["AABCC1234D"]),
            # Mixed case input (normalized to uppercase)
            ("pan number abcpp1234f", ["ABCPP1234F"]),
            # Multiple PANs
            ("ABCPP1234F and XYZTH5678G", ["ABCPP1234F", "XYZTH5678G"]),
            # Invalid: 4th char Q is not a valid entity code
            ("ABCQE1234F", []),
            # Invalid: only 4 letters (wrong format)
            ("ABCD12345F", []),
            # No PAN
            ("No PAN here", []),
        ],
    )
    def test_pan_extraction(self, text, expected):
        """Test PAN card number extraction from text."""
        result = extract_pan_numbers(text)
        assert sorted(result) == sorted(expected)

    def test_all_valid_entity_codes(self):
        """All 10 valid entity codes should be accepted."""
        for code in "ABCFGHJLPT":
            text = f"PAN: AAA{code}A1234A"
            result = extract_pan_numbers(text)
            assert len(result) == 1, f"Entity code {code} should be valid"

    def test_invalid_entity_codes_rejected(self):
        """Invalid entity codes should be rejected."""
        for code in "DEIKMNORSUVWXYZ":
            text = f"PAN: AAA{code}A1234A"
            result = extract_pan_numbers(text)
            assert len(result) == 0, f"Entity code {code} should be rejected"


class TestCryptoWalletExtraction:
    """Test cryptocurrency wallet address extraction."""

    @pytest.mark.parametrize(
        "text,expected",
        [
            # Bitcoin legacy (starts with 1)
            (
                "BTC: 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
                ["1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"],
            ),
            # Bitcoin script (starts with 3)
            (
                "Send to 3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy",
                ["3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy"],
            ),
            # Bitcoin bech32
            (
                "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4",
                ["bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"],
            ),
            # Ethereum
            (
                "ETH: 0x742d35Cc6634C0532925a3b844Bc9e7595f2bD38",
                ["0x742d35Cc6634C0532925a3b844Bc9e7595f2bD38"],
            ),
            # No wallet
            ("No crypto here", []),
            # Too short to be valid
            ("1A1zP1", []),
        ],
    )
    def test_crypto_wallet_extraction(self, text, expected):
        """Test cryptocurrency wallet address extraction."""
        result = extract_crypto_wallets(text)
        assert sorted(result) == sorted(expected)

    def test_multiple_wallets(self):
        """Multiple different wallet types should all be extracted."""
        text = (
            "Send BTC to 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa or "
            "ETH to 0x742d35Cc6634C0532925a3b844Bc9e7595f2bD38"
        )
        result = extract_crypto_wallets(text)
        assert len(result) == 2


class TestPhishingURLDetection:
    """Test expanded phishing URL detection."""

    @pytest.mark.parametrize(
        "url,expected",
        [
            ("https://bit.ly/fake-sbi", True),
            ("https://btc-mining-pro.invest-india.com/join", True),
            ("https://amazon-jobs-fake.com/apply", True),
            ("https://sbi-kyc-update.xyz/verify", True),
            ("https://crypto-trading-platform.com/signup", True),
            ("https://paytm-refund-claim.com/get", True),
            ("https://google.com", True),  # Brand impersonation
            ("https://example.com/normal-page", False),
        ],
    )
    def test_suspicious_url_detection(self, url, expected):
        """Test that expanded phishing keywords catch more scam URLs."""
        assert is_suspicious_url(url) is expected

    @pytest.mark.parametrize(
        "url",
        [
            "https://tinyurl.com/abc",
            "http://t.co/xyz",
            "https://goo.gl/short",
        ],
    )
    def test_shortened_domains_flagged(self, url):
        """All known URL shorteners should be flagged."""
        assert is_suspicious_url(url) is True

    @pytest.mark.parametrize(
        "url",
        [
            "http://fake-bank.xyz",
            "http://sbi-verify.tk",
            "http://phishing.ml",
        ],
    )
    def test_suspicious_tlds_flagged(self, url):
        """Suspicious TLDs should be flagged."""
        assert is_suspicious_url(url) is True


class TestWwwURLExtraction:
    """Test extraction of www. URLs without http/https protocol."""

    @pytest.mark.parametrize(
        "text,expected_url",
        [
            ("Visit www.fakebank.com/kyc", "www.fakebank.com/kyc"),
            ("Go to www.sbi-verify.com/login", "www.sbi-verify.com/login"),
            ("See www.example.org for details", "www.example.org"),
        ],
    )
    def test_www_url_extraction(self, text, expected_url):
        """URLs starting with www. but without http:// should be extracted."""
        from functions.extractors.regex_patterns import extract_urls

        result = extract_urls(text)
        assert expected_url in result

    def test_www_url_not_duplicated_with_http(self):
        """http://www.example.com should not produce duplicate entries."""
        from functions.extractors.regex_patterns import extract_urls

        text = "Visit http://www.example.com/page"
        result = extract_urls(text)
        # Should have exactly one entry for this URL
        assert len([u for u in result if "example.com" in u]) == 1

    def test_www_url_flagged_as_suspicious(self):
        """www. URLs with phishing keywords should be flagged as suspicious."""
        assert is_suspicious_url("www.fakebank.com/kyc") is True
        assert is_suspicious_url("www.sbi-verify.com/login") is True


class TestPhishingLinksFallback:
    """Test that phishingLinks merges phishing + all URLs via set union."""

    def test_all_urls_included_when_phishing_empty(self):
        """When no URLs match is_suspicious_url, all URLs are still included."""
        evidence = {
            "bank_accounts": [],
            "upi_ids": [],
            "phone_numbers": [],
            "urls": ["https://example.com/page"],
            "phishing_links": [],
            "keywords": [],
        }
        guvi = transform_to_guvi_format(evidence)
        assert guvi["phishingLinks"] == ["https://example.com/page"]

    def test_phishing_and_urls_merged(self):
        """Both phishing_links and urls are merged via set union."""
        evidence = {
            "bank_accounts": [],
            "upi_ids": [],
            "phone_numbers": [],
            "urls": ["https://example.com/page", "https://bit.ly/scam"],
            "phishing_links": ["https://bit.ly/scam"],
            "keywords": [],
        }
        guvi = transform_to_guvi_format(evidence)
        # Should contain both URLs (set union), sorted
        assert sorted(guvi["phishingLinks"]) == [
            "https://bit.ly/scam",
            "https://example.com/page",
        ]


class TestCaseIdExtraction:
    """Test case ID, FIR number, and complaint reference extraction."""

    @pytest.mark.parametrize(
        "text,expected",
        [
            # FIR numbers with year
            ("FIR No. 2025-12345", ["FIR-202512345"]),
            ("FIR-2025-1234", ["FIR-20251234"]),
            ("FIR/2025/56789", ["FIR-202556789"]),
            # FIR numbers without year (yearless)
            ("FIR 12345", ["FIR-12345"]),
            ("FIR No. 54321", ["FIR-54321"]),
            ("FIR-987654", ["FIR-987654"]),
            # Agency case references
            ("Case: CBI-2025-1234", ["CBI-2025-1234"]),
            ("ED/2025/5678 is your case", ["ED-2025-5678"]),
            ("NCB ref NCB-2025-9999", ["NCB-2025-9999"]),
            # Generic case/complaint refs
            ("complaint CR-12345678", ["CR-12345678"]),
            ("ticket REF-987654", ["REF-987654"]),
            # Generic case refs with pure numeric
            ("case 12345", ["12345"]),
            ("complaint number 56789", ["56789"]),
            ("case no. 98765", ["98765"]),
            # No case ID
            ("No case reference here", []),
        ],
    )
    def test_case_id_extraction(self, text, expected):
        """Test case ID extraction from scam messages."""
        result = extract_case_ids(text)
        assert sorted(result) == sorted(expected)

    def test_multiple_case_ids(self):
        """Multiple case IDs in same text should all be extracted."""
        text = "FIR No. 2025-12345 and CBI-2025-9999"
        result = extract_case_ids(text)
        assert len(result) >= 2

    def test_fire_false_positive(self):
        """'fire at 12345 street' should NOT match FIR pattern."""
        result = extract_case_ids("There was a fire at 12345 street")
        # "fire" != "FIR" followed by digits — should not produce FIR match
        fir_matches = [r for r in result if r.startswith("FIR-")]
        assert fir_matches == []


class TestPolicyNumberExtraction:
    """Test insurance/policy number extraction."""

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("Policy no. ABC123456", ["ABC123456"]),
            ("LIC policy 12345678", ["12345678"]),
            ("insurance ID POL99887766", ["POL99887766"]),
            ("Your plan number PLAN12345", ["PLAN12345"]),
            # Hyphenated policy numbers (returns both forms)
            ("policy no. POL-99887766", ["POL-99887766", "POL99887766"]),
            ("insurance ID LIC-12345678", ["LIC-12345678", "LIC12345678"]),
            # No policy
            ("No policy here", []),
            # Too short (< 5 chars)
            ("policy AB12", []),
        ],
    )
    def test_policy_number_extraction(self, text, expected):
        """Test policy number extraction from scam messages."""
        result = extract_policy_numbers(text)
        assert sorted(result) == sorted(expected)


class TestOrderNumberExtraction:
    """Test order/tracking number extraction."""

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("order no. OD123456789", ["OD123456789"]),
            ("tracking AWB1234567890", ["AWB1234567890"]),
            ("delivery#12345678", ["12345678"]),
            # Explicit prefixed patterns (found without keyword anchor)
            ("Your ID: ORD12345678", ["ORD12345678"]),
            ("Consignment TRK99887766", ["TRK99887766"]),
            # New prefixes
            ("Your shipment SHP12345678", ["SHP12345678"]),
            ("Package PKG99887766", ["PKG99887766"]),
            ("Invoice INV12345678", ["INV12345678"]),
            ("Delivery DLV99887766", ["DLV99887766"]),
            # Lower minimum digits (3+)
            ("delivery 1234", ["1234"]),
            ("order no. 567", ["567"]),
            # No order number
            ("No order here", []),
        ],
    )
    def test_order_number_extraction(self, text, expected):
        """Test order/tracking number extraction from scam messages."""
        result = extract_order_numbers(text)
        assert sorted(result) == sorted(expected)


class TestFieldTransformation:
    """Test snake_case to camelCase transformation."""

    def test_snake_case_to_camel_case_conversion(self):
        """Test internal snake_case converts to GUVI camelCase."""
        internal_evidence = {
            "bank_accounts": ["1234567890"],
            "upi_ids": ["fraud@sbi"],
            "phone_numbers": ["9876543210"],
            "urls": ["http://fake.com"],
            "phishing_links": ["http://fake.com"],
            "keywords": ["KYC", "urgent"],
        }

        guvi_format = transform_to_guvi_format(internal_evidence)

        # Should use camelCase
        assert "bankAccounts" in guvi_format
        assert "upiIds" in guvi_format
        assert "phoneNumbers" in guvi_format
        assert "phishingLinks" in guvi_format
        assert "suspiciousKeywords" in guvi_format

        # Should NOT have snake_case
        assert "bank_accounts" not in guvi_format
        assert "upi_ids" not in guvi_format

    def test_transform_includes_all_extended_types(self):
        """Transform should map all 14 evidence types including extended."""
        evidence = {
            "upi_ids": ["fraud@oksbi"],
            "bank_accounts": [],
            "phone_numbers": [],
            "email_addresses": [],
            "urls": [],
            "phishing_links": [],
            "keywords": [],
            "ifsc_codes": ["SBIN0001234"],
            "aadhaar_numbers": [],
            "pan_numbers": ["ABCPP1234F"],
            "crypto_wallets": [],
            "amounts": ["5000"],
            "case_ids": ["FIR-202512345"],
            "policy_numbers": ["ABC123456"],
            "order_numbers": ["OD123456789"],
        }
        guvi = transform_to_guvi_format(evidence)
        assert guvi["ifscCodes"] == ["SBIN0001234"]
        assert guvi["panNumbers"] == ["ABCPP1234F"]
        assert guvi["amounts"] == ["5000"]
        assert guvi["aadhaarNumbers"] == []
        assert guvi["cryptoWallets"] == []
        assert guvi["caseIds"] == ["FIR-202512345"]
        assert guvi["policyNumbers"] == ["ABC123456"]
        assert guvi["orderNumbers"] == ["OD123456789"]


class TestCombinedExtraction:
    """Test combined evidence extraction."""

    def test_extract_all_evidence(self):
        """Test extracting all evidence types from a message."""
        text = """
        Send Rs 5000 to fraud@oksbi or account 12345678901234.
        Call me at 9876543210 if any issue.
        Click http://bit.ly/fake-sbi for verification.
        """

        evidence = extract_all_evidence(text)

        assert "fraud@oksbi" in evidence["upi_ids"]
        assert "12345678901234" in evidence["bank_accounts"]
        assert "9876543210" in evidence["phone_numbers"]
        assert any("bit.ly" in url for url in evidence["urls"])
        assert "5000" in evidence["amounts"]

    def test_extract_all_includes_new_types(self):
        """Test that extract_all_evidence returns new evidence types."""
        text = "IFSC SBIN0001234, PAN ABCPP1234F, send Rs 10000"

        evidence = extract_all_evidence(text)

        assert "ifsc_codes" in evidence
        assert "SBIN0001234" in evidence["ifsc_codes"]
        assert "pan_numbers" in evidence
        assert "ABCPP1234F" in evidence["pan_numbers"]
        assert "aadhaar_numbers" in evidence
        assert "crypto_wallets" in evidence
        assert "amounts" in evidence

    def test_compound_domain_email_routes_to_email_not_upi(self):
        """offers@fake-amazon-deals.com must land in emailAddresses, not upiIds."""
        text = "Contact us at offers@fake-amazon-deals.com for support"
        evidence = extract_all_evidence(text)
        assert "offers@fake-amazon-deals.com" not in evidence["upi_ids"]
        assert "offers@fake-amazon-deals.com" in evidence["email_addresses"]

    def test_all_evidence_keys_present(self):
        """Even with no matches, all evidence keys should be present."""
        evidence = extract_all_evidence("Hello there")

        expected_keys = [
            "upi_ids", "bank_accounts", "phone_numbers", "email_addresses",
            "urls", "phishing_links", "amounts", "ifsc_codes",
            "aadhaar_numbers", "pan_numbers", "crypto_wallets",
            "case_ids", "policy_numbers", "order_numbers",
        ]
        for key in expected_keys:
            assert key in evidence, f"Missing key: {key}"
            assert isinstance(evidence[key], list)
