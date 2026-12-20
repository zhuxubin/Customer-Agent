"""转人工：Redis 有序队列、坐席状态与上下文交接。"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import redis.asyncio as aioredis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import Agent, Message, Session, User
from app.realtime.hub import hub
from app.services.messages import add_message, add_system_message, message_targets
from app.services.serializers import agent_user_id, iso, serialize_session

QUEUE_KEY = "handoff:queue"

_redis: aioredis.Redis | None = None


async def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None


async def queue_rank(session_id: int) -> int | None:
    """返回会话前面还有多少人在排队（0 表示队首）；不在队列中返回 None。"""
    r = await get_redis()
    rank = await r.zrank(QUEUE_KEY, str(session_id))
    return int(rank) if rank is not None else None


async def enqueue(session_id: int) -> int:
    r = await get_redis()
    await r.zadd(QUEUE_KEY, {str(session_id): time.time() * 1000}, nx=True)
    rank = await queue_rank(session_id)
    return rank or 0


async def dequeue(session_id: int) -> bool:
    r = await get_redis()
    removed = await r.zrem(QUEUE_KEY, str(session_id))
    return bool(removed)


async def queue_members() -> list[int]:
    r = await get_redis()
    members = await r.zrange(QUEUE_KEY, 0, -1)
    return [int(m) for m in members]


async def build_agent_queue(db: AsyncSession) -> list[dict]:
    members = await queue_members()
    now = time.time()
    result: list[dict] = []
    for idx, sid in enumerate(members):
        session = await db.scalar(select(Session).where(Session.id == sid))
        if not session or session.mode != "queued":
            # 清理脏数据
            await dequeue(sid)
            continue
        customer_name = await db.scalar(
            select(User.display_name).where(User.id == session.customer_id)
        )
        last_msg = (
            await db.execute(
                select(Message)
                .where(Message.session_id == sid)
                .order_by(Message.id.desc())
                .limit(1)
            )
        ).scalars().first()
        preview = ""
        if last_msg and last_msg.blocks:
            for block in last_msg.blocks:
                if block.get("type") == "text":
                    preview = block.get("text", "")[:60]
                    break
        enqueued_at = session.updated_at or session.created_at
        waiting_seconds = max(
            0, int(now - enqueued_at.timestamp()) if enqueued_at else 0
        )
        result.append(
            {
                "session_id": sid,
                "title": session.title,
                "customer_name": customer_name or "客户",
                "ahead_count": idx,
                "waiting_seconds": waiting_seconds,
                "handoff_summary": session.handoff_summary or "",
                "last_message_preview": preview,
                "enqueued_at": iso(enqueued_at),
            }
        )
    return result


async def broadcast_queue(db: AsyncSession) -> None:
    """推送排队队列给坐席，并把最新位次推送给每个排队中的客户。"""
    queue = await build_agent_queue(db)
    await hub.publish({"type": "agent.queue.updated", "data": {"queue": queue}}, roles=["agent"])
    for entry in queue:
        session = await db.scalar(select(Session).where(Session.id == entry["session_id"]))
        if not session:
            continue
        await hub.publish(
            {
                "type": "queue.updated",
                "data": {
                    "session_id": entry["session_id"],
                    "position": entry["ahead_count"],
                },
            },
            user_ids=[session.customer_id],
        )


async def start_handoff(
    db: AsyncSession, session: Session, reason: str = "", source: str = "customer"
) -> dict:
    """发起转人工：生成交接摘要、入队、通知客户与坐席。"""
    if session.mode != "ai":
        return {
            "queued": session.mode == "queued",
            "mode": session.mode,
            "position": await queue_rank(session.id),
        }

    from app.ai.summary import summarize_session

    try:
        summary = await summarize_session(db, session, reason=reason, source=source)
    except Exception:
        summary = f"客户申请人工服务。{reason}".strip()
    session.mode = "queued"
    session.handoff_summary = summary
    await db.commit()
    await db.refresh(session)

    rank = await enqueue(session.id)
    await add_system_message(db, session, "已申请转人工")
    dto = await serialize_session(db, session, queue_position=rank)
    await hub.publish(
        {"type": "session.updated", "data": dto}, user_ids=await message_targets(db, session)
    )
    await broadcast_queue(db)
    return {"queued": True, "mode": "queued", "position": rank}


async def cancel_handoff(db: AsyncSession, session: Session) -> dict:
    if session.mode != "queued":
        return {"cancelled": False, "mode": session.mode}
    await dequeue(session.id)
    session.mode = "ai"
    session.agent_id = None
    await db.commit()
    await db.refresh(session)
    await add_system_message(db, session, "已取消排队，恢复小禾接待")
    dto = await serialize_session(db, session)
    await hub.publish(
        {"type": "session.updated", "data": dto}, user_ids=await message_targets(db, session)
    )
    await broadcast_queue(db)
    return {"cancelled": True, "mode": "ai"}


async def accept_session(
    db: AsyncSession, session: Session, agent: Agent, agent_user: User
) -> dict:
    if session.mode != "queued":
        raise ValueError("该会话当前不在排队中")
    if agent.status != "online":
        raise ValueError("请先切换为在线状态")
    active = await db.scalar(
        select(func.count())
        .select_from(Session)
        .where(Session.agent_id == agent.id, Session.mode == "human")
    )
    if (active or 0) >= agent.max_concurrent:
        raise ValueError(f"已达最大并发会话数（{agent.max_concurrent}）")

    await dequeue(session.id)
    session.mode = "human"
    session.agent_id = agent.id
    await db.commit()
    await db.refresh(session)

    await add_system_message(db, session, f"人工客服{agent_user.display_name}已接入")
    dto = await serialize_session(db, session, include_summary=True)
    targets = [session.customer_id, agent_user.id]
    await hub.publish({"type": "session.updated", "data": dto}, user_ids=targets)
    await broadcast_queue(db)
    return dto


async def end_session(db: AsyncSession, session: Session, agent: Agent) -> dict:
    if session.mode != "human" or session.agent_id != agent.id:
        raise ValueError("只有当前接待的坐席可以结束该会话")
    return await _finish_human_session(db, session)


async def end_session_by_customer(db: AsyncSession, session: Session) -> dict:
    """客户在人工会话中点击「结束会话」：回落 AI 接待。"""
    if session.mode != "human":
        return await serialize_session(db, session)
    return await _finish_human_session(db, session)


async def _finish_human_session(db: AsyncSession, session: Session) -> dict:
    agent_uid = await agent_user_id(db, session.agent_id)
    await add_system_message(db, session, "人工会话已结束，已由小禾继续服务")

    session.mode = "ai"
    session.agent_id = None
    session.handoff_summary = None
    await db.commit()
    await db.refresh(session)

    dto = await serialize_session(db, session)
    targets = [session.customer_id]
    if agent_uid:
        targets.append(agent_uid)
    await hub.publish({"type": "session.updated", "data": dto}, user_ids=targets)
    await broadcast_queue(db)
    return dto
