"""Request and response schemas for authentication endpoints."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from domain.value_object import UserRole


class CurrentUserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: UserRole
    is_active: bool


class RefreshTokenRequest(BaseModel):
    refresh_token: SecretStr = Field(min_length=1)


class RefreshTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int | None


class OAuthHandoffExchangeRequest(BaseModel):
    handoff_code: SecretStr = Field(min_length=20, max_length=128)
    code_verifier: SecretStr = Field(
        min_length=43,
        max_length=128,
        pattern=r"^[A-Za-z0-9._~-]+$",
    )


class LogoutRequest(BaseModel):
    refresh_token: SecretStr | None = Field(default=None, min_length=1)
