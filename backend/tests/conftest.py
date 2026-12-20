import asyncio
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import asyncpg
import pytest
import pytest_asyncio

TEST_MCP_PORT = 8011

# 必须在导入 app 模块之前设置测试环境
os.environ["AI_FAKE"] = "1"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://xiaoke:xiaoke@localhost:5432/xiaoke_cs_test"
os.environ["REDIS_URL"] = "redis://localhost:6379/1"
os.environ["MCP_SERVER_URL"] = f"http://127.0.0.1:{TEST_MCP_PORT}/mcp"
os.environ["FORCE_RESEED"] = "1"

from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from scripts import seed as seed_module  # noqa: E402


async def _ensure_test_db() -> None:
    dsn = "postgresql://xiaoke:xiaoke@localhost:5432/postgres"
    conn = await asyncpg.connect(dsn)
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = 'xiaoke_cs_test'")
        if not exists:
            await conn.execute("CREATE DATABASE xiaoke_cs_test")
    finally:
        await conn.close()


async def _prepare_schema_and_seed() -> None:
    import app.models  # noqa: F401

    async with engine.begin() as conn:
        from sqlalchemy import text

        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.execute(
            text(
                "DROP TABLE IF EXISTS checkpoint_writes, checkpoint_blobs, checkpoints, "
                "checkpoint_migrations CASCADE"
            )
        )
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await seed_module.seed()


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


def _start_test_mcp_server() -> subprocess.Popen | None:
    """以独立端口启动指向测试库的 MCP 服务，保证与测试库数据一致。"""
    if _port_open("127.0.0.1", TEST_MCP_PORT):
        return None
    server_dir = Path(__file__).resolve().parents[2] / "mcp-server"
    if not (server_dir / "server.py").exists():
        return None
    env = os.environ.copy()
    env.update(
        {
            "DATABASE_URL": "postgresql://xiaoke:xiaoke@localhost:5432/xiaoke_cs_test",
            "MCP_SERVER_HOST": "127.0.0.1",
            "MCP_SERVER_PORT": str(TEST_MCP_PORT),
            "AI_FAKE": "1",
            "ARK_API_KEY": "",
            "EMBEDDING_DIM": os.environ.get("EMBEDDING_DIM", "2048"),
        }
    )
    proc = subprocess.Popen(
        [sys.executable, "server.py"],
        cwd=str(server_dir),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 20
    while time.time() < deadline:
        if _port_open("127.0.0.1", TEST_MCP_PORT):
            return proc
        if proc.poll() is not None:
            return None
        time.sleep(0.3)
    proc.terminate()
    return None


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def prepared_db():
    await _ensure_test_db()
    await _prepare_schema_and_seed()
    try:
        import redis.asyncio as aioredis

        r = aioredis.from_url("redis://localhost:6379/1")
        await r.flushdb()
        await r.aclose()
    except Exception:
        pass
    yield
    await engine.dispose()


@pytest_asyncio.fixture(loop_scope="session")
async def clean_db(prepared_db):
    """每个需要干净数据的测试前重置种子与检查点。"""
    os.environ["FORCE_RESEED"] = "1"
    await seed_module.seed()
    try:
        import redis.asyncio as aioredis

        r = aioredis.from_url("redis://localhost:6379/1")
        await r.flushdb()
        await r.aclose()
    except Exception:
        pass
    yield
    from app.services import handoff

    await handoff.close_redis()


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def ai_runtime(prepared_db):
    proc = _start_test_mcp_server()
    if not _port_open("127.0.0.1", TEST_MCP_PORT):
        pytest.skip("MCP 测试服务启动失败，跳过 AI 集成测试")
    from app.ai.graph import runtime

    try:
        await runtime.startup()
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"MCP 服务不可用，跳过 AI 集成测试: {exc}")
    yield runtime
    await runtime.shutdown()
    if proc is not None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
