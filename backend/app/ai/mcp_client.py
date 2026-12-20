"""接入 MCP 工具集：通过 langchain-mcp-adapters 加载工具，并在调用时注入客户身份。"""
from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, create_model

from app.ai.context import current_customer_id
from app.core.config import settings

logger = logging.getLogger(__name__)

READ_TOOL_NAMES = {
    "search_products",
    "get_product_detail",
    "list_coupons",
    "list_orders",
    "get_order_detail",
    "get_logistics",
    "list_aftersales",
    "get_aftersale",
    "search_knowledge",
}
WRITE_TOOL_NAMES = {"create_aftersale", "claim_coupon"}


def parse_tool_result(content: Any) -> dict[str, Any]:
    """解析 LangChain ToolMessage.content / MCP 工具返回值为 dict。"""
    if isinstance(content, dict):
        return content
    if isinstance(content, list):
        texts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text":
                    texts.append(str(item.get("text", "")))
                elif "text" in item:
                    texts.append(str(item["text"]))
            elif isinstance(item, str):
                texts.append(item)
        content = "".join(texts)
    if isinstance(content, str):
        try:
            data = json.loads(content)
            return data if isinstance(data, dict) else {"data": data}
        except Exception:
            return {"text": content}
    return {}


def _strip_customer_id_schema(tool: StructuredTool) -> tuple[Any, bool]:
    """从工具参数 schema 中移除 customer_id（由后端注入，LLM 不可指定）。"""
    schema = getattr(tool, "args_schema", None)
    if schema is None:
        return None, False
    if isinstance(schema, dict):
        props = schema.get("properties") or {}
        if "customer_id" not in props:
            return schema, False
        new_schema = dict(schema)
        new_schema["properties"] = {k: v for k, v in props.items() if k != "customer_id"}
        if "required" in new_schema:
            new_schema["required"] = [r for r in new_schema["required"] if r != "customer_id"]
        return new_schema, True
    if isinstance(schema, type) and issubclass(schema, BaseModel):
        fields = schema.model_fields
        if "customer_id" not in fields:
            return schema, False
        new_fields: dict[str, Any] = {}
        for name, info in fields.items():
            if name == "customer_id":
                continue
            default = ... if info.is_required() else info.default
            new_fields[name] = (info.annotation, default)
        return create_model(f"{tool.name}_args", **new_fields), True
    return schema, False


def _wrap_tool(tool: StructuredTool) -> StructuredTool:
    new_schema, has_customer_id = _strip_customer_id_schema(tool)

    async def _call(**kwargs: Any) -> Any:
        if has_customer_id:
            kwargs["customer_id"] = current_customer_id.get()
        return await tool.ainvoke(kwargs)

    return StructuredTool.from_function(
        coroutine=_call,
        name=tool.name,
        description=tool.description or tool.name,
        args_schema=new_schema,
    )


class McpRegistry:
    def __init__(self) -> None:
        self._client: Any = None
        self.tools: dict[str, StructuredTool] = {}
        self.read_tools: list[StructuredTool] = []
        self.write_tools: dict[str, StructuredTool] = {}

    async def init(self) -> None:
        import asyncio

        from langchain_mcp_adapters.client import MultiServerMCPClient

        self._client = MultiServerMCPClient(
            {
                "xiaoke": {
                    "transport": "streamable_http",
                    "url": settings.MCP_SERVER_URL,
                }
            }
        )
        raw_tools = None
        last_error: Exception | None = None
        for attempt in range(8):
            try:
                raw_tools = await self._client.get_tools()
                break
            except Exception as exc:  # MCP 服务可能稍后才就绪
                last_error = exc
                logger.warning("connect MCP failed (attempt %d): %s", attempt + 1, exc)
                await asyncio.sleep(2)
        if raw_tools is None:
            raise RuntimeError(f"无法连接 MCP 服务 {settings.MCP_SERVER_URL}: {last_error}")
        for raw in raw_tools:
            wrapped = _wrap_tool(raw)
            self.tools[wrapped.name] = wrapped
            if wrapped.name in WRITE_TOOL_NAMES:
                self.write_tools[wrapped.name] = wrapped
            else:
                self.read_tools.append(wrapped)
        logger.info("loaded MCP tools: %s", sorted(self.tools.keys()))

    def agent_tools(self, local_tools: list[StructuredTool]) -> list[StructuredTool]:
        return [*self.read_tools, *local_tools]

    async def call_write_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        tool = self.write_tools.get(name)
        if not tool:
            return {"error": f"未找到写工具：{name}"}
        result = await tool.ainvoke(args)
        return parse_tool_result(result)
