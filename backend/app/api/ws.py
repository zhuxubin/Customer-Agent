from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.ai import runner
from app.core.security import decode_access_token
from app.db.session import SessionLocal
from app.models import Message, Session, User
from app.realtime.hub import hub
from app.services import handoff
from app.services.coupon_actions import handle_claim_coupon
from app.services.messages import add_message

logger = logging.getLogger(__name__)

router = APIRouter()


def _spawn(coro: Any, *, session_id: int | None = None, user_id: int | None = None) -> None:
    async def _guard() -> None:
        try:
            await coro
        except Exception:
            logger.exception("ws background task failed")
            if session_id and user_id:
                await hub.publish(
                    {
                        "type": "error",
                        "data": {
                            "session_id": session_id,
                            "message": "小禾暂时无法回答，你可以稍后再试或转人工",
                        },
                    },
                    user_ids=[user_id],
                )

    asyncio.create_task(_guard())


async def _claim_task(session_id: int, message_id: int, coupon_id: int) -> None:
    async with SessionLocal() as db:
        session = await db.get(Session, session_id)
        if session:
            await handle_claim_coupon(db, session, message_id, coupon_id)


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(default="")) -> None:
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except Exception:
        await websocket.close(code=4401)
        return
    async with SessionLocal() as db:
        user = await db.get(User, user_id)
    if not user:
        await websocket.close(code=4401)
        return

    await websocket.accept()
    hub.register(user.id, user.role, websocket)
    try:
        if user.role == "agent":
            async with SessionLocal() as db:
                queue = await handoff.build_agent_queue(db)
            await websocket.send_json({"type": "agent.queue.updated", "data": {"queue": queue}})
        while True:
            raw = await websocket.receive_text()
            try:
                event = json.loads(raw)
            except Exception:
                continue
            await _handle_event(websocket, user, event)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("websocket loop error")
    finally:
        hub.unregister(user.id, websocket)


async def _send_error(websocket: WebSocket, message: str, session_id: int | None = None) -> None:
    await websocket.send_json(
        {"type": "error", "data": {"message": message, "session_id": session_id}}
    )


async def _handle_event(websocket: WebSocket, user: User, event: dict[str, Any]) -> None:
    event_type = event.get("type")
    data = event.get("data") or {}
    if event_type == "ping":
        await websocket.send_json({"type": "pong"})
        return
    if user.role != "customer":
        return
    if event_type == "message.send":
        await _handle_message_send(websocket, user, data)
    elif event_type == "card.action":
        await _handle_card_action(websocket, user, data)
    else:
        await _send_error(websocket, "未知事件类型")


async def _handle_message_send(websocket: WebSocket, user: User, data: dict[str, Any]) -> None:
    session_id = int(data.get("session_id") or 0)
    text = str(data.get("text") or "").strip()
    if not text:
        await _send_error(websocket, "请输入消息", session_id)
        return
    if len(text) > 500:
        await _send_error(websocket, "消息不能超过 500 字", session_id)
        return

    async with SessionLocal() as db:
        session = await db.scalar(
            select(Session).where(Session.id == session_id, Session.customer_id == user.id)
        )
        if not session:
            await _send_error(websocket, "会话不存在", session_id)
            return
        await add_message(
            db,
            session,
            "customer",
            [{"type": "text", "text": text}],
            sender_id=user.id,
        )
        mode = session.mode
        if mode == "queued":
            await handoff.broadcast_queue(db)
        elif mode == "ai":
            _spawn(
                runner.process_user_message(session.id, text),
                session_id=session.id,
                user_id=user.id,
            )


async def _handle_card_action(websocket: WebSocket, user: User, data: dict[str, Any]) -> None:
    session_id = int(data.get("session_id") or 0)
    message_id = int(data.get("message_id") or 0)
    action = data.get("action")
    payload = data.get("payload") or {}

    async with SessionLocal() as db:
        session = await db.scalar(
            select(Session).where(Session.id == session_id, Session.customer_id == user.id)
        )
        if not session:
            await _send_error(websocket, "会话不存在", session_id)
            return
        message = await db.scalar(
            select(Message).where(Message.id == message_id, Message.session_id == session.id)
        )
        if not message:
            await _send_error(websocket, "消息不存在", session_id)
            return

        if action == "confirm_aftersale":
            _spawn(
                runner.resume_confirmation(
                    session.id, {"decision": "confirm", "message_id": message_id}
                ),
                session_id=session.id,
                user_id=user.id,
            )
        elif action == "modify_aftersale":
            _spawn(
                runner.resume_confirmation(
                    session.id,
                    {
                        "decision": "modify",
                        "target_title": payload.get("target_title"),
                        "reason": payload.get("reason"),
                        "message_id": message_id,
                    },
                ),
                session_id=session.id,
                user_id=user.id,
            )
        elif action == "claim_coupon":
            coupon_id = int(payload.get("coupon_id") or 0)
            _spawn(
                _claim_task(session.id, message_id, coupon_id),
                session_id=session.id,
                user_id=user.id,
            )
        else:
            await _send_error(websocket, "不支持的操作", session_id)
