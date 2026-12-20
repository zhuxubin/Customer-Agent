from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import settings
from app.db.base import Base, PkMixin, TimestampMixin


class User(PkMixin, TimestampMixin, Base):
    __tablename__ = "users"

    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # customer | agent
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)


class Agent(PkMixin, TimestampMixin, Base):
    __tablename__ = "agents"

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="offline")
    max_concurrent: Mapped[int] = mapped_column(Integer, nullable=False, server_default="2")


class Product(PkMixin, TimestampMixin, Base):
    __tablename__ = "products"

    name: Mapped[str] = mapped_column(String(128), nullable=False)
    subtitle: Mapped[str] = mapped_column(String(255), nullable=False, server_default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    category: Mapped[str] = mapped_column(String(64), nullable=False, server_default="")
    original_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    sale_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    image_key: Mapped[str] = mapped_column(String(32), nullable=False, server_default="food")
    pet_type: Mapped[str] = mapped_column(String(8), nullable=False, server_default="both")  # cat | dog | both
    meta: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}")


class ProductSku(PkMixin, TimestampMixin, Base):
    __tablename__ = "product_skus"

    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")


class Coupon(PkMixin, TimestampMixin, Base):
    __tablename__ = "coupons"

    title: Mapped[str] = mapped_column(String(128), nullable=False)
    threshold_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    valid_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="7")
    per_user_limit: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    product_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=True)


class UserCoupon(PkMixin, TimestampMixin, Base):
    __tablename__ = "user_coupons"

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    coupon_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("coupons.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="claimed")
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Order(PkMixin, TimestampMixin, Base):
    __tablename__ = "orders"

    order_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="shipping")
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, server_default="0")
    receiver_name: Mapped[str] = mapped_column(String(64), nullable=False, server_default="")
    receiver_phone: Mapped[str] = mapped_column(String(32), nullable=False, server_default="")
    receiver_address: Mapped[str] = mapped_column(String(255), nullable=False, server_default="")


class OrderItem(PkMixin, Base):
    __tablename__ = "order_items"

    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("orders.id"), nullable=False)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=False)
    sku_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("product_skus.id"), nullable=True)
    product_name: Mapped[str] = mapped_column(String(128), nullable=False)
    sku_title: Mapped[str] = mapped_column(String(128), nullable=False, server_default="")
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)


class Shipment(PkMixin, TimestampMixin, Base):
    __tablename__ = "shipments"

    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("orders.id"), unique=True, nullable=False)
    carrier: Mapped[str] = mapped_column(String(64), nullable=False, server_default="")
    tracking_no: Mapped[str] = mapped_column(String(64), nullable=False, server_default="")
    eta_text: Mapped[str] = mapped_column(String(128), nullable=False, server_default="")


class ShipmentEvent(PkMixin, Base):
    __tablename__ = "shipment_events"

    shipment_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("shipments.id"), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Aftersale(PkMixin, TimestampMixin, Base):
    __tablename__ = "aftersales"

    ticket_no: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("orders.id"), nullable=False)
    order_item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("order_items.id"), nullable=False)
    customer_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False)  # exchange | return | refund
    target_sku_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("product_skus.id"), nullable=True)
    target_title: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reason: Mapped[str] = mapped_column(String(255), nullable=False, server_default="")
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="pending_review")


class Session(PkMixin, TimestampMixin, Base):
    __tablename__ = "sessions"

    customer_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(128), nullable=False, server_default="新咨询")
    mode: Mapped[str] = mapped_column(String(16), nullable=False, server_default="ai")  # ai | queued | human
    agent_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("agents.id"), nullable=True)
    handoff_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Message(PkMixin, Base):
    __tablename__ = "messages"

    session_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("sessions.id"), nullable=False)
    sender_type: Mapped[str] = mapped_column(String(16), nullable=False)  # customer | ai | agent | system
    sender_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    blocks: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class KnowledgeDocument(PkMixin, Base):
    __tablename__ = "knowledge_documents"

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False)  # product | guide | policy | faq
    product_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("products.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class KnowledgeChunk(PkMixin, Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (UniqueConstraint("document_id", "chunk_index", name="uq_knowledge_chunk_doc_index"),)

    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("knowledge_documents.id"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    meta: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, server_default="{}")
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.EMBEDDING_DIM), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
