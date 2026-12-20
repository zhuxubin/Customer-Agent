from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_agent_context
from app.db.session import get_db
from app.models import Agent, Message, Session, User
from app.services import handoff
from app.services.catalog import load_aftersales, load_orders
from app.services.messages import add_message
from app.services.serializers import serialize_message, serialize_session, serialize_user

router = APIRouter(prefix="/api/agent", tags=["agent"])


class StatusRequest(BaseModel):
    status: str


class AgentMessageRequest(BaseModel):
    text: str


def _preview(message: Message | None) -> str:
    if not message or not message.blocks:
        return ""
    for block in message.blocks:
        if block.get("type") == "text":
            return str(block.get("text", ""))[:60]
    return ""


async def _detail(db: AsyncSession, session: Session) -> dict:
    customer = await db.get(User, session.customer_id)
    messages = (
        await db.execute(
            select(Message).where(Message.session_id == session.id).order_by(Message.id)
        )
    ).scalars().all()
    return {
        "session": await serialize_session(db, session, include_summary=True),
        "customer": {"id": customer.id, "display_name": customer.display_name}
        if customer
        else None,
        "messages": [await serialize_message(db, m) for m in messages],
        "orders": await load_orders(db, session.customer_id),
        "aftersales": await load_aftersales(db, session.customer_id),
    }


async def _assigned_session(db: AsyncSession, session_id: int, agent: Agent) -> Session:
    session = await db.scalar(
        select(Session).where(
            Session.id == session_id,
            Session.mode == "human",
            Session.agent_id == agent.id,
        )
    )
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在或未分配给你")
    return session


@router.patch("/status")
async def update_status(
    body: StatusRequest,
    ctx: tuple[User, Agent] = Depends(get_agent_context),
    db: AsyncSession = Depends(get_db),
):
    user, agent = ctx
    if body.status not in {"online", "busy", "offline"}:
        raise HTTPException(status_code=400, detail="无效的坐席状态")
    agent.status = body.status
    await db.commit()
    await db.refresh(agent)
    return {"user": serialize_user(user, agent)}


@router.get("/queue")
async def agent_queue(
    ctx: tuple[User, Agent] = Depends(get_agent_context),
    db: AsyncSession = Depends(get_db),
):
    return {"queue": await handoff.build_agent_queue(db)}


@router.get("/sessions")
async def agent_sessions(
    ctx: tuple[User, Agent] = Depends(get_agent_context),
    db: AsyncSession = Depends(get_db),
):
    user, agent = ctx
    sessions = (
        await db.execute(
            select(Session)
            .where(Session.mode == "human", Session.agent_id == agent.id)
            .order_by(Session.last_message_at.desc().nullslast(), Session.id.desc())
        )
    ).scalars().all()
    items = []
    for session in sessions:
        customer = await db.get(User, session.customer_id)
        last = (
            await db.execute(
                select(Message).where(Message.session_id == session.id).order_by(Message.id.desc()).limit(1)
            )
        ).scalars().first()
        items.append(
            {
                "session": await serialize_session(db, session, include_summary=True),
                "customer_name": customer.display_name if customer else "客户",
                "last_message_preview": _preview(last),
            }
        )
    return {"sessions": items, "active_count": len(items), "max_concurrent": agent.max_concurrent}


@router.post("/sessions/{session_id}/accept")
async def accept(
    session_id: int,
    ctx: tuple[User, Agent] = Depends(get_agent_context),
    db: AsyncSession = Depends(get_db),
):
    user, agent = ctx
    session = await db.scalar(select(Session).where(Session.id == session_id))
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    try:
        await handoff.accept_session(db, session, agent, user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return await _detail(db, session)


@router.get("/sessions/{session_id}")
async def session_detail(
    session_id: int,
    ctx: tuple[User, Agent] = Depends(get_agent_context),
    db: AsyncSession = Depends(get_db),
):
    user, agent = ctx
    session = await _assigned_session(db, session_id, agent)
    return await _detail(db, session)


@router.post("/sessions/{session_id}/messages")
async def send_message(
    session_id: int,
    body: AgentMessageRequest,
    ctx: tuple[User, Agent] = Depends(get_agent_context),
    db: AsyncSession = Depends(get_db),
):
    user, agent = ctx
    session = await _assigned_session(db, session_id, agent)
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="消息不能为空")
    if len(text) > 500:
        raise HTTPException(status_code=400, detail="消息不能超过 500 字")
    message, dto = await add_message(
        db, session, "agent", [{"type": "text", "text": text}], sender_id=user.id
    )
    return {"message": dto}


@router.post("/sessions/{session_id}/end")
async def end(
    session_id: int,
    ctx: tuple[User, Agent] = Depends(get_agent_context),
    db: AsyncSession = Depends(get_db),
):
    user, agent = ctx
    session = await _assigned_session(db, session_id, agent)
    try:
        dto = await handoff.end_session(db, session, agent)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"session": dto}
