from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_customer_user
from app.db.session import get_db
from app.models import Message, Session, User
from app.services import handoff
from app.services.serializers import serialize_message, serialize_session

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


async def _own_session(db: AsyncSession, session_id: int, user: User) -> Session:
    session = await db.scalar(
        select(Session).where(Session.id == session_id, Session.customer_id == user.id)
    )
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return session


async def _session_dto(db: AsyncSession, session: Session) -> dict:
    position = None
    if session.mode == "queued":
        position = await handoff.queue_rank(session.id)
    return await serialize_session(db, session, queue_position=position)


@router.get("")
async def list_sessions(
    user: User = Depends(get_customer_user), db: AsyncSession = Depends(get_db)
):
    sessions = (
        await db.execute(
            select(Session)
            .where(Session.customer_id == user.id)
            .order_by(Session.last_message_at.desc().nullslast(), Session.id.desc())
        )
    ).scalars().all()
    return {"sessions": [await _session_dto(db, s) for s in sessions]}


@router.post("")
async def create_session(
    user: User = Depends(get_customer_user), db: AsyncSession = Depends(get_db)
):
    session = Session(customer_id=user.id, title="新咨询", mode="ai")
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return {"session": await _session_dto(db, session)}


@router.get("/{session_id}")
async def get_session(
    session_id: int,
    user: User = Depends(get_customer_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _own_session(db, session_id, user)
    return {"session": await _session_dto(db, session)}


@router.get("/{session_id}/messages")
async def list_messages(
    session_id: int,
    user: User = Depends(get_customer_user),
    db: AsyncSession = Depends(get_db),
):
    await _own_session(db, session_id, user)
    messages = (
        await db.execute(
            select(Message).where(Message.session_id == session_id).order_by(Message.id)
        )
    ).scalars().all()
    return {"messages": [await serialize_message(db, m) for m in messages]}


@router.post("/{session_id}/handoff")
async def request_handoff(
    session_id: int,
    user: User = Depends(get_customer_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _own_session(db, session_id, user)
    result = await handoff.start_handoff(db, session, reason="客户主动点击转人工", source="customer")
    return {"result": result, "session": await _session_dto(db, session)}


@router.post("/{session_id}/cancel-handoff")
async def cancel_handoff(
    session_id: int,
    user: User = Depends(get_customer_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _own_session(db, session_id, user)
    result = await handoff.cancel_handoff(db, session)
    return {"result": result, "session": await _session_dto(db, session)}


@router.post("/{session_id}/end")
async def end_human_session(
    session_id: int,
    user: User = Depends(get_customer_user),
    db: AsyncSession = Depends(get_db),
):
    session = await _own_session(db, session_id, user)
    dto = await handoff.end_session_by_customer(db, session)
    return {"session": dto}
