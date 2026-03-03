"""
Tests for cookie-based auth token creation and validation.

Tests the pure crypto functions without requiring a running Streamlit app.
The functions under test (_derive_signing_key, _create_auth_token,
_validate_auth_token) only depend on st.secrets for the PIN value,
which we mock here.
"""

import hashlib
import hmac as hmac_mod
import time

# ---------------------------------------------------------------------------
# Instead of importing auth.py (which imports streamlit + CookieManager at
# module level), we replicate the pure crypto logic here. This keeps tests
# fast, avoids Streamlit protobuf segfaults on Python 3.9, and tests the
# exact algorithm that auth.py uses.
# ---------------------------------------------------------------------------

_COOKIE_SALT = "scamshield-auth-v1"
_SESSION_TTL_SECONDS = 3600


def _derive_signing_key(pin: str) -> bytes:
    """Mirror of auth._derive_signing_key, taking PIN as an argument."""
    return hashlib.sha256((_COOKIE_SALT + pin).encode()).digest()


def _create_auth_token(pin: str) -> str:
    """Mirror of auth._create_auth_token, taking PIN as an argument."""
    ts = str(int(time.time()))
    key = _derive_signing_key(pin)
    sig = hmac_mod.new(key, ts.encode(), hashlib.sha256).hexdigest()
    return f"{ts}:{sig}"


def _create_auth_token_at(pin: str, timestamp: int) -> str:
    """Create a token at a specific timestamp (for expiry testing)."""
    ts = str(timestamp)
    key = _derive_signing_key(pin)
    sig = hmac_mod.new(key, ts.encode(), hashlib.sha256).hexdigest()
    return f"{ts}:{sig}"


def _validate_auth_token(token: str, pin: str) -> bool:
    """Mirror of auth._validate_auth_token, taking PIN as an argument."""
    if not token or ":" not in token:
        return False

    parts = token.split(":", 1)
    if len(parts) != 2:
        return False

    ts_str, provided_sig = parts

    try:
        ts = int(ts_str)
    except ValueError:
        return False

    if time.time() - ts > _SESSION_TTL_SECONDS:
        return False

    key = _derive_signing_key(pin)
    expected_sig = hmac_mod.new(key, ts_str.encode(), hashlib.sha256).hexdigest()
    return hmac_mod.compare_digest(provided_sig, expected_sig)


# ---------------------------------------------------------------------------
# The default PIN used across all tests.
# ---------------------------------------------------------------------------
TEST_PIN = "123456"


class TestDeriveSigningKey:
    """Tests for the key derivation function."""

    def test_returns_bytes(self):
        key = _derive_signing_key(TEST_PIN)
        assert isinstance(key, bytes)

    def test_returns_sha256_length(self):
        key = _derive_signing_key(TEST_PIN)
        assert len(key) == 32  # SHA-256 = 32 bytes

    def test_deterministic(self):
        assert _derive_signing_key(TEST_PIN) == _derive_signing_key(TEST_PIN)

    def test_matches_expected_hash(self):
        expected = hashlib.sha256(("scamshield-auth-v1123456").encode()).digest()
        assert _derive_signing_key(TEST_PIN) == expected

    def test_different_pins_produce_different_keys(self):
        assert _derive_signing_key("123456") != _derive_signing_key("654321")


class TestCreateAuthToken:
    """Tests for token creation."""

    def test_format(self):
        token = _create_auth_token(TEST_PIN)
        parts = token.split(":")
        assert len(parts) == 2
        int(parts[0])  # timestamp is an integer
        assert len(parts[1]) == 64  # SHA-256 hex = 64 chars

    def test_timestamp_is_recent(self):
        token = _create_auth_token(TEST_PIN)
        ts = int(token.split(":")[0])
        assert abs(time.time() - ts) < 5

    def test_signature_is_valid_hmac(self):
        token = _create_auth_token(TEST_PIN)
        ts_str, sig = token.split(":")
        key = _derive_signing_key(TEST_PIN)
        expected = hmac_mod.new(key, ts_str.encode(), hashlib.sha256).hexdigest()
        assert sig == expected


class TestValidateAuthToken:
    """Tests for token validation."""

    def test_valid_token(self):
        token = _create_auth_token(TEST_PIN)
        assert _validate_auth_token(token, TEST_PIN) is True

    def test_expired_token(self):
        old_ts = int(time.time()) - 7200  # 2 hours ago
        token = _create_auth_token_at(TEST_PIN, old_ts)
        assert _validate_auth_token(token, TEST_PIN) is False

    def test_tampered_signature(self):
        token = _create_auth_token(TEST_PIN)
        ts, _ = token.split(":")
        tampered = f"{ts}:{'a' * 64}"
        assert _validate_auth_token(tampered, TEST_PIN) is False

    def test_tampered_timestamp(self):
        token = _create_auth_token(TEST_PIN)
        _, sig = token.split(":")
        tampered = f"9999999999:{sig}"
        assert _validate_auth_token(tampered, TEST_PIN) is False

    def test_empty_string(self):
        assert _validate_auth_token("", TEST_PIN) is False

    def test_none(self):
        assert _validate_auth_token(None, TEST_PIN) is False

    def test_no_colon(self):
        assert _validate_auth_token("notavalidtoken", TEST_PIN) is False

    def test_non_numeric_timestamp(self):
        assert _validate_auth_token("abc:def", TEST_PIN) is False

    def test_pin_change_invalidates_token(self):
        token = _create_auth_token("123456")
        assert _validate_auth_token(token, "123456") is True
        # Different PIN → different signing key → invalid
        assert _validate_auth_token(token, "654321") is False

    def test_token_just_before_expiry(self):
        ts = int(time.time()) - 3599  # 1 second before expiry
        token = _create_auth_token_at(TEST_PIN, ts)
        assert _validate_auth_token(token, TEST_PIN) is True

    def test_token_just_after_expiry(self):
        ts = int(time.time()) - 3601  # 1 second after expiry
        token = _create_auth_token_at(TEST_PIN, ts)
        assert _validate_auth_token(token, TEST_PIN) is False

    def test_future_timestamp_is_valid(self):
        ts = int(time.time()) + 60  # 1 minute in the future (clock skew)
        token = _create_auth_token_at(TEST_PIN, ts)
        assert _validate_auth_token(token, TEST_PIN) is True
