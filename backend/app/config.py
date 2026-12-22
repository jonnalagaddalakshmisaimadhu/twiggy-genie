from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.ext.asyncio import create_async_engine


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    database_url: SecretStr
    allowed_origins: list[str] = ["http://localhost:5173"]
    mcp_requests_per_minute: int = Field(1200, ge=1)
    genie_mcp_url: str = "http://127.0.0.1:8000/mcp"
    genie_provider: Literal["ollama", "groq"] = "ollama"
    genie_model: str = "qwen2.5:3b"
    groq_api_key: SecretStr | None = None
    genie_timeout: int = Field(120, ge=3, le=180)
    genie_tool_limit: int = Field(10, ge=3, le=20)

    @field_validator("genie_mcp_url")
    @classmethod
    def validate_endpoint(cls, value):
        url = urlsplit(value)
        if (
            not url.hostname
            or url.username is not None
            or url.query
            or url.fragment
            or url.path != "/mcp"
            or (
                url.scheme != "https"
                and not (url.scheme == "http" and url.hostname in {"127.0.0.1", "localhost", "::1"})
            )
        ):
            raise ValueError("Use an HTTPS MCP endpoint or a loopback server")
        return value

    mcp_allowed_hosts: list[str] = [
        "localhost",
        "localhost:*",
        "127.0.0.1",
        "127.0.0.1:*",
        "[::1]",
        "[::1]:*",
    ]
    session_minutes: int = Field(1440, ge=1, le=43200)
    preview_seconds: int = Field(300, ge=1, le=1800)
    status_seconds: int = Field(60, ge=1)
    delivery_fee_paise: int = Field(0, ge=0, le=100000)
    travel_kmh: float = Field(25, gt=0, le=200)

    def engine(self):
        return create_async_engine(
            self.database_url.get_secret_value(),
            pool_pre_ping=True,
            hide_parameters=True,
            pool_timeout=10,
            connect_args={"timeout": 8, "command_timeout": 15},
        )


def utcnow() -> datetime:
    return datetime.now(UTC)


class Problem(Exception):
    def __init__(self, code: str, message: str, status: int = 409):
        self.code, self.message, self.status = code, message, status
        super().__init__(message)
