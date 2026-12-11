"""Passkey (fingerprint) sign-in for the remote listener: challenges and verification.

The ``webauthn`` library (requirements-gateway.txt) is imported only when used, so the app runs without it and the
desktop build does not bundle it. Nothing biometric reaches this machine: the phone sends a signature.
"""
from __future__ import annotations

import base64
import importlib.util
import json
import secrets
import threading
import time
from dataclasses import dataclass

CHALLENGE_SECONDS = 120.0
RATE_WINDOW_SECONDS = 60.0
RATE_PER_SOURCE = 10
RATE_NO_SOURCE = 300  # a proxy that sends no client address puts everyone in one bucket; do not let it starve the owner
MAX_PENDING = 10_000  # about 1 MB; large enough that a flood cannot push out a challenge someone is answering
RP_NAME = "Financial Insight"


class PasskeyError(ValueError):
    """The response from the phone did not verify."""


class TooManyRequests(Exception):
    """One source asked for too many challenges."""


def available() -> bool:
    return importlib.util.find_spec("webauthn") is not None


def normalise_rp_id(host: str) -> str:
    """The site name a passkey belongs to: the ``Host`` header, lower-cased, without its port."""
    return (host or "").strip().lower().split(":", 1)[0]


@dataclass(frozen=True)
class _Pending:
    purpose: str
    owner: int | None
    expires: float


class Challenges:
    """Single-use challenges held in memory; a restart simply drops them."""

    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._pending: dict[bytes, _Pending] = {}  # insertion order: oldest first
        self._issued: dict[str, list[float]] = {}

    def issue(self, purpose: str, owner: int | None, source: str) -> bytes:
        with self._lock:
            now = self._clock()
            self._issued = {s: kept for s, times in self._issued.items()
                            if (kept := [t for t in times if now - t < RATE_WINDOW_SECONDS])}
            times = self._issued.setdefault(source, [])
            if len(times) >= (RATE_PER_SOURCE if source else RATE_NO_SOURCE):
                raise TooManyRequests()
            times.append(now)
            # insertion order is expiry order, so the expired ones are at the front
            while self._pending and next(iter(self._pending.values())).expires <= now:
                del self._pending[next(iter(self._pending))]
            while len(self._pending) >= MAX_PENDING:
                del self._pending[next(iter(self._pending))]
            challenge = secrets.token_bytes(32)
            self._pending[challenge] = _Pending(purpose, owner, now + CHALLENGE_SECONDS)
            return challenge

    def take(self, challenge: bytes, purpose: str, owner: int | None) -> bool:
        with self._lock:
            found = self._pending.pop(challenge, None)
            return (found is not None and found.purpose == purpose and found.owner == owner
                    and self._clock() < found.expires)


def registration_options(rp_id: str, user_id: int, username: str, display_name: str, challenge: bytes,
                         exclude: list[bytes]) -> str:
    import webauthn
    from webauthn.helpers import structs

    options = webauthn.generate_registration_options(
        rp_id=rp_id, rp_name=RP_NAME, user_id=str(user_id).encode(), user_name=username,
        user_display_name=display_name, challenge=challenge,
        authenticator_selection=structs.AuthenticatorSelectionCriteria(
            resident_key=structs.ResidentKeyRequirement.REQUIRED,
            user_verification=structs.UserVerificationRequirement.REQUIRED),
        exclude_credentials=[structs.PublicKeyCredentialDescriptor(id=c) for c in exclude])
    return webauthn.options_to_json(options)


def signin_options(rp_id: str, challenge: bytes) -> str:
    import webauthn
    from webauthn.helpers import structs

    return webauthn.options_to_json(webauthn.generate_authentication_options(
        rp_id=rp_id, challenge=challenge, user_verification=structs.UserVerificationRequirement.REQUIRED))


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def credential_id_of(credential: dict) -> bytes:
    try:
        return _unb64(credential["rawId"])
    except Exception as exc:
        raise PasskeyError("unreadable response") from exc


def challenge_of(credential: dict) -> bytes:
    try:
        data = json.loads(_unb64(credential["response"]["clientDataJSON"]))
        return _unb64(data["challenge"])
    except Exception as exc:  # whatever a stranger sends is one refusal
        raise PasskeyError("unreadable response") from exc


def verify_registration(credential: dict, challenge: bytes, rp_id: str) -> tuple[bytes, bytes, int]:
    """``(credential id, public key, sign count)`` for a new passkey."""
    import webauthn

    try:
        result = webauthn.verify_registration_response(
            credential=credential, expected_challenge=challenge, expected_rp_id=rp_id,
            expected_origin=f"https://{rp_id}", require_user_verification=True)
    except Exception as exc:
        raise PasskeyError("registration did not verify") from exc
    return result.credential_id, result.credential_public_key, result.sign_count


def verify_signin(credential: dict, challenge: bytes, rp_id: str, public_key: bytes, stored_count: int) -> int:
    """The new sign count, or PasskeyError."""
    import webauthn

    try:
        result = webauthn.verify_authentication_response(
            credential=credential, expected_challenge=challenge, expected_rp_id=rp_id,
            expected_origin=f"https://{rp_id}", credential_public_key=public_key,
            credential_current_sign_count=0,  # the library refuses a synced passkey's 0 after a counted one
            require_user_verification=True)
    except Exception as exc:
        raise PasskeyError("sign-in did not verify") from exc
    count = result.new_sign_count
    if stored_count > 0 and count > 0 and count <= stored_count:
        raise PasskeyError("sign count went backwards")
    return count
