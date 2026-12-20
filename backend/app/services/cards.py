"""把业务数据组装成前端可渲染的 Card 结构（card.type 共 7 种）。"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo("Asia/Shanghai")

AFTERSALE_REASONS = ["尺码偏小", "选错规格", "需要更大活动空间"]


def short_size_title(title: str | None) -> str | None:
    """把完整规格标题（如「海湾蓝 / L 码」）收敛为尺码短标题「L 码」。"""
    if not title:
        return title
    match = re.search(r"([A-Za-z0-9]+)\s*码", title)
    return f"{match.group(1).upper()} 码" if match else title


def friendly_time(dt: datetime | str | None) -> str:
    if not dt:
        return ""
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt)
        except ValueError:
            return dt
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=SHANGHAI)
    local = dt.astimezone(SHANGHAI)
    now = datetime.now(SHANGHAI)
    delta_days = (now.date() - local.date()).days
    hm = local.strftime("%H:%M")
    if delta_days == 0:
        return f"今天 {hm}"
    if delta_days == 1:
        return f"昨天 {hm}"
    return local.strftime("%m-%d %H:%M")


def _item_view(item: dict[str, Any] | None) -> dict[str, Any] | None:
    if not item:
        return None
    return {
        "product_name": item.get("product_name", ""),
        "sku_title": item.get("sku_title", ""),
        "quantity": item.get("quantity", 1),
        "image_key": item.get("image_key") or "food",
    }


# ---------------------------------------------------------------------------
# product / size_table
# ---------------------------------------------------------------------------

def build_product_card(product: dict[str, Any], note: str | None = None) -> dict[str, Any]:
    coupon = product.get("coupon")
    sale_price = product.get("sale_price") or 0
    price = sale_price
    price_label = "价格"
    if coupon and not coupon.get("claimed"):
        price = round(float(sale_price) - float(coupon.get("discount_amount") or 0), 2)
        price_label = "券后价"
    actions: list[dict[str, Any]] = []
    if coupon:
        if coupon.get("claimed"):
            actions.append({"action": "noop", "label": "已领取 ✓", "style": "warm", "disabled": True})
        else:
            actions.append(
                {
                    "action": "claim_coupon",
                    "label": "领券",
                    "style": "warm",
                    "coupon_id": coupon["id"],
                }
            )
    actions.append({"action": "open", "target": "product_detail", "label": "查看商品详情", "style": "primary"})
    if product.get("size_chart"):
        actions.append(
            {"action": "open", "target": "size_table", "label": "尺码表", "style": "text", "icon": "bag"}
        )
    if coupon:
        actions.append(
            {"action": "open", "target": "coupon_rules", "label": "活动规则", "style": "text", "icon": "coupon"}
        )
    return {
        "type": "product",
        "product": {
            "id": product.get("id"),
            "name": product.get("name", ""),
            "subtitle": product.get("subtitle", ""),
            "description": product.get("description", ""),
            "category": product.get("category", ""),
            "image_key": product.get("image_key") or "food",
            "pet_type": product.get("pet_type") or "both",
            "original_price": product.get("original_price"),
            "sale_price": sale_price,
            "size_chart": product.get("size_chart") or [],
            "skus": product.get("skus") or [],
        },
        "coupon": coupon,
        "price": price,
        "price_label": price_label,
        "pet_type": product.get("pet_type") or "both",
        "note": note,
        "actions": actions,
    }


def build_product_list_card(products: list[dict[str, Any]], max_items: int = 4) -> dict[str, Any]:
    """宽泛需求/品类咨询的商品列表卡：最多 4 个商品，按相关度顺序，有券优先。"""
    ordered = sorted(
        products,
        key=lambda item: 0 if item.get("coupon") and not item["coupon"].get("claimed") else 1,
    )[:max_items]
    items: list[dict[str, Any]] = []
    for product in ordered:
        coupon = product.get("coupon")
        sale_price = product.get("sale_price") or 0
        price = sale_price
        price_label = "价格"
        if coupon and not coupon.get("claimed"):
            price = round(float(sale_price) - float(coupon.get("discount_amount") or 0), 2)
            price_label = "券后价"
        items.append(
            {
                "product": {
                    "id": product.get("id"),
                    "name": product.get("name", ""),
                    "subtitle": product.get("subtitle", ""),
                    "description": product.get("description", ""),
                    "category": product.get("category", ""),
                    "image_key": product.get("image_key") or "food",
                    "pet_type": product.get("pet_type") or "both",
                    "original_price": product.get("original_price"),
                    "sale_price": sale_price,
                    "size_chart": product.get("size_chart") or [],
                    "skus": product.get("skus") or [],
                },
                "coupon": coupon,
                "price": price,
                "price_label": price_label,
                "pet_type": product.get("pet_type") or "both",
                "match_score": product.get("match_score"),
            }
        )
    return {"type": "product_list", "title": "为你推荐", "products": items}


def build_size_table_card(product: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "size_table",
        "product_id": product.get("id"),
        "title": product.get("name", ""),
        "subtitle": "按狗狗胸围选码，测量时让狗狗自然站立。",
        "size_chart": product.get("size_chart") or [],
    }


# ---------------------------------------------------------------------------
# orders / logistics
# ---------------------------------------------------------------------------

def build_orders_card(orders: list[dict[str, Any]]) -> dict[str, Any]:
    views = []
    for order in orders:
        aftersale = order.get("aftersale")
        shipment = order.get("shipment")
        tail = order.get("order_no_tail", "")
        actions: list[dict[str, Any]] = [
            {"action": "open", "target": "order_detail", "label": "咨询订单", "style": "btn", "order_id": order["id"]},
        ]
        if aftersale:
            actions.append(
                {"action": "ask", "text": "查看售后进度", "label": "售后进度", "style": "soft"}
            )
        elif order.get("status") == "delivered":
            actions.append(
                {"action": "ask", "text": "申请换货", "label": "申请售后", "style": "soft"}
            )
        elif shipment:
            actions.append(
                {
                    "action": "ask",
                    "text": f"查看订单尾号 {tail} 的物流",
                    "label": "查看物流",
                    "style": "soft",
                }
            )
        views.append(
            {
                "order_id": order["id"],
                "order_no_tail": tail,
                "status": order.get("status"),
                "status_label": order.get("status_label"),
                "paid_amount": order.get("paid_amount"),
                "receiver_name": order.get("receiver_name"),
                "receiver_phone": order.get("receiver_phone"),
                "receiver_address": order.get("receiver_address"),
                "item": _item_view(order.get("item")),
                "shipment": shipment,
                "aftersale": aftersale,
                "actions": actions,
            }
        )
    return {"type": "orders", "title": "我的订单", "orders": views}


def build_logistics_card(order_brief: dict[str, Any], logistics: dict[str, Any]) -> dict[str, Any]:
    events = [
        {"description": e.get("description", ""), "time_text": friendly_time(e.get("occurred_at"))}
        for e in logistics.get("events", [])
    ]
    return {
        "type": "logistics",
        "order_id": order_brief.get("id"),
        "order_no_tail": order_brief.get("order_no_tail", ""),
        "eta_text": logistics.get("eta_text", ""),
        "carrier": logistics.get("carrier", ""),
        "tracking_no": logistics.get("tracking_no", ""),
        "item": _item_view(order_brief.get("item")),
        "events": events,
        "actions": [{"action": "open", "target": "logistics_full", "label": "查看完整物流", "style": "soft"}],
    }


# ---------------------------------------------------------------------------
# aftersale / coupon
# ---------------------------------------------------------------------------

def build_aftersale_progress_card(aftersale: dict[str, Any]) -> dict[str, Any]:
    type_label = aftersale.get("type_label") or "售后"
    return {
        "type": "aftersale_progress",
        "title": f"{type_label}申请",
        "tag": aftersale.get("status_label") or "待审核",
        "ticket_no": aftersale.get("ticket_no", ""),
        "type_label": type_label,
        "status": aftersale.get("status"),
        "status_label": aftersale.get("status_label"),
        "aftersale_type": aftersale.get("type"),
        "order_id": aftersale.get("order_id"),
        "order_no_tail": aftersale.get("order_no_tail", ""),
        "item": _item_view(
            aftersale.get("item")
            or {
                "product_name": aftersale.get("product_name", ""),
                "sku_title": aftersale.get("original_title", ""),
                "quantity": aftersale.get("quantity", 1),
                "image_key": aftersale.get("image_key"),
            }
        ),
        "original_title": aftersale.get("original_title", ""),
        "target_title": short_size_title(aftersale.get("target_title")),
        "reason": aftersale.get("reason", ""),
        "quantity": aftersale.get("quantity", 1),
        "note": "请等待审核通过后再寄回原商品。",
    }


def build_aftersale_confirm_card(pending: dict[str, Any]) -> dict[str, Any]:
    type_label = pending.get("type_label") or "换货"
    return {
        "type": "aftersale_confirm",
        "title": f"确认{type_label}申请",
        "tag": "待确认",
        "order_id": pending.get("order_id"),
        "order_no_tail": pending.get("order_no_tail", ""),
        "item": _item_view(pending.get("item")),
        "original_title": pending.get("original_title", ""),
        "target_title": pending.get("target_title"),
        "reason": pending.get("reason", ""),
        "quantity": pending.get("quantity", 1),
        "aftersale_type": pending.get("type", "exchange"),
        "type_label": type_label,
        "allowed_targets": pending.get("allowed_targets") or [],
        "allowed_reasons": pending.get("allowed_reasons") or AFTERSALE_REASONS,
        "note": "人工审核通过后，再寄回原商品。",
        "actions": [
            {"action": "modify_aftersale", "label": "修改信息", "style": "btn"},
            {"action": "confirm_aftersale", "label": "确认提交申请", "style": "primary"},
        ],
    }


def build_coupon_card(coupons: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "type": "coupon",
        "coupons": coupons,
        "actions": [
            {"action": "open", "target": "coupon_rules", "label": "活动规则", "style": "btn"},
            {"action": "ask", "text": "胸背带尺码怎么选？", "label": "查看商品", "style": "soft"},
        ],
    }
