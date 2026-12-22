"""Store a bounded snapshot and an ordered history. No DB lock spans model or MCP I/O."""

import base64
import hashlib
import json
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Literal, Self
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken
from pydantic import Field, model_validator
from sqlalchemy import insert, select, update

from .. import auth
from ..config import Problem
from ..schemas import Input
from ..tables import conversations as threads
from ..tables import messages, tool_logs
from .preferences import Preferences, recent_preferences


class Turn(Input):
    thread_id: UUID | None = None
    message: str | None = Field(None, max_length=1200)
    approval_id: UUID | None = None
    decision: Literal["approve", "decline"] | None = None

    @model_validator(mode="after")
    def one_kind(self) -> Self:
        if self.message is not None:
            self.message = self.message.strip()
            if not self.message or "\x00" in self.message or self.approval_id or self.decision:
                raise ValueError("Invalid chat message")
        elif not (self.decision and self.thread_id and self.approval_id):
            raise ValueError("An approval requires a thread, approval ID and decision")
        return self


def box(token, thread_id):
    key = hashlib.sha256(f"genie-approval-v1/{thread_id}/{token}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


@dataclass
class Conversation:
    uid: UUID
    id: UUID
    lease: UUID
    number: int
    memory: dict
    profile: dict
    request: Turn
    pending: dict | None
    preferences: Preferences = field(default_factory=Preferences)
    logs: list = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    next_pending: dict | None = None


def owned(uid, thread_id):
    return (threads.c.user_id == uid) & (threads.c.id == thread_id)


async def claim(state, token, request):
    now = state.clock()
    lease = uuid4()
    async with state.engine.begin() as db:
        user = await auth.authenticate(db, token, now)
        uid = user["id"]
        if request.thread_id:
            row = (
                (
                    await db.execute(
                        select(threads).where(owned(uid, request.thread_id)).with_for_update()
                    )
                )
                .mappings()
                .first()
            )
            if not row:
                raise Problem("THREAD_NOT_FOUND", "Conversation not found.", 404)
            if row["lease_until"] and row["lease_until"] > now:
                raise Problem("THREAD_BUSY", "A reply is already in progress.", 409)
        else:
            row = (
                (
                    await db.execute(
                        insert(threads)
                        .values(user_id=uid, updated_at=now, state={})
                        .returning(threads)
                    )
                )
                .mappings()
                .one()
            )
        pending = None
        if row["sealed_approval"]:
            try:
                pending = json.loads(box(token, row["id"]).decrypt(row["sealed_approval"].encode()))
            except InvalidToken:
                # Switching sessions requires a fresh preview before approval.
                pass
        if request.decision and (not pending or str(request.approval_id) != pending["id"]):
            raise Problem("STALE_APPROVAL", "Request a fresh preview before approving.")
        preferences = await recent_preferences(db, user)
        # Consume this turn's opportunity to reply, even on a disconnect or crash.
        await db.execute(
            update(threads)
            .where(owned(uid, row["id"]))
            .values(
                lease_id=lease,
                lease_until=now + timedelta(seconds=state.settings.genie_timeout + 30),
                sealed_approval=None,
            )
        )
    profile = auth.public_profile(user)
    return Conversation(
        uid,
        row["id"],
        lease,
        row["turn"] + 1,
        row["state"],
        {k: profile[k] for k in ("city", "diet", "allergens", "budget")},
        request,
        pending,
        preferences=preferences,
    )


async def release(state, c):
    """Release an interrupted turn without restoring consumed approval state."""
    async with state.engine.begin() as db:
        await db.execute(
            update(threads)
            .where(owned(c.uid, c.id), threads.c.lease_id == c.lease)
            .values(lease_id=None, lease_until=None)
        )


async def finish(state, token, c, result):
    text = c.request.message or f"{c.request.decision} displayed preview"
    reply = result["reply"]
    c.memory["history"] = (
        c.memory.get("history", []) + [{"user": text[:180], "assistant": reply[:300]}]
    )[-4:]
    sealed = (
        box(token, c.id).encrypt(json.dumps(c.next_pending).encode()).decode()
        if c.next_pending
        else None
    )
    metadata = {k: v for k, v in result.items() if k != "reply"}
    metadata["model_usage"] = c.usage
    metadata["trace"] = c.logs
    async with state.engine.begin() as db:
        saved = await db.execute(
            update(threads)
            .where(owned(c.uid, c.id), threads.c.lease_id == c.lease)
            .values(
                turn=c.number,
                updated_at=state.clock(),
                state=c.memory,
                sealed_approval=sealed,
                lease_id=None,
                lease_until=None,
            )
            .returning(threads.c.id)
        )
        if saved.scalar_one_or_none() is None:
            raise Problem("STALE_TURN", "Reload this conversation before continuing.")
        mid = uuid4()
        await db.execute(
            insert(messages),
            [
                dict(
                    id=uuid4(),
                    conversation_id=c.id,
                    turn=c.number,
                    role="user",
                    content=text,
                    metadata={"approval_id": str(c.request.approval_id)}
                    if c.request.decision
                    else {},
                ),
                dict(
                    id=mid,
                    conversation_id=c.id,
                    turn=c.number,
                    role="assistant",
                    content=reply,
                    metadata=metadata,
                ),
            ],
        )
        if c.logs:
            await db.execute(
                insert(tool_logs),
                [
                    dict(
                        message_id=mid,
                        position=i,
                        **{k: record[k] for k in ("name", "elapsed_ms", "error")},
                    )
                    for i, record in enumerate(c.logs)
                ],
            )
    return {"thread_id": str(c.id), "turn": c.number, "reply": reply, **metadata, "tools": c.logs}


async def history(state, token, thread_id=None, before=None):
    async with state.engine.connect() as db:
        uid = (await auth.authenticate(db, token, state.clock()))["id"]
        if thread_id is None:
            rows = (
                await db.execute(
                    select(
                        threads.c.id.label("thread_id"),
                        threads.c.turn,
                        threads.c.updated_at,
                        select(messages.c.content)
                        .where(
                            messages.c.conversation_id == threads.c.id,
                            messages.c.turn == 1,
                            messages.c.role == "user",
                        )
                        .scalar_subquery()
                        .label("title"),
                    )
                    .where(threads.c.user_id == uid)
                    .order_by(threads.c.updated_at.desc(), threads.c.id)
                    .limit(50)
                )
            ).mappings()
            return [dict(r) for r in rows]
        thread = (await db.execute(select(threads).where(owned(uid, thread_id)))).mappings().first()
        if not thread:
            raise Problem("THREAD_NOT_FOUND", "Conversation not found.", 404)
        rows = (
            await db.execute(
                select(messages)
                .where(
                    messages.c.conversation_id == thread_id,
                    messages.c.turn < (before or thread["turn"] + 1),
                )
                .order_by(messages.c.turn.desc(), messages.c.role)
                .limit(50)
            )
        ).mappings()
        items = [dict(row) for row in rows][::-1]
        logs = (
            (
                await db.execute(
                    select(tool_logs)
                    .where(tool_logs.c.message_id.in_([item["id"] for item in items]))
                    .order_by(tool_logs.c.position)
                )
            )
            .mappings()
            .all()
        )
        for item in items:
            if item["role"] == "assistant":
                item["tools"] = [
                    {k: entry[k] for k in ("name", "elapsed_ms", "error")}
                    for entry in logs
                    if entry["message_id"] == item["id"]
                ]
        return {"thread_id": str(thread_id), "turn": thread["turn"], "messages": items}
