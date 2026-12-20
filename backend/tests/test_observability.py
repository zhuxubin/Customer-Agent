from app.ai.observability import (
    flush_langfuse,
    get_langfuse_handler,
    shutdown_langfuse,
    trace_turn,
)
from app.core.config import settings


def test_langfuse_disabled_in_tests():
    # 测试环境 AI_FAKE=1，即使 .env 开启 LANGFUSE_ENABLED 也应禁用
    assert settings.use_fake_ai is True
    assert settings.use_langfuse is False
    assert get_langfuse_handler() is None


def test_trace_turn_is_noop_when_disabled():
    with trace_turn(
        session_id=1,
        customer_id=1,
        trace_name="chat.turn",
        trace_id="0" * 32,
        metadata={"user_text": "你好"},
        tags=["env:local"],
    ) as handler:
        assert handler is None
    # 未启用时 flush / shutdown 应安全无副作用
    flush_langfuse()
    shutdown_langfuse()
