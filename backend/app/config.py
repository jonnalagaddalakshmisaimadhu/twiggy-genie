from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    database_url: SecretStr
    allowed_origins: list[str] = ["http://localhost:5173"]
    mcp_requests_per_minute: int = Field(1200, ge=1)
    port: int = Field(8000, ge=1, le=65535)
    render_external_hostname: str | None = None
    genie_mcp_url: str = ""
    genie_provider: Literal["ollama", "groq"] = "ollama"
    genie_model: str = "qwen2.5:3b"
    groq_api_key: SecretStr | None = None
    genie_timeout: int = Field(120, ge=3, le=180)
    genie_tool_limit: int = Field(10, ge=3, le=20)

    @field_validator("database_url")
    @classmethod
    def postgres(cls, value):
        try:
            url = make_url(value.get_secret_value())
            if (
                url.drivername not in {"postgres", "postgresql", "postgresql+asyncpg"}
                or not url.database
            ):
                raise ValueError
            if "sslmode" in url.query:
                if "ssl" in url.query:
                    raise ValueError
                url = url.update_query_dict({"ssl": url.query["sslmode"]}).difference_update_query(
                    ["sslmode"]
                )
            return SecretStr(
                url.set(drivername="postgresql+asyncpg").render_as_string(hide_password=False)
            )
        except Exception:
            raise ValueError("Use a PostgreSQL connection URL with a database name") from None

    @field_validator("allowed_origins")
    @classmethod
    def origins(cls, origins):
        normalized = []
        for origin in origins:
            url = urlsplit(origin)
            if (
                not url.hostname
                or url.username is not None
                or "*" in origin
                or url.path not in {"", "/"}
                or url.query
                or url.fragment
                or any(c.isspace() for c in origin)
                or not (
                    url.scheme == "https"
                    or url.scheme == "http"
                    and url.hostname in {"localhost", "127.0.0.1", "::1"}
                )
            ):
                raise ValueError("Allow only exact HTTPS origins or loopback origins")
            if url.port == 0:
                raise ValueError("Invalid port")
            normalized.append(origin.removesuffix("/"))
        return normalized

    @model_validator(mode="after")
    def runtime_addresses(self):
        if not self.genie_mcp_url:
            self.genie_mcp_url = f"http://127.0.0.1:{self.port}/mcp"
        if self.render_external_hostname:
            host = self.render_external_hostname.lower()
            if not all(part and part.replace("-", "").isalnum() for part in host.split(".")):
                raise ValueError("Invalid service hostname")
            if host not in self.mcp_allowed_hosts:
                self.mcp_allowed_hosts.append(host)
        if any(
            h == "*" or ("*" in h and h not in {"127.0.0.1:*", "localhost:*", "[::1]:*"})
            for h in self.mcp_allowed_hosts
        ):
            raise ValueError("Use exact public MCP hosts")
        return self

    @field_validator("genie_mcp_url")
    @classmethod
    def validate_endpoint(cls, value):
        if not value:
            return value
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
