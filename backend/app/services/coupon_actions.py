"""卡片上的领券动作：客户点击即为确认，直接调用 MCP 写工具并更新卡片。"""
from __future__ import annotations

import copy
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.context import current_customer_id
from app.ai.graph import runtime
from app.models import Message, Session
from app.realtime.hub import hub
from app.services.messages import update_message_blocks


def _patch_coupon_blocks(
    blocks: list[dict[str, Any]], coupon_id: int, coupon_state: dict[str, Any]
) -> list[dict[str, Any]]:
    new_blocks = copy.deepcopy(blocks or [])
    if not coupon_state.get("claimed"):
        return new_blocks
    for block in new_blocks:
        if block.get("type") != "card":
            continue
        card = block.get("card") or {}
        if card.get("type") == "product":
            coupon = card.get("coupon")
            if coupon and coupon.get("id") == coupon_id:
                for key in ("claimed", "claimed_at", "expires_at"):
                    if key in coupon_state:
                        coupon[key] = coupon_state[key]
                for action in card.get("actions") or []:
                    if action.get("action") == "claim_coupon" and action.get("coupon_id") == coupon_id:
                        action.clear()
                        action.update(
                            {"action": "noop", "label": "已领取 ✓", "style": "warm", "disabled": True}
                        )
        elif card.get("type") == "coupon":
            for coupon in card.get("coupons") or []:
                if coupon.get("id") == coupon_id:
                    for key in ("claimed", "claimed_at", "expires_at"):
                        if key in coupon_state:
                            coupon[key] = coupon_state[key]
        elif card.get("type") == "product_list":
            for item in card.get("products") or []:
                coupon = item.get("coupon")
                if coupon and coupon.get("id") == coupon_id:
                    for key in ("claimed", "claimed_at", "expires_at"):
                        if key in coupon_state:
                            coupon[key] = coupon_state[key]
                    if coupon_state.get("claimed"):
                        item["price"] = (item.get("product") or {}).get("sale_price")
                        item["price_label"] = "价格"
    return new_blocks


async def handle_claim_coupon(
    db: AsyncSession, session: Session, message_id: int, coupon_id: int
) -> None:
    customer_id = session.customer_id
    token = current_customer_id.set(customer_id)
    try:
        result = await runtime.registry.call_write_tool("claim_coupon", {"coupon_id": coupon_id})
    finally:
        current_customer_id.reset(token)

    message = await db.get(Message, message_id)
    coupon = result.get("coupon")
    if not message or message.session_id != session.id or not coupon:
        await hub.publish(
            {
                "type": "toast",
                "data": {
                    "session_id": session.id,
                    "text": result.get("error") or "领取失败，请稍后再试",
                },
            },
            user_ids=[customer_id],
        )
        return

    if coupon.get("claimed"):
        blocks = _patch_coupon_blocks(message.blocks or [], coupon_id, coupon)
        await update_message_blocks(db, message, blocks)
        await hub.publish(
            {"type": "user.data_updated", "data": {"scope": "coupons"}},
            user_ids=[customer_id],
        )

    toast_text = result.get("error") or f"已领取{coupon.get('title', '优惠券')}，可在「我的优惠券」查看"
    await hub.publish(
        {"type": "toast", "data": {"session_id": session.id, "text": toast_text}},
        user_ids=[customer_id],
    )
