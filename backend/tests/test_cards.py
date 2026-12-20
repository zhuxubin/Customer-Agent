from app.services.cards import (
    build_aftersale_confirm_card,
    build_aftersale_progress_card,
    build_coupon_card,
    build_orders_card,
    build_product_card,
)


def sample_product(claimed: bool = False):
    return {
        "id": 1,
        "name": "轻行犬用胸背带",
        "subtitle": "海湾蓝 / S 至 XL 码",
        "description": "说明",
        "image_key": "harness",
        "original_price": 129,
        "sale_price": 129,
        "size_chart": [
            {"name": "S", "min": 32, "max": 39},
            {"name": "M", "min": 40, "max": 47},
        ],
        "skus": [{"id": 1, "title": "海湾蓝 / M 码", "price": 129, "stock": 10}],
        "coupon": {
            "id": 1,
            "title": "满 100 减 20",
            "threshold_amount": 100,
            "discount_amount": 20,
            "valid_days": 7,
            "per_user_limit": 1,
            "description": "规则",
            "product_id": 1,
            "product_name": "轻行犬用胸背带",
            "claimed": claimed,
        },
    }


def test_product_card_price_and_claim_action():
    card = build_product_card(sample_product(claimed=False))
    assert card["type"] == "product"
    assert card["price"] == 109
    assert card["price_label"] == "券后价"
    claim_actions = [a for a in card["actions"] if a.get("action") == "claim_coupon"]
    assert len(claim_actions) == 1 and claim_actions[0]["coupon_id"] == 1
    assert any(a.get("target") == "size_table" for a in card["actions"])

    claimed_card = build_product_card(sample_product(claimed=True))
    assert claimed_card["price"] == 129
    assert claimed_card["price_label"] == "价格"
    assert not any(a.get("action") == "claim_coupon" for a in claimed_card["actions"])
    assert any(a.get("disabled") for a in claimed_card["actions"])

    # 无尺码表的商品不出现「尺码表」入口
    no_size = sample_product(claimed=False)
    no_size["size_chart"] = []
    no_size["coupon"] = None
    no_size_card = build_product_card(no_size)
    assert not any(a.get("target") == "size_table" for a in no_size_card["actions"])
    assert not any(a.get("target") == "coupon_rules" for a in no_size_card["actions"])


def test_coupon_card_and_aftersale_cards():
    coupon_card = build_coupon_card([sample_product(False)["coupon"]])
    assert coupon_card["type"] == "coupon"
    assert coupon_card["coupons"][0]["title"] == "满 100 减 20"

    confirm = build_aftersale_confirm_card(
        {
            "order_id": 2,
            "order_no_tail": "7603",
            "item": {
                "product_name": "轻行犬用胸背带",
                "sku_title": "海湾蓝 / S 码",
                "quantity": 1,
                "image_key": "harness",
            },
            "original_title": "海湾蓝 / S 码",
            "target_title": "M 码",
            "reason": "尺码偏小",
            "quantity": 1,
            "type": "exchange",
            "type_label": "换货",
            "allowed_targets": ["S 码", "M 码", "L 码", "XL 码"],
            "allowed_reasons": ["尺码偏小", "选错规格"],
        }
    )
    assert confirm["type"] == "aftersale_confirm"
    assert [a["action"] for a in confirm["actions"]] == ["modify_aftersale", "confirm_aftersale"]

    progress = build_aftersale_progress_card(
        {
            "ticket_no": "SH20261219001",
            "type": "exchange",
            "type_label": "换货",
            "status": "pending_review",
            "status_label": "待审核",
            "order_id": 2,
            "order_no_tail": "7603",
            "item": {
                "product_name": "轻行犬用胸背带",
                "sku_title": "海湾蓝 / S 码",
                "quantity": 1,
                "image_key": "harness",
            },
            "original_title": "海湾蓝 / S 码",
            "target_title": "M 码",
            "reason": "尺码偏小",
            "quantity": 1,
        }
    )
    assert progress["type"] == "aftersale_progress"
    assert progress["ticket_no"] == "SH20261219001"
    assert progress["tag"] == "待审核"


def test_orders_card_actions_follow_order_status():
    orders = [
        {
            "id": 1,
            "order_no_tail": "3892",
            "status": "shipping",
            "status_label": "运输中",
            "paid_amount": 168,
            "item": {
                "product_name": "鲜鸡全价成猫粮",
                "sku_title": "鸡肉味 / 2 kg",
                "quantity": 1,
                "image_key": "food",
            },
            "shipment": {"carrier": "顺丰速运", "tracking_no": "SF•••• 5861", "eta_text": ""},
            "aftersale": None,
        },
        {
            "id": 2,
            "order_no_tail": "7603",
            "status": "delivered",
            "status_label": "已签收",
            "paid_amount": 109,
            "item": {
                "product_name": "轻行犬用胸背带",
                "sku_title": "海湾蓝 / S 码",
                "quantity": 1,
                "image_key": "harness",
            },
            "shipment": None,
            "aftersale": None,
        },
    ]
    card = build_orders_card(orders)
    assert card["type"] == "orders"
    first_labels = [a["label"] for a in card["orders"][0]["actions"]]
    second_labels = [a["label"] for a in card["orders"][1]["actions"]]
    assert "查看物流" in first_labels
    assert "申请售后" in second_labels
