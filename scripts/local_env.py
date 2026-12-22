"""Create a local-only Compose configuration without overwriting any existing file."""

import secrets
from pathlib import Path

if __name__ == "__main__":
    password = secrets.token_urlsafe(32)
    base = f"postgresql+asyncpg://twiggy:{password}@127.0.0.1"
    with Path(".env").open("x", encoding="utf-8") as out:
        out.write(
            f"POSTGRES_PASSWORD={password}\nDATABASE_URL={base}:55432/twiggy\nTEST_DATABASE_URL={base}:55433/twiggy_test\n"
        )
