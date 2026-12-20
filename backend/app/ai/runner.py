"""一轮对话的执行器：驱动 LangGraph、流式推送、生成卡片并持久化消息。"""
from __future__ import annotations

import asyncio
import logging
import re
import uuid
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage
from langgraph.types import Command
from sqlalchemy import select

from app.ai.consult import (
    clarify_options_for_text,
    not_found_options_for_text,
    should_show_product_list,
)
from app.ai.context import current_customer_id, current_session_id
from app.ai.graph import runtime
from app.ai.mcp_client import parse_tool_result
from app.ai.observability import trace_turn
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import Message, Session
from app.realtime.hub import hub
from app.services.cards import (
    build_aftersale_confirm_card,
    build_aftersale_progress_card,
    build_coupon_card,
    build_logistics_card,
    build_orders_card,
    build_product_card,
    build_product_list_card,
    build_size_table_card,
)
from app.services.messages import (
    add_message,
    add_system_message,
    push_session_update,
    update_message_blocks,
)

logger = logging.getLogger(__name__)

_locks: dict[int, asyncio.Lock] = {}


def _lock(session_id: int) -> asyncio.Lock:
    lock = _locks.get(session_id)
    if lock is None:
        lock = asyncio.Lock()
        _locks[session_id] = lock
    return lock


def _chunk_text(message: Any) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            str(part.get("text", ""))
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def _turn_tool_results(turn: list[Any]) -> list[tuple[str, dict[str, Any]]]:
    results: list[tuple[str, dict[str, Any]]] = []
    for message in turn:
        if isinstance(message, ToolMessage):
            results.append((message.name or "", parse_tool_result(message.content)))
    return results


def _build_card_from_tools(
    turn: list[Any], user_text: str
) -> tuple[dict[str, Any] | None, list[str]]:
    card: dict[str, Any] | None = None
    product_data: dict[str, Any] | None = None
    names: list[str] = []
    for name, result in _turn_tool_results(turn):
        names.append(name)
        if name == "search_products":
            products = result.get("products") or []
            if products:
                product_data = products[0]
                if should_show_product_list(user_text, products):
                    card = build_product_list_card(products)
                else:
                    card = build_product_card(
                        product_data,
                        note=product_data.get("subtitle") or None,
                    )
        elif name == "get_product_detail":
            product = result.get("product")
            if product:
                product_data = product
                card = build_product_card(product, note=product.get("subtitle") or None)
        elif name == "list_coupons":
            card = build_coupon_card(result.get("coupons") or [])
        elif name == "list_orders":
            card = build_orders_card(result.get("orders") or [])
        elif name == "get_order_detail":
            order = result.get("order")
            if order:
                card = build_orders_card([order])
        elif name == "get_logistics":
            logistics = result.get("logistics")
            if logistics and result.get("order"):
                card = build_logistics_card(result["order"], logistics)
        elif name == "list_aftersales":
            aftersales = result.get("aftersales") or []
            if aftersales:
                card = build_aftersale_progress_card(aftersales[0])
        elif name == "get_aftersale":
            aftersale = result.get("aftersale")
            if aftersale:
                card = build_aftersale_progress_card(aftersale)
        elif name in ("request_aftersale", "create_aftersale"):
            aftersale = result.get("aftersale")
            if aftersale:
                card = build_aftersale_progress_card(aftersale)
        elif name == "claim_coupon":
            coupon = result.get("coupon")
            if coupon:
                card = build_coupon_card([coupon])
    if (
        card
        and card.get("type") == "product"
        and product_data
        and re.search(r"量胸围|怎么量|尺码表", user_text or "")
    ):
        card = build_size_table_card(product_data)
    return card, names


def _suggestions(
    card: dict[str, Any] | None,
    user_text: str,
    tool_names: list[str],
    assistant_text: str = "",
) -> list[str]:
    if card:
        card_type = card.get("type")
        if card_type == "product":
            if (card.get("product") or {}).get("size_chart"):
                return ["怎么量胸围？", "尺码不合适能换吗？"]
            return ["要怎么选规格？", "适合多大的宠物？"]
        if card_type == "product_list":
            return ["怎么挑选？", "转人工"]
        if card_type == "logistics":
            return ["能改地址吗？", "可以放驿站吗？"]
        if card_type == "coupon":
            return ["胸背带尺码怎么选？"]
        if card_type == "aftersale_progress":
            return ["查看售后进度", "转人工"]
        if card_type == "orders":
            return []
    if "search_knowledge" in tool_names and re.search(r"换|退|规则", user_text or ""):
        return ["申请换货", "查看售后进度"]
    if re.search(r"地址|驿站", user_text or ""):
        return ["转人工"]
    clarify_options = clarify_options_for_text(assistant_text)
    if clarify_options:
        return clarify_options
    not_found_options = not_found_options_for_text(assistant_text)
    if not_found_options:
        return not_found_options
    if not tool_names:
        return ["查物流", "商品咨询", "申请换货", "转人工"]
    return []


def _assistant_blocks(
    text: str, card: dict[str, Any] | None, suggestions: list[str]
) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    if text:
        blocks.append({"type": "text", "text": text})
    if card:
        blocks.append({"type": "card", "card": card})
    if suggestions:
        blocks.append({"type": "suggest", "items": suggestions})
    return blocks


def _extract_interrupts(raw: Any) -> list[Any]:
    items = raw if isinstance(raw, (list, tuple)) else [raw]
    out: list[Any] = []
    for item in items:
        out.append(item.value if hasattr(item, "value") else item)
    return out


def _replace_card_in_blocks(old_blocks: list[dict[str, Any]], new_card: dict[str, Any]) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    replaced = False
    for block in old_blocks or []:
        if block.get("type") == "card" and not replaced:
            blocks.append({"type": "card", "card": new_card})
            replaced = True
        else:
            blocks.append(block)
    if not replaced:
        blocks.append({"type": "card", "card": new_card})
    return blocks


async def process_user_message(session_id: int, text: str) -> None:
    """客户侧发给 AI 的一条新消息：更新标题 → 驱动 LangGraph。"""
    async with _lock(session_id):
        async with SessionLocal() as db:
            session = await db.get(Session, session_id)
            if not session:
                return
            customer_id = session.customer_id
            if session.title in ("", "新咨询"):
                session.title = text[:15]
                await db.commit()
                await db.refresh(session)
                await push_session_update(db, session)
        c_token = current_customer_id.set(customer_id)
        s_token = current_session_id.set(session_id)
        try:
            await _run_graph(
                session_id,
                customer_id,
                {"messages": [HumanMessage(content=text)]},
                user_text=text,
            )
        finally:
            current_customer_id.reset(c_token)
            current_session_id.reset(s_token)


async def resume_confirmation(session_id: int, resume_value: dict[str, Any]) -> None:
    """客户在确认卡片上点击确认/修改：以 Command(resume=...) 恢复图执行。"""
    async with _lock(session_id):
        async with SessionLocal() as db:
            session = await db.get(Session, session_id)
            if not session:
                return
            customer_id = session.customer_id
        c_token = current_customer_id.set(customer_id)
        s_token = current_session_id.set(session_id)
        try:
            await _run_graph(
                session_id,
                customer_id,
                Command(resume=resume_value),
                user_text="",
                card_message_id=resume_value.get("message_id"),
                is_resume=True,
            )
        finally:
            current_customer_id.reset(c_token)
            current_session_id.reset(s_token)


async def _run_graph(
    session_id: int,
    customer_id: int,
    graph_input: Any,
    *,
    user_text: str = "",
    card_message_id: int | None = None,
    is_resume: bool = False,
) -> None:
    graph = runtime.graph
    thread_config = {"configurable": {"thread_id": str(session_id)}}
    deltas: list[str] = []
    interrupts: list[Any] = []

    metadata: dict[str, Any] = {
        "customer_id": customer_id,
        "session_id": session_id,
        "turn_kind": "resume" if is_resume else "message",
    }
    if user_text:
        metadata["user_text"] = user_text
    if is_resume:
        resume_value = getattr(graph_input, "resume", None)
        if isinstance(resume_value, dict) and resume_value.get("decision"):
            metadata["resume_decision"] = resume_value.get("decision")
    tags = ["env:local", f"model:{settings.ARK_CHAT_MODEL}"]

    try:
        with trace_turn(
            session_id=session_id,
            customer_id=customer_id,
            trace_name="chat.resume" if is_resume else "chat.turn",
            trace_id=uuid.uuid4().hex,
            metadata=metadata,
            tags=tags,
        ) as handler:
            run_config = dict(thread_config)
            if handler is not None:
                run_config["callbacks"] = [handler]
            async for mode, chunk in graph.astream(
                graph_input, config=run_config, stream_mode=["messages", "updates"]
            ):
                if mode == "messages":
                    message, _meta = chunk
                    if isinstance(message, AIMessageChunk):
                        piece = _chunk_text(message)
                        if piece:
                            deltas.append(piece)
                            await hub.publish(
                                {
                                    "type": "ai.delta",
                                    "data": {"session_id": session_id, "delta": piece},
                                },
                                user_ids=[customer_id],
                            )
                elif mode == "updates":
                    if isinstance(chunk, dict) and "__interrupt__" in chunk:
                        interrupts.extend(_extract_interrupts(chunk["__interrupt__"]))
    except Exception:
        logger.exception("AI graph failed for session %s", session_id)
        await hub.publish(
            {
                "type": "ai.failed",
                "data": {
                    "session_id": session_id,
                    "message": "小禾暂时无法回答，你可以稍后再试或转人工",
                },
            },
            user_ids=[customer_id],
        )
        return

    state = await graph.aget_state(thread_config)
    state_messages: list[Any] = list(state.values.get("messages", []))
    if not interrupts:
        for task in getattr(state, "tasks", ()) or ():
            for intr in getattr(task, "interrupts", ()) or ():
                interrupts.append(intr.value if hasattr(intr, "value") else intr)

    last_human_idx = -1
    for i in range(len(state_messages) - 1, -1, -1):
        if isinstance(state_messages[i], HumanMessage):
            last_human_idx = i
            break
    turn = state_messages[last_human_idx + 1 :] if last_human_idx >= 0 else state_messages

    async with SessionLocal() as db:
        session = await db.get(Session, session_id)
        if not session:
            return

        if interrupts:
            pending = interrupts[0] if isinstance(interrupts[0], dict) else {}
            await _handle_interrupt(db, session, pending, card_message_id)
            return

        ai_texts = [
            _chunk_text(m).strip()
            for m in turn
            if isinstance(m, AIMessage) and _chunk_text(m).strip()
        ]
        text = ai_texts[-1] if ai_texts else "".join(deltas).strip()
        card, tool_names = _build_card_from_tools(turn, user_text)
        if card and (clarify_options_for_text(text) or not_found_options_for_text(text)):
            card = None
        suggestions = _suggestions(card, user_text, tool_names, text)
        if not text and not card:
            text = "抱歉，我暂时没有查到相关信息，可以换个说法再问我，或转人工帮你处理。"

        if card_message_id and card and card.get("type") == "aftersale_progress":
            old = await db.get(Message, card_message_id)
            if old and old.session_id == session.id:
                await update_message_blocks(
                    db, old, _replace_card_in_blocks(old.blocks or [], card)
                )
            await add_system_message(
                db, session, f"{card.get('type_label', '售后')}申请已提交"
            )
            await hub.publish(
                {"type": "user.data_updated", "data": {"scope": "orders"}},
                user_ids=[session.customer_id],
            )
        elif "request_aftersale" in tool_names or "create_aftersale" in tool_names:
            await hub.publish(
                {"type": "user.data_updated", "data": {"scope": "orders"}},
                user_ids=[session.customer_id],
            )

        blocks = _assistant_blocks(text, card, suggestions)
        await add_message(db, session, "ai", blocks)


async def _handle_interrupt(
    db: Any,
    session: Session,
    pending: dict[str, Any],
    card_message_id: int | None,
) -> None:
    if pending.get("kind") == "aftersale_confirm":
        card = build_aftersale_confirm_card(pending)
        blocks = [
            {"type": "text", "text": "请核对换货信息，确认后再提交。"},
            {"type": "card", "card": card},
        ]
        if card_message_id:
            old = await db.get(Message, card_message_id)
            if old and old.session_id == session.id:
                await update_message_blocks(db, old, blocks)
                await hub.publish(
                    {
                        "type": "toast",
                        "data": {"session_id": session.id, "text": "已修改，请核对后提交"},
                    },
                    user_ids=[session.customer_id],
                )
                return
        await add_message(db, session, "ai", blocks)
        return

    # 未知中断类型：兜底提示，避免前端无反馈
    await add_message(
        db, session, "ai", [{"type": "text", "text": "请按页面提示继续操作。"}]
    )
