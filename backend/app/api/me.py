from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_customer_user
from app.db.session import get_db
from app.models import User
from app.services.catalog import load_coupons, load_orders
from app.services.cards import build_coupon_card, build_orders_card

router = APIRouter(prefix="/api/me", tags=["me"])


@router.get("/orders")
async def my_orders(
    user: User = Depends(get_customer_user), db: AsyncSession = Depends(get_db)
):
    orders = await load_orders(db, user.id)
    return {"orders": orders, "card": build_orders_card(orders)}


@router.get("/coupons")
async def my_coupons(
    user: User = Depends(get_customer_user), db: AsyncSession = Depends(get_db)
):
    coupons = await load_coupons(db, user.id)
    return {"coupons": coupons, "card": build_coupon_card(coupons)}
