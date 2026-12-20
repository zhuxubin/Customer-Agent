"""后端图内的本地工具：转人工（handoff_to_human）与写操作预确认（request_aftersale）。"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from langchain_core.tools import StructuredTool
from langgraph.types import interrupt
from sqlalchemy import select

from app.ai.context import current_customer_id, current_session_id
from app.db.session import SessionLocal
from app.models import Aftersale, Order, OrderItem, Product, ProductSku, Session, User
from app.services.cards import AFTERSALE_REASONS
from app.services.catalog import AFTERSALE_TYPE_LABELS, load_orders

logger = logging.getLogger(__name__)


def _dump(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False)


def normalize_size_title(raw: str | None) -> str:
    raw = (raw or "").strip()
    match = re.fullmatch(r"(?:换为|换成|改为|换)?\s*([A-Za-z]+|[0-9]+)\s*码?", raw)
    if match:
        return f"{match.group(1).upper()} 码"
    return raw


def short_sku_options(titles: list[str]) -> list[str]:
    options: list[str] = []
    for title in titles:
        match = re.search(r"/\s*([A-Za-z0-9]+)\s*码", title)
        options.append(f"{match.group(1).upper()} 码" if match else title)
    return options


async def _build_pending_aftersale(
    customer_id: int, order_id: int, target_title: str, reason: str, type: str, quantity: int
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """返回 (pending_payload, error_result)。"""
    if type not in AFTERSALE_TYPE_LABELS:
        return None, {"error": f"不支持的售后类型：{type}"}
    async with SessionLocal() as db:
        order = await db.scalar(
            select(Order).where(Order.id == order_id, Order.customer_id == customer_id)
        )
        if not order:
            return None, {"error": "订单不存在或无权操作"}
        existing = await db.scalar(
            select(Aftersale).where(
                Aftersale.order_id == order_id, Aftersale.status == "pending_review"
            )
        )
        if existing:
            return None, {"error": "该订单已有处理中的售后申请"}
        item_row = (
            await db.execute(
                select(OrderItem, Product.image_key)
                .join(Product, Product.id == OrderItem.product_id, isouter=True)
                .where(OrderItem.order_id == order_id)
                .order_by(OrderItem.id)
                .limit(1)
            )
        ).first()
        if not item_row:
            return None, {"error": "订单没有可售后的商品"}
        item, image_key = item_row
        skus = (
            await db.execute(
                select(ProductSku)
                .where(ProductSku.product_id == item.product_id)
                .order_by(ProductSku.id)
            )
        ).scalars().all()
        allowed_targets = short_sku_options([s.title for s in skus])
        normalized_target = normalize_size_title(target_title) if type == "exchange" else None
        if type == "exchange" and allowed_targets:
            if normalized_target not in allowed_targets:
                normalized_target = next(
                    (t for t in allowed_targets if t != short_sku_options([item.sku_title])[0]),
                    allowed_targets[0],
                )
        pending = {
            "kind": "aftersale_confirm",
            "order_id": order.id,
            "order_no_tail": order.order_no[-4:],
            "item": {
                "product_name": item.product_name,
                "sku_title": item.sku_title,
                "quantity": item.quantity,
                "image_key": image_key or "food",
            },
            "original_title": item.sku_title,
            "target_title": normalized_target,
            "reason": reason or AFTERSALE_REASONS[0],
            "quantity": max(1, quantity),
            "type": type,
            "type_label": AFTERSALE_TYPE_LABELS.get(type, type),
            "allowed_targets": allowed_targets,
            "allowed_reasons": AFTERSALE_REASONS,
            "item_id": item.id,
        }
        return pending, None


async def _request_aftersale(
    order_id: int,
    target_title: str = "M 码",
    reason: str = "尺码偏小",
    type: str = "exchange",
    quantity: int = 1,
) -> str:
    """（写操作，需客户确认）为客户订单发起换货 exchange / 退货 return / 退款 refund 申请。
    调用后会向客户展示确认卡片，客户点击确认后才会真正提交；只有客户明确表达售后诉求时才调用。"""
    customer_id = current_customer_id.get()
    pending, error = await _build_pending_aftersale(
        customer_id, order_id, target_title, reason, type, quantity
    )
    if error:
        return _dump({"error": error["error"]})

    while True:
        resume_value = interrupt(pending)
        if not isinstance(resume_value, dict):
            resume_value = {"decision": "confirm"}
        decision = resume_value.get("decision", "confirm")
        if decision == "modify":
            new_target = resume_value.get("target_title") or pending["target_title"]
            new_reason = resume_value.get("reason") or pending["reason"]
            updated, error = await _build_pending_aftersale(
                customer_id, order_id, new_target or "", new_reason, type, quantity
            )
            if error:
                return _dump({"error": error["error"]})
            pending = updated
            continue
        if decision != "confirm":
            return _dump({"cancelled": True, "message": "客户取消或未确认"})
        break

    from app.ai.graph import runtime

    result = await runtime.registry.call_write_tool(
        "create_aftersale",
        {
            "order_id": order_id,
            "type": type,
            "reason": pending["reason"],
            "target_title": pending["target_title"],
            "quantity": quantity,
        },
    )
    return _dump(result)


request_aftersale_tool = StructuredTool.from_function(
    coroutine=_request_aftersale,
    name="request_aftersale",
    description=(
        "（写操作，需客户确认）为客户订单发起换货/退货/退款申请。"
        "参数：order_id 订单ID；type 取 exchange|return|refund；"
        "target_title 换货目标规格（如「M 码」）；reason 原因；quantity 数量。"
        "调用后会向客户展示确认卡片，客户确认后才真正提交。"
    ),
)


async def _handoff_to_human(reason: str = "") -> str:
    """当客户明确要求人工客服、投诉、需要修改地址/放驿站等人工跟进事项，或你无法处理时调用，将会话转入人工坐席排队。"""
    session_id = current_session_id.get()
    async with SessionLocal() as db:
        session = await db.get(Session, session_id)
        if not session:
            return _dump({"ok": False, "error": "会话不存在"})
        from app.services import handoff

        result = await handoff.start_handoff(db, session, reason=reason or "AI 判定需要人工", source="ai")
    return _dump({"ok": True, **result})


handoff_to_human_tool = StructuredTool.from_function(
    coroutine=_handoff_to_human,
    name="handoff_to_human",
    description="将会话转入人工客服排队。参数 reason：转人工原因。当客户要求人工、投诉或需要人工跟进（改地址、放驿站等）时调用。",
)


def build_local_tools() -> list[StructuredTool]:
    return [request_aftersale_tool, handoff_to_human_tool]
