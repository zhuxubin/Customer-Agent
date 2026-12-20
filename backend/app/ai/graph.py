"""LangGraph 编排：agent ↔ tools 循环，状态由 AsyncPostgresSaver 按 Session ID 托管。"""
from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from psycopg_pool import AsyncConnectionPool

from app.ai.llm import build_chat_model
from app.ai.mcp_client import McpRegistry
from app.ai.prompts import SYSTEM_PROMPT
from app.ai.tools import build_local_tools
from app.core.config import settings

logger = logging.getLogger(__name__)


def build_graph(model: Any, tools: list[Any], checkpointer: Any) -> Any:
    tool_node = ToolNode(tools)
    bound_model = model.bind_tools(tools)

    async def call_model(state: MessagesState, config: RunnableConfig) -> dict[str, Any]:
        messages = [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        response = await bound_model.ainvoke(messages, config)
        return {"messages": [response]}

    builder = StateGraph(MessagesState)
    builder.add_node("agent", call_model)
    builder.add_node("tools", tool_node)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)


class AiRuntime:
    def __init__(self) -> None:
        self.registry = McpRegistry()
        self.model: Any = None
        self.graph: Any = None
        self.checkpointer: Any = None
        self._pool: AsyncConnectionPool | None = None

    async def startup(self) -> None:
        await self.registry.init()
        self.model = build_chat_model()
        tools = self.registry.agent_tools(build_local_tools())
        self._pool = AsyncConnectionPool(
            conninfo=settings.psycopg_dsn,
            min_size=1,
            max_size=10,
            open=False,
            kwargs={"autocommit": True, "prepare_threshold": 0},
        )
        await self._pool.open()
        self.checkpointer = AsyncPostgresSaver(self._pool)
        await self.checkpointer.setup()
        self.graph = build_graph(self.model, tools, self.checkpointer)
        logger.info("AI runtime ready (fake=%s, tools=%d)", settings.use_fake_ai, len(tools))

    async def shutdown(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None


runtime = AiRuntime()
