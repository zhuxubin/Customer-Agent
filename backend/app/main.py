from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.ai.graph import runtime
from app.ai.observability import init_observability, shutdown_langfuse
from app.api import agent, auth, me, sessions, ws
from app.core.config import settings
from app.realtime.hub import hub
from app.services import handoff

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await hub.startup()
    init_observability()
    await runtime.startup()
    yield
    await runtime.shutdown()
    shutdown_langfuse()
    await hub.shutdown()
    await handoff.close_redis()


app = FastAPI(title="小禾宠物店 · 客服系统", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(sessions.router)
app.include_router(me.router)
app.include_router(agent.router)
app.include_router(ws.router)


@app.get("/api/health")
async def health():
    return {"status": "ok", "fake_ai": settings.use_fake_ai}
