"""转人工交接摘要：把对话记录与订单上下文压缩成 3~5 句中文。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.prompts import SUMMARY_PROMPT
from app.core.config import settings
from app.models import Message, Session
from app.services.catalog import load_orders

_ROLE_LABELS = {"customer": "客户", "ai": "小禾", "agent": "人工客服", "system": "系统"}


def _text_of(blocks: list | None) -> str:
    if not blocks:
        return ""
    parts = [str(b.get("text", "")) for b in blocks if b.get("type") == "text"]
    return " ".join(p for p in parts if p).strip()


async def summarize_session(
    db: AsyncSession, session: Session, reason: str = "", source: str = "customer"
) -> str:
    messages = (
        await db.execute(
            select(Message)
            .where(Message.session_id == session.id)
            .order_by(Message.id.desc())
            .limit(16)
        )
    ).scalars().all()
    messages = list(reversed(messages))
    lines = []
    last_customer_text = ""
    for m in messages:
        text = _text_of(m.blocks)
        if not text:
            continue
        if m.sender_type == "customer":
            last_customer_text = text
        lines.append(f"{_ROLE_LABELS.get(m.sender_type, m.sender_type)}：{text}")
    orders = await load_orders(db, session.customer_id)
    order_desc = "；".join(
        f"订单尾号{o['order_no_tail']}（{o['status_label']}，"
        f"{o['item']['product_name'] if o.get('item') else '商品'}，实付 ¥{o['paid_amount']}）"
        for o in orders
    )

    if settings.use_fake_ai:
        parts = []
        if last_customer_text:
            parts.append(f"客户最近反馈：{last_customer_text[:80]}")
        else:
            parts.append("客户发起人工咨询")
        if reason:
            parts.append(f"转人工原因：{reason[:80]}")
        parts.append(f"近期订单：{order_desc or '无'}")
        return "；".join(parts) + "。"

    from langchain_openai import ChatOpenAI

    llm = ChatOpenAI(
        model=settings.ARK_CHAT_MODEL,
        api_key=settings.ARK_API_KEY,
        base_url=settings.ARK_BASE_URL,
        temperature=0.2,
        timeout=30,
    )
    prompt = SUMMARY_PROMPT.format(
        conversation="\n".join(lines) if lines else "（暂无对话）",
        orders=order_desc or "无",
    )
    resp = await llm.ainvoke(prompt)
    content = resp.content if isinstance(resp.content, str) else str(resp.content)
    return content.strip() or "客户申请人工服务，请查看历史对话了解详情。"
