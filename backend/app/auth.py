"""Opaque sessions shared by the web API and MCP adapter."""

import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Literal

from anyio import to_thread
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy import delete, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from .config import Problem
from .schemas import Login, Preferences, Profile, Signup
from .tables import sessions, users

hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def public_profile(user) -> dict:
    return {k: user[k] for k in (*Profile.model_fields, "email")} | {
        "budget": user["budget"] // 100 if user["budget"] is not None else None
    }


def stored(profile: Preferences) -> dict:
    values = profile.model_dump(exclude={"email", "password"})
    if values["budget"] is not None:
        values["budget"] *= 100
    return values


async def register(db: AsyncConnection, profile: Preferences):
    values = stored(profile)
    if isinstance(profile, Signup):
        values.update(
            email=profile.email.lower(),
            password_hash=await to_thread.run_sync(
                hasher.hash, profile.password.get_secret_value()
            ),
        )
    uid = await db.scalar(
        pg_insert(users)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["email"])
        .returning(users.c.id)
    )
    if uid is None:
        raise Problem("ACCOUNT_EXISTS", "Email already registered.")
    return uid


async def login(db: AsyncConnection, credentials: Login):
    account = (
        await db.execute(
            select(users.c.id, users.c.password_hash).where(
                users.c.email == credentials.email.lower()
            )
        )
    ).first()
    try:
        await to_thread.run_sync(
            hasher.verify,
            account.password_hash if account else dummy_hash,
            credentials.password.get_secret_value(),
        )
    except VerificationError:
        raise Problem("INVALID_LOGIN", "Invalid email or password.", 401) from None
    if not account:
        raise Problem("INVALID_LOGIN", "Invalid email or password.", 401)
    return account.id


async def issue(db: AsyncConnection, uid, now: datetime, minutes: int) -> dict:
    token = secrets.token_urlsafe(32)
    await db.execute(
        insert(sessions).values(
            digest=digest(token),
            user_id=uid,
            created_at=now,
            expires_at=now + timedelta(minutes=minutes),
        )
    )
    return {"token": token}


async def authenticate(
    db: AsyncConnection, token: str, now: datetime, *, lock: Literal["read", "write"] | None = None
):
    query = (
        select(users)
        .join(sessions)
        .where(sessions.c.digest == digest(token), sessions.c.expires_at > now)
    )
    # Snapshots share the participant lock with group checkout but still exclude writes.
    if lock:
        query = query.with_for_update(of=users, read=lock == "read")
    user = (await db.execute(query)).mappings().first()
    if not user:
        raise Problem("UNAUTHORIZED", "A valid bearer token is required.", 401)
    return user


async def logout(db: AsyncConnection, token: str):
    await db.execute(delete(sessions).where(sessions.c.digest == digest(token)))


async def save_profile(db: AsyncConnection, user, profile: Profile):
    row = (
        (
            await db.execute(
                update(users)
                .where(users.c.id == user["id"])
                .values(**stored(profile), profile_version=users.c.profile_version + 1)
                .returning(users)
            )
        )
        .mappings()
        .one()
    )
    return public_profile(row)
