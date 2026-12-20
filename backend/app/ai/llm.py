from __future__ import annotations

from langchain_core.language_models.chat_models import BaseChatModel

from app.core.config import settings


def build_chat_model() -> BaseChatModel:
    """构建对话模型：优先火山方舟 Ark（OpenAI 兼容）；未配置密钥时退化为内置规则假模型。"""
    if settings.use_fake_ai:
        from app.ai.fake_model import FakeAgentModel

        return FakeAgentModel()
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=settings.ARK_CHAT_MODEL,
        api_key=settings.ARK_API_KEY,
        base_url=settings.ARK_BASE_URL,
        temperature=0.3,
        timeout=60,
    )
