"""Langfuse 可观测性：为真实模型的对话链挂载 LangChain CallbackHandler。

仅当 LANGFUSE_ENABLED=true、密钥齐全且使用真实模型时启用；
初始化失败或服务不可用时静默降级为 no-op，绝不影响对话。
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: Any = None
_public_key: str | None = None
_initialized = False


def init_observability() -> None:
    """应用启动时调用一次：校验配置与连通性，失败则保持关闭。"""
    global _client, _public_key, _initialized
    if _initialized:
        return
    _initialized = True

    if not settings.use_langfuse:
        logger.info(
            "Langfuse tracing disabled (LANGFUSE_ENABLED=%s, fake_ai=%s)",
            settings.LANGFUSE_ENABLED,
            settings.use_fake_ai,
        )
        return

    try:
        from langfuse import Langfuse
        from langfuse.langchain import CallbackHandler
    except Exception as exc:  # SDK 未安装等情况
        logger.warning("Langfuse SDK unavailable, tracing disabled: %s", exc)
        return

    public_key = settings.LANGFUSE_PUBLIC_KEY.strip()
    try:
        client = Langfuse(
            public_key=public_key,
            secret_key=settings.LANGFUSE_SECRET_KEY.strip(),
            host=settings.LANGFUSE_HOST.strip(),
        )
    except Exception as exc:
        logger.warning("Langfuse init failed, tracing disabled: %s", exc)
        return

    try:
        authenticated = client.auth_check()
    except Exception as exc:
        logger.warning(
            "Langfuse unreachable at %s, tracing disabled: %s",
            settings.LANGFUSE_HOST,
            exc,
        )
        _safe_shutdown(client)
        return

    if not authenticated:
        logger.warning(
            "Langfuse auth check failed at %s, tracing disabled",
            settings.LANGFUSE_HOST,
        )
        _safe_shutdown(client)
        return

    try:
        # 先验证 handler 可构造，再记为启用
        CallbackHandler(public_key=public_key)
    except Exception as exc:
        logger.warning("Langfuse callback init failed, tracing disabled: %s", exc)
        _safe_shutdown(client)
        return

    _client = client
    _public_key = public_key
    logger.info("Langfuse tracing enabled -> %s", settings.LANGFUSE_HOST)


def get_langfuse_handler(trace_id: str | None = None) -> Any | None:
    """每个回合返回新的 CallbackHandler，并显式指定 trace_id 保证是独立 Trace。"""
    if not _initialized:
        init_observability()
    if _client is None or _public_key is None:
        return None
    try:
        from langfuse.langchain import CallbackHandler

        trace_context = {"trace_id": trace_id} if trace_id else None
        return CallbackHandler(public_key=_public_key, trace_context=trace_context)
    except Exception as exc:
        logger.warning("Langfuse callback init failed, continuing untraced: %s", exc)
        return None


@contextmanager
def trace_turn(
    *,
    session_id: int | str,
    customer_id: int | str,
    trace_name: str,
    trace_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    tags: list[str] | None = None,
) -> Iterator[Any | None]:
    """为一个客户回合建立 Trace 级属性，并产出可传给 LangGraph 的 callback handler。

    Langfuse 未启用或上下文建立失败时产出 None，调用方无需分支处理。
    """
    handler = get_langfuse_handler(trace_id=trace_id)
    if handler is None:
        yield None
        return

    cm: Any = None
    try:
        from langfuse import propagate_attributes

        cm = propagate_attributes(
            session_id=str(session_id),
            user_id=str(customer_id),
            trace_name=trace_name,
            metadata=metadata or {},
            tags=tags or [],
        )
        cm.__enter__()
    except Exception as exc:
        logger.warning("Langfuse trace context setup failed, continuing untraced: %s", exc)
        yield None
        return

    try:
        yield handler
    finally:
        try:
            cm.__exit__(None, None, None)
        except Exception as exc:
            logger.warning("Langfuse trace context teardown failed: %s", exc)


def flush_langfuse() -> None:
    if _client is None:
        return
    try:
        _client.flush()
    except Exception as exc:
        logger.warning("Langfuse flush failed: %s", exc)


def shutdown_langfuse() -> None:
    global _client, _public_key
    if _client is not None:
        _safe_shutdown(_client)
    _client = None
    _public_key = None


def _safe_shutdown(client: Any) -> None:
    try:
        client.flush()
        client.shutdown()
    except Exception as exc:
        logger.warning("Langfuse shutdown failed: %s", exc)
