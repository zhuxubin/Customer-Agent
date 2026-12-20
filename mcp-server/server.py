"""小禾宠物店 · MCP 工具集（Streamable HTTP）。

只暴露电商数据读写工具：商品、订单、物流、优惠券、售后、知识检索。
会话编排与转人工由后端负责，不在此服务内。
"""
from __future__ import annotations

import os
import re
import time
from datetime import datetime
from decimal import Decimal
from typing import Any

from mcp.server.fastmcp import FastMCP

from db import as_json, execute, fetch, fetchrow, fetchval
from embedding import get_embedder, vector_literal

ORDER_STATUS_LABELS = {
    "shipping": "运输中",
    "delivered": "已签收",
    "aftersale": "售后中",
}
AFTERSALE_STATUS_LABELS = {
    "pending_review": "待审核",
    "approved": "已通过",
    "rejected": "已驳回",
    "completed": "已完成",
}
AFTERSALE_TYPE_LABELS = {
    "exchange": "换货",
    "return": "退货",
    "refund": "退款",
}

mcp = FastMCP(
    "xiaoke-cs-tools",
    host=os.getenv("MCP_SERVER_HOST", "0.0.0.0"),
    port=int(os.getenv("MCP_SERVER_PORT", "8001")),
    streamable_http_path="/mcp",
)


def _money(v: Any) -> float | None:
    if v is None:
        return None
    return round(float(v if not isinstance(v, Decimal) else v), 2)


def _iso(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.isoformat()
    return str(v)


def _bigrams(text: str) -> set[str]:
    cleaned = re.sub(r"[\s，。？！,.?!、:：；;（）()\-]+", "", text.lower())
    grams = {cleaned[i : i + 2] for i in range(len(cleaned) - 1)}
    grams |= set(cleaned)
    return grams


# ---------------------------------------------------------------------------
# 数据装配
# ---------------------------------------------------------------------------

async def _load_product(product_id: int, customer_id: int | None = None) -> dict[str, Any] | None:
    row = await fetchrow("SELECT * FROM products WHERE id = $1", product_id)
    if not row:
        return None
    skus = await fetch(
        "SELECT id, title, price, stock FROM product_skus WHERE product_id = $1 ORDER BY id",
        product_id,
    )
    coupon_row = await fetchrow(
        "SELECT * FROM coupons WHERE product_id = $1 ORDER BY id LIMIT 1",
        product_id,
    )
    coupon = None
    if coupon_row:
        coupon = {
            "id": coupon_row["id"],
            "title": coupon_row["title"],
            "threshold_amount": _money(coupon_row["threshold_amount"]),
            "discount_amount": _money(coupon_row["discount_amount"]),
            "valid_days": coupon_row["valid_days"],
            "per_user_limit": coupon_row["per_user_limit"],
            "description": coupon_row["description"],
            "product_id": coupon_row["product_id"],
            "claimed": False,
        }
        if customer_id:
            claimed = await fetchval(
                "SELECT id FROM user_coupons WHERE user_id = $1 AND coupon_id = $2 ORDER BY id DESC LIMIT 1",
                customer_id,
                coupon_row["id"],
            )
            coupon["claimed"] = claimed is not None
    meta = as_json(row["meta"], {}) or {}
    return {
        "id": row["id"],
        "name": row["name"],
        "subtitle": row["subtitle"],
        "description": row["description"],
        "category": row["category"],
        "original_price": _money(row["original_price"]),
        "sale_price": _money(row["sale_price"]),
        "image_key": row["image_key"],
        "pet_type": row["pet_type"] or "both",
        "size_chart": meta.get("size_chart", []),
        "skus": [
            {
                "id": s["id"],
                "title": s["title"],
                "price": _money(s["price"]),
                "stock": s["stock"],
            }
            for s in skus
        ],
        "coupon": coupon,
    }


async def _load_order_brief(order_row: Any) -> dict[str, Any]:
    order_id = order_row["id"]
    item = await fetchrow(
        "SELECT oi.*, p.image_key FROM order_items oi "
        "LEFT JOIN products p ON p.id = oi.product_id "
        "WHERE oi.order_id = $1 ORDER BY oi.id LIMIT 1",
        order_id,
    )
    shipment = await fetchrow("SELECT * FROM shipments WHERE order_id = $1", order_id)
    aftersale = await fetchrow(
        "SELECT * FROM aftersales WHERE order_id = $1 ORDER BY id DESC LIMIT 1",
        order_id,
    )
    return {
        "id": order_id,
        "order_no": order_row["order_no"],
        "order_no_tail": order_row["order_no"][-4:],
        "status": order_row["status"],
        "status_label": ORDER_STATUS_LABELS.get(order_row["status"], order_row["status"]),
        "paid_amount": _money(order_row["paid_amount"]),
        "discount_amount": _money(order_row["discount_amount"]),
        "receiver_name": order_row["receiver_name"],
        "receiver_phone": order_row["receiver_phone"],
        "receiver_address": order_row["receiver_address"],
        "created_at": _iso(order_row["created_at"]),
        "item": None
        if not item
        else {
            "id": item["id"],
            "product_id": item["product_id"],
            "sku_id": item["sku_id"],
            "product_name": item["product_name"],
            "sku_title": item["sku_title"],
            "quantity": item["quantity"],
            "unit_price": _money(item["unit_price"]),
            "image_key": item["image_key"],
        },
        "shipment": None
        if not shipment
        else {
            "carrier": shipment["carrier"],
            "tracking_no": shipment["tracking_no"],
            "eta_text": shipment["eta_text"],
        },
        "aftersale": None
        if not aftersale
        else {
            "id": aftersale["id"],
            "ticket_no": aftersale["ticket_no"],
            "status": aftersale["status"],
            "status_label": AFTERSALE_STATUS_LABELS.get(aftersale["status"], aftersale["status"]),
        },
    }


async def _load_aftersale(row: Any) -> dict[str, Any]:
    item = await fetchrow(
        "SELECT oi.*, p.image_key FROM order_items oi "
        "LEFT JOIN products p ON p.id = oi.product_id WHERE oi.id = $1",
        row["order_item_id"],
    )
    order = await fetchrow("SELECT * FROM orders WHERE id = $1", row["order_id"])
    return {
        "id": row["id"],
        "ticket_no": row["ticket_no"],
        "order_id": row["order_id"],
        "order_no_tail": order["order_no"][-4:] if order else "",
        "type": row["type"],
        "type_label": AFTERSALE_TYPE_LABELS.get(row["type"], row["type"]),
        "status": row["status"],
        "status_label": AFTERSALE_STATUS_LABELS.get(row["status"], row["status"]),
        "reason": row["reason"],
        "quantity": row["quantity"],
        "target_sku_id": row["target_sku_id"],
        "target_title": row["target_title"],
        "original_title": item["sku_title"] if item else "",
        "product_name": item["product_name"] if item else "",
        "image_key": item["image_key"] if item else None,
        "created_at": _iso(row["created_at"]),
    }


async def _load_coupon(coupon_row: Any, customer_id: int) -> dict[str, Any]:
    claimed_row = await fetchrow(
        "SELECT id, claimed_at, expires_at FROM user_coupons "
        "WHERE user_id = $1 AND coupon_id = $2 ORDER BY id DESC LIMIT 1",
        customer_id,
        coupon_row["id"],
    )
    product_name = None
    if coupon_row["product_id"]:
        product_name = await fetchval(
            "SELECT name FROM products WHERE id = $1", coupon_row["product_id"]
        )
    return {
        "id": coupon_row["id"],
        "title": coupon_row["title"],
        "threshold_amount": _money(coupon_row["threshold_amount"]),
        "discount_amount": _money(coupon_row["discount_amount"]),
        "valid_days": coupon_row["valid_days"],
        "per_user_limit": coupon_row["per_user_limit"],
        "description": coupon_row["description"],
        "product_id": coupon_row["product_id"],
        "product_name": product_name,
        "claimed": claimed_row is not None,
        "claimed_at": _iso(claimed_row["claimed_at"]) if claimed_row else None,
        "expires_at": _iso(claimed_row["expires_at"]) if claimed_row else None,
    }


# ---------------------------------------------------------------------------
# MCP 工具
# ---------------------------------------------------------------------------

@mcp.tool()
async def search_products(
    customer_id: int,
    query: str = "",
    category: str | None = None,
    pet_type: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """按自然语言描述检索店铺商品（结构化字段 + 知识库向量混合召回），返回商品、规格、尺码表与可用优惠券。
    可选参数 category 按品类过滤（支持逗号分隔多个，如「主粮,零食」）；pet_type 取 cat/dog/both，按适用宠物过滤（cat/dog 会同时包含通用商品）。"""
    rows = await fetch("SELECT * FROM products ORDER BY id")
    if category:
        wanted = {item.strip() for item in category.split(",") if item.strip()}
        rows = [r for r in rows if r["category"] in wanted]
    if pet_type in ("cat", "dog"):
        rows = [r for r in rows if (r["pet_type"] or "both") in (pet_type, "both")]
    if not rows:
        return {"products": []}

    q_grams = _bigrams(query) if query else set()
    scored: dict[int, float] = {}
    for row in rows:
        text = " ".join(
            [
                row["name"] or "",
                row["subtitle"] or "",
                row["description"] or "",
                row["category"] or "",
            ]
        )
        p_grams = _bigrams(text)
        kw = len(q_grams & p_grams) / max(len(q_grams), 1) if q_grams else 0.0
        scored[row["id"]] = kw

    # 向量召回：取商品知识块与查询的余弦相似度
    if query:
        try:
            vec = vector_literal(await get_embedder().embed(query))
            vec_rows = await fetch(
                "SELECT d.product_id, MAX(1 - (c.embedding <=> $1::vector)) AS sim "
                "FROM knowledge_chunks c JOIN knowledge_documents d ON d.id = c.document_id "
                "WHERE d.product_id IS NOT NULL AND d.product_id = ANY($2::bigint[]) "
                "GROUP BY d.product_id",
                vec,
                [r["id"] for r in rows],
            )
            for vr in vec_rows:
                scored[vr["product_id"]] = scored.get(vr["product_id"], 0.0) + 0.6 * float(vr["sim"] or 0)
        except Exception:
            pass

    ranked = sorted(rows, key=lambda r: scored.get(r["id"], 0.0), reverse=True)
    if query:
        ranked = [r for r in ranked if scored.get(r["id"], 0.0) > 0.06] or ranked[:1]
    products = []
    for row in ranked[: max(1, limit)]:
        item = await _load_product(row["id"], customer_id)
        if item:
            item["match_score"] = round(float(scored.get(row["id"], 0.0)), 4)
            products.append(item)
    return {"products": products}


@mcp.tool()
async def get_product_detail(customer_id: int, product_id: int) -> dict[str, Any]:
    """获取指定商品的完整详情：描述、规格、尺码表、可用优惠券与领取状态。"""
    product = await _load_product(product_id, customer_id)
    if not product:
        return {"error": f"商品 {product_id} 不存在"}
    return {"product": product}


@mcp.tool()
async def list_coupons(customer_id: int, product_id: int | None = None) -> dict[str, Any]:
    """查询店铺优惠券活动以及当前客户的领取状态。"""
    if product_id:
        rows = await fetch("SELECT * FROM coupons WHERE product_id = $1 ORDER BY id", product_id)
    else:
        rows = await fetch("SELECT * FROM coupons ORDER BY id")
    coupons = [await _load_coupon(r, customer_id) for r in rows]
    return {"coupons": coupons}


@mcp.tool()
async def list_orders(customer_id: int) -> dict[str, Any]:
    """查询当前客户的订单列表（含商品、状态、物流与售后概要）。"""
    rows = await fetch(
        "SELECT * FROM orders WHERE customer_id = $1 ORDER BY created_at DESC, id DESC",
        customer_id,
    )
    return {"orders": [await _load_order_brief(r) for r in rows]}


@mcp.tool()
async def get_order_detail(customer_id: int, order_id: int) -> dict[str, Any]:
    """查询单笔订单详情，仅允许查询属于当前客户的订单。"""
    row = await fetchrow(
        "SELECT * FROM orders WHERE id = $1 AND customer_id = $2", order_id, customer_id
    )
    if not row:
        return {"error": "订单不存在或无权查看"}
    return {"order": await _load_order_brief(row)}


@mcp.tool()
async def get_logistics(customer_id: int, order_id: int) -> dict[str, Any]:
    """查询订单物流：承运商、运单号、预计送达时间与物流轨迹。"""
    row = await fetchrow(
        "SELECT * FROM orders WHERE id = $1 AND customer_id = $2", order_id, customer_id
    )
    if not row:
        return {"error": "订单不存在或无权查看"}
    brief = await _load_order_brief(row)
    shipment = await fetchrow("SELECT * FROM shipments WHERE order_id = $1", order_id)
    if not shipment:
        return {"order": brief, "logistics": None, "message": "该订单暂无物流信息"}
    events = await fetch(
        "SELECT description, occurred_at FROM shipment_events WHERE shipment_id = $1 "
        "ORDER BY occurred_at DESC, id DESC",
        shipment["id"],
    )
    return {
        "order": brief,
        "logistics": {
            "carrier": shipment["carrier"],
            "tracking_no": shipment["tracking_no"],
            "eta_text": shipment["eta_text"],
            "events": [
                {"description": e["description"], "occurred_at": _iso(e["occurred_at"])}
                for e in events
            ],
        },
    }


@mcp.tool()
async def list_aftersales(customer_id: int) -> dict[str, Any]:
    """查询当前客户的售后申请列表及处理进度。"""
    rows = await fetch(
        "SELECT * FROM aftersales WHERE customer_id = $1 ORDER BY created_at DESC, id DESC",
        customer_id,
    )
    return {"aftersales": [await _load_aftersale(r) for r in rows]}


@mcp.tool()
async def get_aftersale(
    customer_id: int,
    ticket_no: str | None = None,
    aftersale_id: int | None = None,
) -> dict[str, Any]:
    """查询售后进度：可按申请编号或 ID 查询，不传参数则返回最近一笔售后申请。"""
    if aftersale_id:
        row = await fetchrow(
            "SELECT * FROM aftersales WHERE id = $1 AND customer_id = $2", aftersale_id, customer_id
        )
    elif ticket_no:
        row = await fetchrow(
            "SELECT * FROM aftersales WHERE ticket_no = $1 AND customer_id = $2",
            ticket_no,
            customer_id,
        )
    else:
        row = await fetchrow(
            "SELECT * FROM aftersales WHERE customer_id = $1 ORDER BY id DESC LIMIT 1", customer_id
        )
    if not row:
        return {"aftersale": None}
    return {"aftersale": await _load_aftersale(row)}


@mcp.tool()
async def search_knowledge(query: str, top_k: int = 4) -> dict[str, Any]:
    """检索知识库（商品说明、尺码指南、售后政策、活动规则、FAQ），返回最相关的文档片段。"""
    vec = vector_literal(await get_embedder().embed(query))
    rows = await fetch(
        "SELECT c.id, c.content, c.metadata, d.title, d.doc_type, d.product_id, "
        "1 - (c.embedding <=> $1::vector) AS score "
        "FROM knowledge_chunks c JOIN knowledge_documents d ON d.id = c.document_id "
        "ORDER BY c.embedding <=> $1::vector LIMIT $2",
        vec,
        max(1, top_k),
    )
    return {
        "hits": [
            {
                "title": r["title"],
                "doc_type": r["doc_type"],
                "product_id": r["product_id"],
                "content": r["content"],
                "score": round(float(r["score"] or 0), 4),
            }
            for r in rows
        ]
    }


@mcp.tool()
async def create_aftersale(
    customer_id: int,
    order_id: int,
    type: str,
    reason: str,
    target_title: str | None = None,
    quantity: int = 1,
) -> dict[str, Any]:
    """（写操作，须客户确认后调用）为订单创建售后申请：换货 exchange / 退货 return / 退款 refund。"""
    if type not in AFTERSALE_TYPE_LABELS:
        return {"error": f"不支持的售后类型：{type}"}
    order = await fetchrow(
        "SELECT * FROM orders WHERE id = $1 AND customer_id = $2", order_id, customer_id
    )
    if not order:
        return {"error": "订单不存在或无权操作"}
    existing = await fetchrow(
        "SELECT * FROM aftersales WHERE order_id = $1 AND status = 'pending_review' ORDER BY id DESC LIMIT 1",
        order_id,
    )
    if existing:
        return {
            "error": "该订单已有处理中的售后申请",
            "aftersale": await _load_aftersale(existing),
        }
    item = await fetchrow(
        "SELECT * FROM order_items WHERE order_id = $1 ORDER BY id LIMIT 1", order_id
    )
    if not item:
        return {"error": "订单没有可售后的商品"}

    target_sku_id = None
    if type == "exchange" and target_title:
        sku = await fetchrow(
            "SELECT * FROM product_skus WHERE product_id = $1 AND title ILIKE $2 ORDER BY id LIMIT 1",
            item["product_id"],
            f"%{target_title}%",
        )
        if sku:
            target_sku_id = sku["id"]
            target_title = sku["title"]

    from db import get_pool

    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            temp_no = f"T{time.time_ns()}"
            row = await conn.fetchrow(
                "INSERT INTO aftersales (ticket_no, order_id, order_item_id, customer_id, type, "
                "target_sku_id, target_title, reason, quantity, status) "
                "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, 'pending_review') RETURNING *",
                temp_no,
                order_id,
                item["id"],
                customer_id,
                type,
                target_sku_id,
                target_title,
                reason,
                max(1, quantity),
            )
            ticket_no = f"SH{datetime.now():%Y%m%d}{row['id']:03d}"
            row = await conn.fetchrow(
                "UPDATE aftersales SET ticket_no = $1 WHERE id = $2 RETURNING *", ticket_no, row["id"]
            )
            await conn.execute("UPDATE orders SET status = 'aftersale' WHERE id = $1", order_id)
    return {"aftersale": await _load_aftersale(row)}


@mcp.tool()
async def claim_coupon(customer_id: int, coupon_id: int) -> dict[str, Any]:
    """（写操作，须客户确认后调用）为客户领取指定优惠券。"""
    coupon_row = await fetchrow("SELECT * FROM coupons WHERE id = $1", coupon_id)
    if not coupon_row:
        return {"error": "优惠券不存在"}
    existing = await fetchrow(
        "SELECT * FROM user_coupons WHERE user_id = $1 AND coupon_id = $2 ORDER BY id DESC LIMIT 1",
        customer_id,
        coupon_id,
    )
    if existing:
        payload = await _load_coupon(coupon_row, customer_id)
        return {"error": "已领取过该优惠券", "coupon": payload}
    count = await fetchval(
        "SELECT COUNT(*) FROM user_coupons WHERE user_id = $1 AND coupon_id = $2",
        customer_id,
        coupon_id,
    )
    if count >= coupon_row["per_user_limit"]:
        return {"error": "已达到该优惠券的领取上限", "coupon": await _load_coupon(coupon_row, customer_id)}
    await execute(
        "INSERT INTO user_coupons (user_id, coupon_id, status, claimed_at, expires_at) "
        "VALUES ($1, $2, 'claimed', now(), now() + make_interval(days => $3))",
        customer_id,
        coupon_id,
        coupon_row["valid_days"],
    )
    return {"coupon": await _load_coupon(coupon_row, customer_id)}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
