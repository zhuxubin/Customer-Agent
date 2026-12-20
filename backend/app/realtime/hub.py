"""WebSocket 连接管理与跨进程事件广播（Redis Pub/Sub）。"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import redis.asyncio as aioredis
from fastapi import WebSocket

from app.core.config import settings

logger = logging.getLogger(__name__)

CHANNEL = "ws:events"


class Hub:
    def __init__(self) -> None:
        self.connections: dict[int, set[WebSocket]] = {}
        self.roles: dict[int, str] = {}
        self.redis: aioredis.Redis | None = None
        self._task: asyncio.Task | None = None

    async def startup(self) -> None:
        self.redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await self.redis.ping()
        self._task = asyncio.create_task(self._listen())

    async def shutdown(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None
        if self.redis:
            await self.redis.aclose()
            self.redis = None

    def register(self, user_id: int, role: str, ws: WebSocket) -> None:
        self.connections.setdefault(user_id, set()).add(ws)
        self.roles[user_id] = role

    def unregister(self, user_id: int, ws: WebSocket) -> None:
        conns = self.connections.get(user_id)
        if conns and ws in conns:
            conns.discard(ws)
        if not conns:
            self.connections.pop(user_id, None)
            self.roles.pop(user_id, None)

    async def _listen(self) -> None:
        assert self.redis is not None
        pubsub = self.redis.pubsub()
        await pubsub.subscribe(CHANNEL)
        try:
            async for raw in pubsub.listen():
                if raw.get("type") != "message":
                    continue
                try:
                    payload = json.loads(raw["data"])
                except Exception:
                    continue
                await self._dispatch_local(payload)
        finally:
            await pubsub.aclose()

    async def _dispatch_local(self, payload: dict[str, Any]) -> None:
        targets = payload.get("targets") or {}
        users = set(targets.get("users") or [])
        roles = set(targets.get("roles") or [])
        event = payload.get("event")
        if not event:
            return
        for uid, conns in list(self.connections.items()):
            if uid in users or self.roles.get(uid) in roles:
                for ws in list(conns):
                    try:
                        await ws.send_json(event)
                    except Exception:
                        self.unregister(uid, ws)

    async def publish(
        self,
        event: dict[str, Any],
        user_ids: list[int] | None = None,
        roles: list[str] | None = None,
    ) -> None:
        if not self.redis:
            return
        payload = {
            "targets": {"users": user_ids or [], "roles": roles or []},
            "event": event,
        }
        try:
            await self.redis.publish(CHANNEL, json.dumps(payload, ensure_ascii=False, default=str))
        except Exception:
            logger.exception("publish ws event failed")


hub = Hub()
