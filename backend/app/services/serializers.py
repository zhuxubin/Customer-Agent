from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Agent, Message, Session, User


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def serialize_user(user: User, agent: Agent | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role,
    }
    if agent:
        data["agent_status"] = agent.status
        data["max_concurrent"] = agent.max_concurrent
    return data


async def agent_identity(db: AsyncSession, agent_id: int | None) -> dict[str, Any] | None:
    if not agent_id:
        return None
    row = (
        await db.execute(
            select(Agent, User).join(User, User.id == Agent.user_id).where(Agent.id == agent_id)
        )
    ).first()
    if not row:
        return None
    agent, user = row
    return {"id": agent.id, "user_id": user.id, "display_name": user.display_name}


async def agent_user_id(db: AsyncSession, agent_id: int | None) -> int | None:
    if not agent_id:
        return None
    return await db.scalar(select(Agent.user_id).where(Agent.id == agent_id))


async def serialize_session(
    db: AsyncSession,
    session: Session,
    *,
    queue_position: int | None = None,
    include_summary: bool = False,
) -> dict[str, Any]:
    agent = await agent_identity(db, session.agent_id)
    data: dict[str, Any] = {
        "id": session.id,
        "customer_id": session.customer_id,
        "title": session.title,
        "mode": session.mode,
        "agent": agent,
        "last_message_at": iso(session.last_message_at),
        "created_at": iso(session.created_at),
        "queue_position": queue_position,
    }
    if include_summary:
        data["handoff_summary"] = session.handoff_summary
    return data


async def sender_display_name(db: AsyncSession, sender_type: str, sender_id: int | None) -> str | None:
    if sender_type == "ai":
        return "小禾"
    if sender_type == "system":
        return None
    if not sender_id:
        return None
    return await db.scalar(select(User.display_name).where(User.id == sender_id))


async def serialize_message(
    db: AsyncSession, message: Message, sender_name: str | None = None
) -> dict[str, Any]:
    if sender_name is None:
        sender_name = await sender_display_name(db, message.sender_type, message.sender_id)
    return {
        "id": message.id,
        "session_id": message.session_id,
        "sender_type": message.sender_type,
        "sender_id": message.sender_id,
        "sender_name": sender_name,
        "blocks": message.blocks or [],
        "created_at": iso(message.created_at),
    }
