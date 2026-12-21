"""PKCE helpers used by mobile OAuth handoff flows."""

import base64
import hashlib
import re

_VERIFIER_PATTERN = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")
_CHALLENGE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43}$")


def is_valid_code_challenge(challenge: str) -> bool:
    return _CHALLENGE_PATTERN.fullmatch(challenge) is not None


def derive_code_challenge(verifier: str) -> str:
    if _VERIFIER_PATTERN.fullmatch(verifier) is None:
        raise ValueError("PKCE verifier must contain 43 to 128 valid characters")
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
