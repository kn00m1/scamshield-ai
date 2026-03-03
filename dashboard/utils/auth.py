"""
Authentication gate for ScamShield AI Dashboard.

Uses a 6-digit PIN with Firestore-backed lockout (5 failures → 15-min cooldown)
and constant-time comparison to prevent timing attacks. Successful authentication
sets an HMAC-signed browser cookie for 1-hour persistent sessions.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

import streamlit as st
from extra_streamlit_components import CookieManager

if TYPE_CHECKING:
    from google.cloud.firestore_v1 import DocumentReference

_MAX_ATTEMPTS = 5
_LOCKOUT_MINUTES = 15
_LOCKOUT_COLLECTION = "auth_lockouts"
_LOCKOUT_DOC = "global_lockout"

_COOKIE_NAME = "scamshield_auth"
_COOKIE_SALT = "scamshield-auth-v1"
_SESSION_TTL_SECONDS = 3600  # 1 hour


_HIDE_SIDEBAR_CSS = """
<style>
    [data-testid="stSidebar"] { display: none; }
    [data-testid="stSidebarCollapsedControl"] { display: none; }
</style>
"""

# Sidebar page order (nth-child, 1-indexed):
#   1=App, 2=Testing, 3=Live Sessions, 4=Evidence, 5=Analytics,
#   6=Intelligence, 7=Persona Analytics, 8=Campaigns, 9=Engagement
# Items 7-9 are "Coming Soon" — mute them with reduced opacity + italic.
# UPDATE these indices if pages are added/removed/reordered.
_COMING_SOON_CSS = """
<style>
    [data-testid="stSidebarNav"] ul li:nth-child(n+7):nth-child(-n+9) a {
        opacity: 0.45;
        font-style: italic;
    }
</style>
"""


def _get_cookie_manager() -> CookieManager:
    """Return a CookieManager instance (one per Streamlit app)."""
    return CookieManager(key="scamshield_cookie_mgr")


def _derive_signing_key() -> bytes:
    """Derive a signing key from the dashboard PIN and a static salt.

    Returns:
        SHA-256 hash bytes used as the HMAC key.
    """
    pin = st.secrets.get("DASHBOARD_PIN", "")
    return hashlib.sha256((_COOKIE_SALT + pin).encode()).digest()


def _create_auth_token() -> str:
    """Create an HMAC-signed auth token with the current timestamp.

    Returns:
        Token string in the format "{timestamp}:{hmac_hex}".
    """
    ts = str(int(time.time()))
    key = _derive_signing_key()
    sig = hmac.new(key, ts.encode(), hashlib.sha256).hexdigest()
    return f"{ts}:{sig}"


def _validate_auth_token(token: str) -> bool:
    """Validate an auth token's signature and expiry.

    Args:
        token: Token string in "{timestamp}:{hmac_hex}" format.

    Returns:
        True if the token is valid and not expired.
    """
    if not token or ":" not in token:
        return False

    ts_str, provided_sig = token.split(":", 1)

    try:
        ts = int(ts_str)
    except ValueError:
        return False

    # Check expiry
    if time.time() - ts > _SESSION_TTL_SECONDS:
        return False

    # Verify signature with constant-time comparison
    key = _derive_signing_key()
    expected_sig = hmac.new(key, ts_str.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(provided_sig, expected_sig)


def _get_lockout_ref() -> "DocumentReference":
    """Return a Firestore document reference for the global lockout state."""
    from utils.firestore_client import get_firestore_client

    db = get_firestore_client()
    return db.collection(_LOCKOUT_COLLECTION).document(_LOCKOUT_DOC)


def _get_lockout_state() -> dict:
    """Read the current lockout state from Firestore.

    Returns:
        Dict with keys: failed_attempts (int), locked_until (datetime|None).
    """
    doc = _get_lockout_ref().get()
    if not doc.exists:
        return {"failed_attempts": 0, "locked_until": None}
    data = doc.to_dict()
    return {
        "failed_attempts": data.get("failed_attempts", 0),
        "locked_until": data.get("locked_until"),
    }


def _record_failed_attempt() -> int:
    """Increment failed attempts and set lockout if threshold reached."""
    from google.cloud.firestore_v1 import SERVER_TIMESTAMP

    ref = _get_lockout_ref()
    state = _get_lockout_state()
    new_count = state["failed_attempts"] + 1

    update = {
        "failed_attempts": new_count,
        "last_failed_at": SERVER_TIMESTAMP,
    }
    if new_count >= _MAX_ATTEMPTS:
        update["locked_until"] = datetime.now(timezone.utc) + timedelta(
            minutes=_LOCKOUT_MINUTES
        )

    ref.set(update, merge=True)
    return new_count


def _reset_lockout() -> None:
    """Clear lockout state after successful authentication."""
    _get_lockout_ref().set(
        {"failed_attempts": 0, "locked_until": None, "last_failed_at": None}
    )


def _is_locked_out() -> tuple[bool, int]:
    """Check if the dashboard is currently locked out.

    Returns:
        Tuple of (is_locked: bool, remaining_seconds: int).
    """
    state = _get_lockout_state()
    locked_until = state.get("locked_until")
    if locked_until is None:
        return False, 0

    # Firestore timestamps are timezone-aware
    if hasattr(locked_until, "tzinfo") and locked_until.tzinfo is None:
        locked_until = locked_until.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)
    if now < locked_until:
        remaining = int((locked_until - now).total_seconds())
        return True, remaining

    # Lockout expired — auto-reset
    _reset_lockout()
    return False, 0


def _validate_pin(entered_pin: str) -> bool:
    """Validate the entered PIN against the stored secret using constant-time comparison."""
    expected_pin = st.secrets.get("DASHBOARD_PIN", "")
    if not expected_pin:
        st.error("Dashboard PIN not configured. Contact the administrator.")
        return False
    return hmac.compare_digest(entered_pin.strip(), expected_pin.strip())


def _show_login_screen(cookie_mgr: CookieManager):
    """Display the PIN entry form with lockout handling.

    Args:
        cookie_mgr: Shared CookieManager instance (must be created once per render).
    """
    st.markdown(_HIDE_SIDEBAR_CSS, unsafe_allow_html=True)
    st.header("ScamShield AI Dashboard")
    st.markdown("Enter the dashboard PIN to continue.")

    # Check lockout before showing form
    is_locked, remaining = _is_locked_out()
    if is_locked:
        minutes = remaining // 60
        seconds = remaining % 60
        st.error(
            f"Too many failed attempts. Try again in {minutes}m {seconds}s."
        )
        st.stop()

    with st.form("pin_form"):
        pin_input = st.text_input(
            "PIN", type="password", max_chars=6, placeholder="6-digit PIN"
        )
        submitted = st.form_submit_button("Unlock")

    if submitted and pin_input:
        if _validate_pin(pin_input):
            _reset_lockout()
            st.session_state.authenticated = True
            # Set persistent auth cookie.
            # Note: HttpOnly is not available — extra-streamlit-components uses
            # JS to manage cookies, so it cannot set HttpOnly. Mitigated by not
            # passing untrusted HTML to unsafe_allow_html.
            token = _create_auth_token()
            cookie_mgr.set(
                _COOKIE_NAME,
                token,
                path="/",
                max_age=_SESSION_TTL_SECONDS,
                secure=True,
                same_site="lax",
            )
            st.rerun()
        else:
            new_count = _record_failed_attempt()
            remaining_attempts = _MAX_ATTEMPTS - new_count
            if remaining_attempts > 0:
                st.warning(
                    f"Incorrect PIN. {remaining_attempts} attempt(s) remaining."
                )
            else:
                st.error(
                    f"Too many failed attempts. Locked for {_LOCKOUT_MINUTES} minutes."
                )


def require_auth():
    """Gate that blocks all page content until the correct PIN is entered.

    Authentication check order:
    1. In-memory session_state (fastest, no I/O)
    2. HMAC-signed browser cookie (survives refreshes, 1-hour TTL)
    3. Fall through to PIN login screen

    CookieManager is created once per render and shared across all auth
    functions to avoid StreamlitDuplicateElementKey errors.
    """
    # Create CookieManager once — it registers a Streamlit component widget,
    # so multiple instantiations with the same key in one render cycle would
    # raise StreamlitDuplicateElementKey.
    cookie_mgr = _get_cookie_manager()

    # Fast path: already authenticated this session
    if st.session_state.get("authenticated", False):
        _render_authenticated_ui(cookie_mgr)
        return

    # Check persistent cookie
    token = cookie_mgr.get(_COOKIE_NAME)
    if token and _validate_auth_token(token):
        st.session_state.authenticated = True
        _render_authenticated_ui(cookie_mgr)
        return

    # Not authenticated — show login
    _show_login_screen(cookie_mgr)
    st.stop()


def _render_authenticated_ui(cookie_mgr: CookieManager):
    """Render the sidebar lock button and coming-soon CSS for authenticated users.

    Args:
        cookie_mgr: Shared CookieManager instance (must be created once per render).
    """
    st.markdown(_COMING_SOON_CSS, unsafe_allow_html=True)

    with st.sidebar:
        st.caption("Authenticated")
        if st.button("Lock", key="lock_sidebar"):
            st.session_state.authenticated = False
            # Clear the persistent cookie
            cookie_mgr.delete(_COOKIE_NAME)
            st.rerun()
