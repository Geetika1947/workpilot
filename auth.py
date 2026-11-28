# ==============================================================================
# File: auth.py
# Project: WorkPilot (AI Work Planner)
# Purpose:
#     Authentication and request verification module for Phase 1 ("Login first").
#     Supports three clean authentication paths:
#       1. Firebase Auth Google sign-in ID tokens verified cryptographically on
#          every /api/... call via google.oauth2.id_token.verify_firebase_token.
#       2. Fallback "Local profile" signed HMAC-SHA256 session tokens when
#          Firebase config is missing or Google sign-in fails.
#       3. Read-only "Try demo" mode ('Bearer demo') isolated to data/demo/ so
#          demo exploration never writes to any real user's storage.
#
# Security Invariants:
#     - Tokens and secrets are strictly redacted in logs/gemini_calls.jsonl.
#     - Every protected /api/... endpoint depends on get_current_user().
# ==============================================================================

from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import time
from typing import Any

from fastapi import Header, HTTPException
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

import config
from gemini_client import logged_call
from models import AuthProvider, UserProfile
import storage

LOCAL_TOKEN_PREFIX: str = "local."
DEMO_TOKEN_VALUE: str = "demo"


@dataclass(frozen=True)
class AuthContext:
    """Verified identity context injected into authenticated FastAPI routes.

    Attributes:
        uid: Stable user identifier ('demo', 'local-...', or Firebase UID).
        display_name: User display name from token or profile.
        email: User email address.
        photo_url: Optional profile avatar URL.
        auth_provider: One of 'google', 'local', or 'demo'.
        is_demo: True when running in read-only demo mode.
    """

    uid: str
    display_name: str
    email: str
    photo_url: str
    auth_provider: AuthProvider
    is_demo: bool


@logged_call()
def _b64url_encode(raw: bytes) -> str:
    """Encode bytes using URL-safe Base64 without padding.

    Args:
        raw: Input byte sequence.

    Returns:
        URL-safe Base64 string.
    """
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


@logged_call(redact_args=frozenset({"encoded"}), redact_output=True)
def _b64url_decode(encoded: str) -> bytes:
    """Decode an unpadded URL-safe Base64 string into bytes.

    Args:
        encoded: URL-safe Base64 string.

    Returns:
        Decoded raw bytes.
    """
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding)


@logged_call(redact_args=frozenset({"payload_b64"}), redact_output=True)
def _sign_local_payload(payload_b64: str) -> str:
    """Compute an HMAC-SHA256 signature for a local session token payload.

    Args:
        payload_b64: Base64url-encoded JSON payload.

    Returns:
        Base64url-encoded HMAC digest.
    """
    secret = config.get_session_secret().encode("utf-8")
    digest = hmac.new(secret, payload_b64.encode("ascii"), hashlib.sha256).digest()
    return _b64url_encode(digest)


@logged_call(redact_output=True)
def create_local_session_token(display_name: str, email: str) -> tuple[str, UserProfile]:
    """Create a deterministic local UID, persist initial profile, and sign token.

    Args:
        display_name: Name entered in the Local Profile fallback form.
        email: Email entered in the Local Profile fallback form.

    Returns:
        Tuple of (signed_token_string, UserProfile).
    """
    clean_email = email.strip().lower()
    clean_name = display_name.strip()
    uid_hash = hashlib.sha256(clean_email.encode("utf-8")).hexdigest()[:12]
    uid = f"local-{uid_hash}"

    existing = storage.get_profile(uid)
    if existing is None:
        profile = UserProfile(
            uid=uid,
            display_name=clean_name,
            email=clean_email,
            photo_url="",
            auth_provider="local",
            email_readonly=False,
        )
        storage.save_profile(uid, profile)
        storage.ensure_user_initialized(uid)
    else:
        profile = existing.model_copy(update={"display_name": clean_name or existing.display_name})
        storage.save_profile(uid, profile)

    payload: dict[str, Any] = {
        "uid": uid,
        "name": profile.display_name,
        "email": profile.email,
        "iat": int(time.time()),
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = _sign_local_payload(payload_b64)
    token = f"{LOCAL_TOKEN_PREFIX}{payload_b64}.{signature}"
    return token, profile


@logged_call(redact_args=frozenset({"token"}))
def verify_local_session_token(token: str) -> AuthContext:
    """Verify an HMAC-signed local profile token and return AuthContext.

    Args:
        token: Token string beginning with 'local.'.

    Returns:
        Verified AuthContext for the local user.

    Raises:
        HTTPException: 401 if token format or HMAC signature is invalid.
    """
    body = token[len(LOCAL_TOKEN_PREFIX) :]
    if "." not in body:
        raise HTTPException(status_code=401, detail="Malformed local session token.")
    payload_b64, provided_sig = body.split(".", 1)
    expected_sig = _sign_local_payload(payload_b64)
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise HTTPException(status_code=401, detail="Invalid or expired local session. Please sign in again.")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Corrupt local session token.") from exc

    uid = str(payload.get("uid") or "").strip()
    if not uid.startswith("local-"):
        raise HTTPException(status_code=401, detail="Invalid local user identifier.")

    profile = storage.get_profile(uid)
    display_name = profile.display_name if profile else str(payload.get("name") or "WorkPilot User")
    email = profile.email if profile else str(payload.get("email") or "")
    photo_url = profile.photo_url if profile else ""
    storage.ensure_user_initialized(uid)
    return AuthContext(
        uid=uid,
        display_name=display_name,
        email=email,
        photo_url=photo_url,
        auth_provider="local",
        is_demo=False,
    )


@logged_call(redact_args=frozenset({"token"}))
def verify_firebase_id_token(token: str) -> AuthContext:
    """Verify a Firebase Auth Google ID token using google-auth public certs.

    Args:
        token: JWT ID token returned by Firebase Auth in the browser.

    Returns:
        Verified AuthContext populated from Firebase claims and persisted profile.

    Raises:
        HTTPException: 401 when Firebase project ID is unconfigured or token fails.
    """
    project_id = config.get_env_var("FIREBASE_PROJECT_ID", is_secret=False)
    if not project_id:
        raise HTTPException(
            status_code=401,
            detail="Firebase Auth is not configured on this server. Use Local profile or Try demo.",
        )
    try:
        claims = id_token.verify_firebase_token(
            token,
            google_requests.Request(),
            audience=project_id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=401,
            detail=f"Firebase ID token verification failed: {type(exc).__name__}",
        ) from exc

    uid = str(claims.get("user_id") or claims.get("sub") or "").strip()
    if not uid:
        raise HTTPException(status_code=401, detail="Firebase token missing user_id claim.")

    email = str(claims.get("email") or "").strip()
    name = str(claims.get("name") or email.split("@")[0] or "WorkPilot User").strip()
    picture = str(claims.get("picture") or "").strip()

    existing = storage.get_profile(uid)
    if existing is None:
        profile = UserProfile(
            uid=uid,
            display_name=name,
            email=email,
            photo_url=picture,
            auth_provider="google",
            email_readonly=True,
        )
        storage.save_profile(uid, profile)
        storage.ensure_user_initialized(uid)
    else:
        profile = existing
        if email and existing.email != email:
            profile = existing.model_copy(update={"email": email, "email_readonly": True})
            storage.save_profile(uid, profile)

    return AuthContext(
        uid=uid,
        display_name=profile.display_name,
        email=profile.email,
        photo_url=profile.photo_url,
        auth_provider="google",
        is_demo=False,
    )


@logged_call(redact_args=frozenset({"authorization"}))
def get_current_user(authorization: str | None = Header(default=None)) -> AuthContext:
    """FastAPI dependency enforcing authentication on every /api/... route.

    Accepts:
      - 'Authorization: Bearer demo' -> isolated demo context (data/demo/)
      - 'Authorization: Bearer local.<payload>.<sig>' -> local fallback user
      - 'Authorization: Bearer <firebase_jwt>' -> verified Firebase Google user

    Args:
        authorization: Raw Authorization HTTP header value.

    Returns:
        Verified AuthContext for the active request.

    Raises:
        HTTPException: 401 when missing or invalid credentials are supplied.
    """
    if not authorization or not authorization.strip().lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentication required.")

    token = authorization.strip()[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Empty bearer token.")

    if token == DEMO_TOKEN_VALUE:
        demo_profile = storage.get_profile("demo")
        return AuthContext(
            uid="demo",
            display_name=demo_profile.display_name if demo_profile else "Demo Workspace",
            email=demo_profile.email if demo_profile else "demo@workpilot.local",
            photo_url=demo_profile.photo_url if demo_profile else "",
            auth_provider="demo",
            is_demo=True,
        )

    if token.startswith(LOCAL_TOKEN_PREFIX):
        return verify_local_session_token(token)

    return verify_firebase_id_token(token)
