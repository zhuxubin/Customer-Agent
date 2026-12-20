"""MCP 服务的数据库访问层：仅依赖 asyncpg 连接池。"""
from __future__ import annotations

import json
import os
from typing import Any

import asyncpg

_pool: asyncpg.Pool | None = None


def database_dsn() -> str:
    dsn = os.getenv("DATABASE_URL", "postgresql://xiaoke:xiaoke@localhost:5432/xiaoke_cs")
    # 兼容 SQLAlchemy 风格的驱动前缀
    return dsn.replace("postgresql+asyncpg://", "postgresql://")


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(database_dsn(), min_size=1, max_size=10)
    return _pool


async def fetch(sql: str, *args: Any) -> list[asyncpg.Record]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        return await conn.fetch(sql, *args)


async def fetchrow(sql: str, *args: Any) -> asyncpg.Record | None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        return await conn.fetchrow(sql, *args)


async def fetchval(sql: str, *args: Any) -> Any:
    pool = await get_pool()
    async with pool.acquire() as conn:
        return await conn.fetchval(sql, *args)


async def execute(sql: str, *args: Any) -> str:
    pool = await get_pool()
    async with pool.acquire() as conn:
        return await conn.execute(sql, *args)


def as_json(value: Any, default: Any = None) -> Any:
    """asyncpg 的 jsonb 列返回字符串，这里统一转成 Python 对象。"""
    if value is None:
        return default
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return default
    return value


def to_float_list(raw: Any) -> list[float]:
    if raw is None:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        if text.startswith("["):
            try:
                return [float(x) for x in json.loads(text)]
            except Exception:
                pass
    return []
