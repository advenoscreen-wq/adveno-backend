"""Atomically exchange a PKCE-protected mobile OAuth handoff code."""

import json
from typing import Any

from application.dtos.oauth import OAuthTokenResult
from application.exceptions.oauth import InvalidOAuthHandoffError
from application.use_cases.auth.commands import ExchangeOAuthHandoffCommand
from application.use_cases.auth.handoff_code import hash_handoff_code
from application.use_cases.auth.pkce import derive_code_challenge
from ports.services.cache_service import CacheService


class ExchangeOAuthHandoffUseCase:
    def __init__(self, *, cache_service: CacheService) -> None:
        self._cache_service = cache_service

    async def __call__(self, command: ExchangeOAuthHandoffCommand) -> OAuthTokenResult:
        try:
            challenge = derive_code_challenge(command.code_verifier)
        except (UnicodeEncodeError, ValueError) as error:
            raise InvalidOAuthHandoffError() from error

        record = await self._cache_service.pop_json_field_if_matches(
            f"oauth:handoff:{hash_handoff_code(command.handoff_code)}",
            "code_challenge",
            challenge,
        )
        if record is None:
            raise InvalidOAuthHandoffError()

        try:
            payload: Any = json.loads(record)
            if not isinstance(payload, dict):
                raise ValueError("handoff record must be an object")
            access_token = payload["access_token"]
            refresh_token = payload["refresh_token"]
            token_type = payload["token_type"]
            expires_in = payload.get("expires_in")
            scope = payload.get("scope")
            if not all(
                isinstance(value, str) and value
                for value in (access_token, refresh_token, token_type)
            ):
                raise ValueError("handoff tokens are invalid")
            if expires_in is not None and type(expires_in) is not int:
                raise ValueError("handoff expiration is invalid")
            if scope is not None and not isinstance(scope, str):
                raise ValueError("handoff scope is invalid")
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            raise InvalidOAuthHandoffError() from error

        return OAuthTokenResult(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type=token_type,
            expires_in=expires_in,
            scope=scope,
        )
