"""Hash refresh tokens before database lookup or persistence."""

import hashlib


def hash_refresh_token(refresh_token: str) -> str:
    return hashlib.sha256(refresh_token.encode("utf-8")).hexdigest()


__all__ = ["hash_refresh_token"]
