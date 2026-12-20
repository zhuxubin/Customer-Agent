from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Message, Session
from app.realtime.hub import hub
from app.services.serializers import (
    agent_user_id,
    serialize_message,
    serialize_session,
)


async def message_targets(db: AsyncSession, session: Session) -> list[int]:
    """一条会话事件应推送给哪些用户：客户本人 + 人工接待时的坐席。"""
    targets = [session.customer_id]
    if session.mode == "human":
        uid = await agent_user_id(db, session.agent_id)
        if uid:
            targets.append(uid)
    return targets


async def add_message(
    db: AsyncSession,
    session: Session,
    sender_type: str,
    blocks: list[dict[str, Any]],
    sender_id: int | None = None,
    *,
    publish: bool = True,
) -> tuple[Message, dict[str, Any]]:
    message = Message(
        session_id=session.id,
        sender_type=sender_type,
        sender_id=sender_id,
        blocks=blocks,
    )
    db.add(message)
    session.last_message_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(message)
    dto = await serialize_message(db, message)
    if publish:
        await hub.publish(
            {"type": "message.created", "data": dto},
            user_ids=await message_targets(db, session),
        )
    return message, dto


async def add_system_message(
    db: AsyncSession, session: Session, text: str, *, publish: bool = True
) -> tuple[Message, dict[str, Any]]:
    return await add_message(
        db, session, "system", [{"type": "text", "text": text}], publish=publish
    )


async def update_message_blocks(
    db: AsyncSession,
    message: Message,
    blocks: list[dict[str, Any]],
    *,
    publish: bool = True,
) -> dict[str, Any]:
    message.blocks = blocks
    await db.commit()
    await db.refresh(message)
    dto = await serialize_message(db, message)
    if publish:
        session = await db.get(Session, message.session_id)
        if session:
            await hub.publish(
                {"type": "message.updated", "data": dto},
                user_ids=await message_targets(db, session),
            )
    return dto


async def publish_toast(db: AsyncSession, session: Session, text: str) -> None:
    await hub.publish(
        {"type": "toast", "data": {"session_id": session.id, "text": text}},
        user_ids=await message_targets(db, session),
    )


async def push_session_update(
    db: AsyncSession,
    session: Session,
    *,
    queue_position: int | None = None,
    include_agent_private: bool = True,
) -> dict[str, Any]:
    customer_dto = await serialize_session(db, session, queue_position=queue_position)
    await hub.publish(
        {"type": "session.updated", "data": customer_dto},
        user_ids=await message_targets(db, session),
    )
    if include_agent_private and session.mode == "human":
        agent_dto = await serialize_session(
            db, session, queue_position=queue_position, include_summary=True
        )
        agent_uid = await agent_user_id(db, session.agent_id)
        if agent_uid:
            await hub.publish({"type": "session.updated", "data": agent_dto}, user_ids=[agent_uid])
    return customer_dto
