"""业务数据装配：订单、售后、优惠券（供 REST 与卡片构建复用，字段与 MCP 工具返回保持一致）。"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Aftersale,
    Coupon,
    Order,
    OrderItem,
    Product,
    ProductSku,
    Shipment,
    UserCoupon,
)

ORDER_STATUS_LABELS = {"shipping": "运输中", "delivered": "已签收", "aftersale": "售后中"}
AFTERSALE_STATUS_LABELS = {
    "pending_review": "待审核",
    "approved": "已通过",
    "rejected": "已驳回",
    "completed": "已完成",
}
AFTERSALE_TYPE_LABELS = {"exchange": "换货", "return": "退货", "refund": "退款"}


def money(v: Any) -> float | None:
    if v is None:
        return None
    return round(float(v if not isinstance(v, Decimal) else v), 2)


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


async def load_orders(db: AsyncSession, customer_id: int) -> list[dict[str, Any]]:
    orders = (
        await db.execute(
            select(Order)
            .where(Order.customer_id == customer_id)
            .order_by(Order.created_at.desc(), Order.id.desc())
        )
    ).scalars().all()
    result = []
    for order in orders:
        item_row = (
            await db.execute(
                select(OrderItem, Product.image_key)
                .join(Product, Product.id == OrderItem.product_id, isouter=True)
                .where(OrderItem.order_id == order.id)
                .order_by(OrderItem.id)
                .limit(1)
            )
        ).first()
        shipment = await db.scalar(select(Shipment).where(Shipment.order_id == order.id))
        aftersale = (
            await db.execute(
                select(Aftersale)
                .where(Aftersale.order_id == order.id)
                .order_by(Aftersale.id.desc())
                .limit(1)
            )
        ).scalars().first()
        item = None
        if item_row:
            oi, image_key = item_row
            item = {
                "id": oi.id,
                "product_id": oi.product_id,
                "sku_id": oi.sku_id,
                "product_name": oi.product_name,
                "sku_title": oi.sku_title,
                "quantity": oi.quantity,
                "unit_price": money(oi.unit_price),
                "image_key": image_key,
            }
        result.append(
            {
                "id": order.id,
                "order_no": order.order_no,
                "order_no_tail": order.order_no[-4:],
                "status": order.status,
                "status_label": ORDER_STATUS_LABELS.get(order.status, order.status),
                "paid_amount": money(order.paid_amount),
                "discount_amount": money(order.discount_amount),
                "receiver_name": order.receiver_name,
                "receiver_phone": order.receiver_phone,
                "receiver_address": order.receiver_address,
                "created_at": iso(order.created_at),
                "item": item,
                "shipment": None
                if not shipment
                else {
                    "carrier": shipment.carrier,
                    "tracking_no": shipment.tracking_no,
                    "eta_text": shipment.eta_text,
                },
                "aftersale": None
                if not aftersale
                else {
                    "id": aftersale.id,
                    "ticket_no": aftersale.ticket_no,
                    "status": aftersale.status,
                    "status_label": AFTERSALE_STATUS_LABELS.get(
                        aftersale.status, aftersale.status
                    ),
                },
            }
        )
    return result


async def load_aftersale_payload(db: AsyncSession, row: Aftersale) -> dict[str, Any]:
    item_row = (
        await db.execute(
            select(OrderItem, Product.image_key)
            .join(Product, Product.id == OrderItem.product_id, isouter=True)
            .where(OrderItem.id == row.order_item_id)
        )
    ).first()
    order = await db.scalar(select(Order).where(Order.id == row.order_id))
    item = None
    if item_row:
        oi, image_key = item_row
        item = {
            "id": oi.id,
            "product_id": oi.product_id,
            "sku_id": oi.sku_id,
            "product_name": oi.product_name,
            "sku_title": oi.sku_title,
            "quantity": oi.quantity,
            "unit_price": money(oi.unit_price),
            "image_key": image_key,
        }
    return {
        "id": row.id,
        "ticket_no": row.ticket_no,
        "order_id": row.order_id,
        "order_no_tail": order.order_no[-4:] if order else "",
        "type": row.type,
        "type_label": AFTERSALE_TYPE_LABELS.get(row.type, row.type),
        "status": row.status,
        "status_label": AFTERSALE_STATUS_LABELS.get(row.status, row.status),
        "reason": row.reason,
        "quantity": row.quantity,
        "target_sku_id": row.target_sku_id,
        "target_title": row.target_title,
        "original_title": item["sku_title"] if item else "",
        "product_name": item["product_name"] if item else "",
        "image_key": item["image_key"] if item else None,
        "item": item,
        "created_at": iso(row.created_at),
    }


async def load_aftersales(db: AsyncSession, customer_id: int) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(Aftersale)
            .where(Aftersale.customer_id == customer_id)
            .order_by(Aftersale.created_at.desc(), Aftersale.id.desc())
        )
    ).scalars().all()
    return [await load_aftersale_payload(db, row) for row in rows]


async def load_coupons(
    db: AsyncSession, customer_id: int, product_id: int | None = None
) -> list[dict[str, Any]]:
    stmt = select(Coupon).order_by(Coupon.id)
    if product_id:
        stmt = stmt.where(Coupon.product_id == product_id)
    coupons = (await db.execute(stmt)).scalars().all()
    result = []
    for coupon in coupons:
        claimed = (
            await db.execute(
                select(UserCoupon)
                .where(UserCoupon.user_id == customer_id, UserCoupon.coupon_id == coupon.id)
                .order_by(UserCoupon.id.desc())
                .limit(1)
            )
        ).scalars().first()
        product_name = None
        if coupon.product_id:
            product_name = await db.scalar(
                select(Product.name).where(Product.id == coupon.product_id)
            )
        result.append(
            {
                "id": coupon.id,
                "title": coupon.title,
                "threshold_amount": money(coupon.threshold_amount),
                "discount_amount": money(coupon.discount_amount),
                "valid_days": coupon.valid_days,
                "per_user_limit": coupon.per_user_limit,
                "description": coupon.description,
                "product_id": coupon.product_id,
                "product_name": product_name,
                "claimed": claimed is not None,
                "claimed_at": iso(claimed.claimed_at) if claimed else None,
                "expires_at": iso(claimed.expires_at) if claimed else None,
            }
        )
    return result


async def load_aftersale_targets(db: AsyncSession, product_id: int) -> list[str]:
    skus = (
        await db.execute(
            select(ProductSku).where(ProductSku.product_id == product_id).order_by(ProductSku.id)
        )
    ).scalars().all()
    return [sku.title for sku in skus]
