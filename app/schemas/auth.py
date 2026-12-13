from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    """Request body for POST /api/v1/auth/login."""

    account: str = Field(min_length=1, max_length=128)
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)
    remember: bool = False


class AuthUser(BaseModel):
    """Authenticated user summary returned to the frontend."""

    model_config = ConfigDict(from_attributes=True)

    username: str
    display_name: str
    account_id: str
    account_alias: str | None = None


class AuthSessionResponse(BaseModel):
    """Response body for login and session endpoints."""

    user: AuthUser
