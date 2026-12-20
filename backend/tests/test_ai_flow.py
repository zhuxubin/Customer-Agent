import pytest
from sqlalchemy import select

from app.ai import runner
from app.ai.consult import (
    CATEGORY_OPTIONS,
    CLARIFY_BOTH_TEXT,
    CLARIFY_PET_TEXT,
    GENERIC_OPTIONS,
    NOT_FOUND_OPTIONS,
    NOT_FOUND_TEXT,
    PET_OPTIONS,
)
from app.ai.mcp_client import parse_tool_result
from app.db.session import SessionLocal
from app.models import Aftersale, Message, Order, Session, User
from app.services.coupon_actions import handle_claim_coupon


async def _new_session() -> Session:
    async with SessionLocal() as db:
        customer = await db.scalar(select(User).where(User.username == "lin"))
        session = Session(customer_id=customer.id, title="新咨询", mode="ai")
        db.add(session)
        await db.commit()
        await db.refresh(session)
        return session


async def _messages(session_id: int) -> list[Message]:
    async with SessionLocal() as db:
        return list(
            (
                await db.execute(
                    select(Message).where(Message.session_id == session_id).order_by(Message.id)
                )
            )
            .scalars()
            .all()
        )


def _last_card(messages: list[Message], card_type: str):
    for message in reversed(messages):
        for block in message.blocks or []:
            if block.get("type") == "card" and (block.get("card") or {}).get("type") == card_type:
                return message, block["card"]
    return None, None


def _text_of(message: Message) -> str:
    return "\n".join(b.get("text", "") for b in message.blocks or [] if b.get("type") == "text")


def _suggest_items(message: Message) -> list[str]:
    for block in message.blocks or []:
        if block.get("type") == "suggest":
            return list(block.get("items") or [])
    return []


async def test_product_consult_with_card_and_suggestions(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(
        session.id, "狗狗胸围 45 cm，胸背带选什么码？有优惠吗？"
    )
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    assert ai_messages, "应当产生 AI 回复"
    last = ai_messages[-1]
    text = _text_of(last)
    assert "M 码" in text
    assert "109" in text
    _, card = _last_card(ai_messages, "product")
    assert card is not None
    assert card["product"]["name"] == "轻行犬用胸背带"
    assert card["price"] == 109
    assert any(a.get("action") == "claim_coupon" for a in card["actions"])
    # 建议追问
    assert any(
        b.get("type") == "suggest" and "怎么量胸围？" in (b.get("items") or [])
        for b in last.blocks
    )

    async with SessionLocal() as db:
        refreshed = await db.get(Session, session.id)
        assert refreshed.title.startswith("狗狗胸围")


async def test_coupon_claim_updates_message_and_db(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "宠物用品有哪些满减活动？")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    message, card = _last_card(ai_messages, "coupon")
    assert card is not None
    coupon = card["coupons"][0]
    assert coupon["claimed"] is False

    async with SessionLocal() as db:
        session_row = await db.get(Session, session.id)
        await handle_claim_coupon(db, session_row, message.id, coupon["id"])

    refreshed = await _messages(session.id)
    target = next(m for m in refreshed if m.id == message.id)
    _, updated_card = _last_card([target], "coupon")
    assert updated_card["coupons"][0]["claimed"] is True


async def test_aftersale_confirm_modify_and_submit(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "胸背带偏小，想换 M 码")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    confirm_message, card = _last_card(ai_messages, "aftersale_confirm")
    assert card is not None, "应当生成换货确认卡片"
    assert card["target_title"] == "M 码"
    assert "L 码" in card["allowed_targets"]

    # 修改信息 → 重新中断并更新原卡片
    await runner.resume_confirmation(
        session.id,
        {
            "decision": "modify",
            "target_title": "L 码",
            "reason": "选错规格",
            "message_id": confirm_message.id,
        },
    )
    messages = await _messages(session.id)
    updated = next(m for m in messages if m.id == confirm_message.id)
    _, updated_card = _last_card([updated], "aftersale_confirm")
    assert updated_card["target_title"] == "L 码"
    assert updated_card["reason"] == "选错规格"

    # 确认提交 → 调 MCP 写工具创建售后单
    await runner.resume_confirmation(
        session.id, {"decision": "confirm", "message_id": confirm_message.id}
    )
    messages = await _messages(session.id)
    assert any(
        m.sender_type == "system" and "换货申请已提交" in _text_of(m) for m in messages
    )
    progress_message, progress_card = _last_card(messages, "aftersale_progress")
    assert progress_card is not None
    assert progress_card["ticket_no"].startswith("SH")
    assert progress_card["target_title"] == "L 码"
    assert "审核" in _text_of(progress_message) or "申请编号" in _text_of(progress_message)

    # 原确认卡片已替换为进度卡
    old = next(m for m in messages if m.id == confirm_message.id)
    _, replaced = _last_card([old], "aftersale_progress")
    assert replaced is not None

    async with SessionLocal() as db:
        aftersales = (await db.execute(select(Aftersale))).scalars().all()
        assert len(aftersales) == 1
        assert aftersales[0].status == "pending_review"
        assert aftersales[0].target_title and "L" in aftersales[0].target_title
        order = await db.scalar(select(Order).where(Order.order_no.like("%7603")))
        assert order.status == "aftersale"


async def test_logistics_query_returns_logistics_card(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "我的猫粮到哪儿了？")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    _, card = _last_card(ai_messages, "logistics")
    assert card is not None
    assert card["carrier"] == "顺丰速运"
    assert card["eta_text"] == "今天 14:00 – 18:00"
    assert len(card["events"]) == 4
    assert "预计" in _text_of(ai_messages[-1])


async def test_ai_handoff_tool_queues_session(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "转人工")
    messages = await _messages(session.id)
    assert any(
        m.sender_type == "system" and "已申请转人工" in _text_of(m) for m in messages
    )
    async with SessionLocal() as db:
        refreshed = await db.get(Session, session.id)
        assert refreshed.mode == "queued"
        assert refreshed.handoff_summary


async def test_knowledge_rag_hit(ai_runtime, clean_db):
    tool = ai_runtime.registry.tools["search_knowledge"]
    result = parse_tool_result(await tool.ainvoke({"query": "猫粮开封后怎么保存"}))
    hits = result.get("hits") or []
    assert hits, "知识库应能检索到内容"
    assert any("封紧袋口" in h["content"] for h in hits[:2])


async def test_new_catalog_products_searchable(ai_runtime, clean_db):
    from app.ai.context import current_customer_id

    token = current_customer_id.set(1)
    try:
        result = parse_tool_result(
            await ai_runtime.registry.tools["search_products"].ainvoke({"query": "豆腐猫砂"})
        )
    finally:
        current_customer_id.reset(token)
    products = result.get("products") or []
    assert products, "应能检索到新增商品"
    assert products[0]["name"] == "豆腐猫砂 · 原味除臭"
    sku_titles = [s["title"] for s in products[0]["skus"]]
    assert "原味 / 12 L" in sku_titles


async def test_new_product_consult_uses_catalog_and_knowledge(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "深海鱼全价幼猫粮怎么样")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    assert ai_messages
    _, card = _last_card(ai_messages, "product")
    assert card is not None
    assert card["product"]["name"] == "深海鱼全价幼猫粮"
    assert "换粮" in _text_of(ai_messages[-1])


async def test_generic_inquiry_clarifies_before_recommending(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "最近有什么商品销售呀")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    assert len(ai_messages) == 1
    reply = ai_messages[0]
    assert _text_of(reply) == CLARIFY_BOTH_TEXT
    _, card = _last_card([reply], "product")
    assert card is None, "澄清阶段不应展示商品卡"
    assert _suggest_items(reply) == GENERIC_OPTIONS


async def test_clarify_then_recommend_by_pet_and_category(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "最近有什么商品销售呀")
    await runner.process_user_message(session.id, "给狗狗用")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    second = ai_messages[-1]
    assert _text_of(second) == "想给狗狗买主粮、零食、玩具、猫砂还是出行用品呀？"
    _, card = _last_card([second], "product")
    assert card is None
    assert _suggest_items(second) == CATEGORY_OPTIONS

    await runner.process_user_message(session.id, "出行用品")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    final = ai_messages[-1]
    _, card = _last_card([final], "product_list")
    assert card is not None
    assert len(card["products"]) >= 2


async def test_named_product_recommends_directly_without_clarify(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "宠物洁眼湿巾")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    assert len(ai_messages) == 1
    reply = ai_messages[0]
    assert _text_of(reply) != CLARIFY_BOTH_TEXT
    _, card = _last_card([reply], "product")
    assert card is not None
    assert card["product"]["name"] == "宠物洁眼湿巾"


async def test_category_without_pet_returns_product_list(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "推荐点零食")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    assert len(ai_messages) == 1
    reply = ai_messages[0]
    assert _text_of(reply) != CLARIFY_PET_TEXT
    assert "为你挑选" in _text_of(reply)
    _, card = _last_card([reply], "product_list")
    assert card is not None
    assert 2 <= len(card["products"]) <= 4
    assert all(item["product"]["category"] == "零食" for item in card["products"])
    assert _suggest_items(reply) != PET_OPTIONS


async def test_broad_food_query_returns_dog_food_list(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "有狗狗吃的东西推荐吗")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    assert len(ai_messages) == 1
    reply = ai_messages[0]
    assert "为你挑选" in _text_of(reply)
    _, card = _last_card([reply], "product_list")
    assert card is not None
    items = card["products"]
    assert 2 <= len(items) <= 4
    assert all(item["product"]["category"] in {"主粮", "零食"} for item in items)
    assert all(item["pet_type"] in {"dog", "both"} for item in items)


async def test_not_found_product_guides_user(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "有智能音箱卖吗")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    reply = ai_messages[0]
    assert _text_of(reply) == NOT_FOUND_TEXT
    _, card = _last_card([reply], "product")
    assert card is None
    assert _suggest_items(reply) == NOT_FOUND_OPTIONS


async def test_specific_category_returns_litter_product_list(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "猫砂推荐")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    _, card = _last_card(ai_messages, "product_list")
    assert card is not None
    names = [item["product"]["name"] for item in card["products"]]
    assert any("猫砂" in name for name in names)
    assert all(item["product"]["category"] == "日用" for item in card["products"])


async def test_fallback_after_two_clarifications(ai_runtime, clean_db):
    session = await _new_session()
    await runner.process_user_message(session.id, "最近有什么商品销售呀")
    await runner.process_user_message(session.id, "随便看看")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    assert _text_of(ai_messages[-1]) == CLARIFY_PET_TEXT
    _, card = _last_card([ai_messages[-1]], "product_list")
    assert card is None

    await runner.process_user_message(session.id, "都行")
    messages = await _messages(session.id)
    ai_messages = [m for m in messages if m.sender_type == "ai"]
    final = ai_messages[-1]
    _, card = _last_card([final], "product_list")
    assert card is not None, "连续两轮模糊回答后应兜底推荐热销/通用商品"
    assert _suggest_items(final) != PET_OPTIONS
