"""Hash one-time mobile OAuth handoff codes before using them as cache keys."""

import hashlib


def hash_handoff_code(handoff_code: str) -> str:
    return hashlib.sha256(handoff_code.encode("utf-8")).hexdigest()
