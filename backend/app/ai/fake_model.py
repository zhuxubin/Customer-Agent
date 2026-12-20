"""离线规则假模型：在未配置 ARK_API_KEY 或 AI_FAKE=1 时替代真实 LLM，复现原型中的演示场景。"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.ai.consult import (
    FALLBACK_SEARCH_QUERY,
    MATCH_THRESHOLD,
    NOT_FOUND_TEXT,
    category_filter_for,
    clarify_text_for,
    extract_slots,
    is_clarify_text,
    list_reply_text,
    pet_code,
    should_show_product_list,
)


def _parse(content: Any) -> dict[str, Any]:
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        try:
            data = json.loads(content)
            return data if isinstance(data, dict) else {"data": data}
        except Exception:
            return {}
    if isinstance(content, list):
        text = "".join(
            i.get("text", "") if isinstance(i, dict) else str(i) for i in content
        )
        return _parse(text)
    return {}


def _tool_call(name: str, args: dict[str, Any]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:12]}", "type": "tool_call"}
        ],
    )


def _clarify_chain(messages: list[BaseMessage], last_human_idx: int) -> tuple[list[str], int]:
    """沿当前连续澄清链回溯历史用户回答与澄清轮数。"""
    prior: list[str] = []
    clarify_count = 0
    idx = last_human_idx - 1
    while idx >= 0:
        message = messages[idx]
        if isinstance(message, HumanMessage):
            prior.insert(0, str(message.content))
            idx -= 1
            continue
        if (
            isinstance(message, AIMessage)
            and not message.tool_calls
            and is_clarify_text(str(message.content))
        ):
            clarify_count += 1
            idx -= 1
            continue
        break
    return prior, clarify_count


def _consult_slots(
    messages: list[BaseMessage], last_human_idx: int, current_text: str
) -> tuple[str | None, str | None, int, str]:
    """聚合澄清链中的槽位，返回 (pet, category, clarify_count, 合并查询文本)。"""
    prior, clarify_count = _clarify_chain(messages, last_human_idx)
    collected = [*prior, current_text]
    pet: str | None = None
    category: str | None = None
    for item in collected:
        item_pet, item_category = extract_slots(item)
        if item_pet:
            pet = item_pet
        if item_category:
            category = item_category
    if pet or category:
        pet_words = {"猫咪": "猫咪 猫", "狗狗": "狗狗 犬"}.get(pet or "", pet or "")
        category_words = (category or "").replace("/", " ")
        query = " ".join(
            part for part in [pet_words, category_words, current_text] if part
        ).strip()
    else:
        query = " ".join(collected).strip()
    return pet, category, clarify_count, query


def _search_call(
    query: str, pet: str | None = None, category: str | None = None
) -> AIMessage:
    args: dict[str, Any] = {"query": query}
    code = pet_code(pet)
    if code:
        args["pet_type"] = code
    category_filter = category_filter_for(category)
    if category_filter:
        args["category"] = category_filter
    return _tool_call("search_products", args)


def _last_search_query(turn: list[BaseMessage]) -> str | None:
    """当前轮里最近一次 search_products 调用使用的 query。"""
    for message in reversed(turn):
        if isinstance(message, AIMessage) and message.tool_calls:
            for tool_call in message.tool_calls:
                if tool_call.get("name") == "search_products":
                    return str((tool_call.get("args") or {}).get("query") or "")
            return None
    return None


class FakeAgentModel(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "fake-agent"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return self.bind(tools=tools, **kwargs)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._decide(messages))])

    def _decide(self, messages: list[BaseMessage]) -> AIMessage:
        last_human_idx = -1
        for i in range(len(messages) - 1, -1, -1):
            if isinstance(messages[i], HumanMessage):
                last_human_idx = i
                break
        human_text = str(messages[last_human_idx].content) if last_human_idx >= 0 else ""
        turn = messages[last_human_idx + 1 :] if last_human_idx >= 0 else messages
        results: list[tuple[str, dict[str, Any]]] = [
            (m.name or "", _parse(m.content)) for m in turn if isinstance(m, ToolMessage)
        ]
        names = [n for n, _ in results]

        def last_result(name: str) -> dict[str, Any] | None:
            for n, r in reversed(results):
                if n == name:
                    return r
            return None

        def returned(name: str) -> bool:
            return name in names

        # 已有明确结果的工具收尾
        if returned("handoff_to_human"):
            return AIMessage(content="正在为你转接人工客服，请稍候。")
        if returned("request_aftersale"):
            res = last_result("request_aftersale") or {}
            if res.get("error"):
                return AIMessage(content=f"抱歉，{res['error']}。")
            aftersale = res.get("aftersale")
            if aftersale:
                return AIMessage(
                    content=f"申请编号 {aftersale.get('ticket_no', '')}，请等待人工审核。审核通过前无需寄回。"
                )
            return AIMessage(content="已取消本次售后申请。")

        text = human_text
        _, chain_clarify_count = _clarify_chain(messages, last_human_idx)
        if re.search(r"人工|真人", text):
            intent = "human"
        elif re.search(r"售后进度|申请进度|审核", text):
            intent = "progress"
        elif re.search(r"驿站|代收", text):
            intent = "station"
        elif re.search(r"地址", text):
            intent = "address"
        elif re.search(r"量胸围|怎么量|尺码表", text):
            intent = "measure"
        elif re.search(r"能换|怎么换|退换规则|退货|退款", text):
            intent = "rules"
        elif re.search(r"换货|换成|换大|换小|申请售后|换\s*[mlx]+\s*码?|偏小", text, re.I):
            intent = "swap"
        elif re.search(r"物流|快递|到哪|发货|配送|送达", text):
            intent = "track"
        elif re.search(r"猫粮|成猫|幼猫|鸡肉|冻干|零食|主粮|开封|保存", text):
            intent = "food"
        elif re.search(r"犬|狗|胸背|胸围|尺码|选码|商品咨询|商品|猫砂|玩具|逗猫|牵引", text):
            intent = "product"
        elif re.search(r"活动|满减|券|优惠", text):
            intent = "promo"
        elif re.search(r"订单", text):
            intent = "orders"
        elif re.search(
            r"有没有|有.{1,15}(吗|嘛)|有什么|有哪些|有啥|推荐|想买|买点|买什么|看看|逛逛|销售|卖什么|卖哪些|新品|宠物|猫",
            text,
        ):
            intent = "product"
        else:
            intent = "help"
        if intent == "help" and chain_clarify_count > 0:
            # 澄清链中的简短回答（如「给猫咪用」「出行用品」）继续走商品咨询流程
            intent = "product"

        if intent == "human":
            return _tool_call("handoff_to_human", {"reason": text})
        if intent == "progress":
            if not returned("get_aftersale"):
                return _tool_call("get_aftersale", {})
            aftersale = (last_result("get_aftersale") or {}).get("aftersale")
            if aftersale:
                return AIMessage(
                    content=f"{aftersale.get('type_label', '换货')}申请 {aftersale.get('ticket_no', '')} 正在等待人工审核。"
                )
            return AIMessage(content="你还没有提交售后申请。")
        if intent == "station":
            return AIMessage(content="需要配送员确认驿站能否代收。你可以转人工，我会把猫粮订单和这段对话一并交给客服。")
        if intent == "address":
            return AIMessage(content="猫粮已经发货，修改地址需配送员确认。我可以帮你转人工跟进。")
        if intent == "measure":
            if not returned("search_products"):
                return _tool_call("search_products", {"query": "胸背带"})
            if not returned("search_knowledge"):
                return _tool_call("search_knowledge", {"query": "怎么量胸围 胸背带 尺码指南"})
            return AIMessage(
                content="让狗狗自然站立，用软尺绕前腿后方胸部最宽处量一圈，贴合毛发但不要勒紧，再对照尺码表。"
            )
        if intent == "rules":
            if not returned("search_knowledge"):
                return _tool_call("search_knowledge", {"query": text})
            return AIMessage(
                content="胸背带签收 7 天内，未使用且吊牌齐全，可申请换货。提交申请后请等审核通过再寄回。"
            )
        if intent == "swap":
            if not returned("list_orders"):
                return _tool_call("list_orders", {})
            orders = (last_result("list_orders") or {}).get("orders", [])
            candidates = [o for o in orders if o.get("status") == "delivered" and o.get("item")]
            if not candidates:
                candidates = [o for o in orders if o.get("item")]
            if not candidates:
                return AIMessage(content="没有找到可以申请售后的订单。")
            order = candidates[0]
            match = re.search(r"(XL|L|M|S)\s*码", text, re.I) or re.search(
                r"换\s*(XL|L|M|S)", text, re.I
            )
            target = f"{match.group(1).upper()} 码" if match else "M 码"
            return _tool_call(
                "request_aftersale",
                {
                    "order_id": order["id"],
                    "type": "exchange",
                    "target_title": target,
                    "reason": "尺码偏小",
                    "quantity": 1,
                },
            )
        if intent == "track":
            if not returned("get_logistics"):
                if not returned("list_orders"):
                    return _tool_call("list_orders", {})
                orders = (last_result("list_orders") or {}).get("orders", [])
                picked = None
                if "猫粮" in text:
                    picked = next(
                        (
                            o
                            for o in orders
                            if o.get("item") and "猫粮" in o["item"]["product_name"]
                        ),
                        None,
                    )
                if not picked:
                    picked = next((o for o in orders if o.get("status") == "shipping"), None) or (
                        orders[0] if orders else None
                    )
                if not picked:
                    return AIMessage(content="你还没有可查询物流的订单。")
                return _tool_call("get_logistics", {"order_id": picked["id"]})
            res = last_result("get_logistics") or {}
            logistics = res.get("logistics")
            if not logistics:
                return AIMessage(content="该订单暂时还没有物流信息。")
            events = logistics.get("events") or []
            latest = events[0]["description"] if events else "运输中"
            eta = logistics.get("eta_text") or ""
            suffix = f"，预计{eta}送达" if eta else ""
            return AIMessage(content=f"包裹最新进度：{latest}{suffix}。")
        if intent in ("food", "product"):
            pet, category, clarify_count, query = _consult_slots(messages, last_human_idx, text)
            if not returned("search_products"):
                return _search_call(query, pet, category)
            products = (last_result("search_products") or {}).get("products", [])
            top_product = products[0] if products else None
            top_score = float((top_product or {}).get("match_score") or 0.0)
            fallback_call = _last_search_query(turn) == FALLBACK_SEARCH_QUERY
            name_hit = bool(
                top_product and top_product.get("name") and str(top_product["name"]) in text
            )
            strong_pet_only = not category and bool(pet)
            threshold = MATCH_THRESHOLD * 1.8 if strong_pet_only else MATCH_THRESHOLD
            matched = bool(top_product) and (
                fallback_call
                or name_hit
                or bool(category_filter_for(category))
                or top_score >= threshold
            )
            if not matched:
                missing = clarify_text_for(pet, category, repeat=clarify_count >= 1)
                if missing and not pet and not category:
                    generic_phrase = bool(
                        re.search(
                            r"有什么|有哪些|有啥|推荐|想买|买点|买什么|东西|商品|产品|看看|逛逛",
                            text,
                        )
                    )
                    specific_item = bool(re.search(r"有没有|有.{1,15}(吗|嘛)", text))
                    if specific_item and not generic_phrase:
                        return AIMessage(content=NOT_FOUND_TEXT)
                if missing and clarify_count < 2:
                    return AIMessage(content=missing)
                if missing:
                    # 连续两轮仍模糊，兜底推荐热销/通用商品
                    return _search_call(FALLBACK_SEARCH_QUERY, pet)
                return AIMessage(content=NOT_FOUND_TEXT)
            product = top_product
            list_mode = should_show_product_list(text, products)
            if intent == "food":
                ask_knowledge = bool(
                    re.search(r"保存|开封|怎么|如何|喂|换粮|注意|多久|多少", text)
                )
                if ask_knowledge and not returned("search_knowledge"):
                    return _tool_call("search_knowledge", {"query": query})
                if ask_knowledge:
                    hits = (last_result("search_knowledge") or {}).get("hits") or []
                    if hits:
                        content = " ".join((hits[0].get("content") or "").split())
                        if content:
                            return AIMessage(content=content)
                if list_mode:
                    return AIMessage(content=list_reply_text(category, pet))
                return AIMessage(content=" ".join((product.get("description") or "").split()))
            if list_mode:
                return AIMessage(content=list_reply_text(category, pet))
            coupon = product.get("coupon")
            price = product.get("sale_price") or 0
            if coupon:
                price = round(float(price) - float(coupon.get("discount_amount") or 0), 2)
            price_display = int(price) if float(price).is_integer() else price
            coupon_sentence = (
                f"现在有 {coupon['title']} 的店铺券，领券后预计到手 {price_display} 元。"
                if coupon
                else ""
            )
            size_chart = product.get("size_chart") or []
            if size_chart:
                num_match = re.search(r"(\d{2,3}(?:\.\d+)?)\s*(?:cm|厘米|公分)?", text, re.I)
                fit = None
                if num_match:
                    num = float(num_match.group(1))
                    fit = next(
                        (s for s in size_chart if float(s["min"]) <= num <= float(s["max"])), None
                    )
                if fit:
                    return AIMessage(
                        content=f"建议选 {fit['name']} 码，适合胸围 {fit['min']}–{fit['max']} cm 的狗狗。{coupon_sentence}"
                    )
                if num_match:
                    return AIMessage(content="这个胸围没有直接匹配的尺码，建议核对尺寸后联系人工客服。")
                if re.search(r"胸围|尺码|选码|量", text):
                    return AIMessage(
                        content="可以告诉我狗狗的胸围吗？用软尺绕前腿后方最宽处量一圈，单位用厘米。"
                    )
                return AIMessage(
                    content=(
                        f"可以看看{product['name']}（{product.get('subtitle', '')}）。"
                        f"{coupon_sentence}如果想更精准，可以告诉我狗狗的胸围。"
                    )
                )
            # 非尺码类商品：基于商品描述与优惠信息作答
            desc = " ".join((product.get("description") or "").split())
            suffix = f" {coupon_sentence}" if coupon_sentence else ""
            return AIMessage(content=f"{desc}{suffix}".strip())
        if intent == "promo":
            if not returned("list_coupons"):
                return _tool_call("list_coupons", {})
            coupons = (last_result("list_coupons") or {}).get("coupons", [])
            if not coupons:
                return AIMessage(content="目前店铺暂无进行中的优惠活动。")
            coupon = coupons[0]
            product_name = coupon.get("product_name") or "指定商品"
            return AIMessage(
                content=f"{product_name}可用{coupon['title']}的店铺券，每人限领 {coupon['per_user_limit']} 张。"
            )
        if intent == "orders":
            if not returned("list_orders"):
                return _tool_call("list_orders", {})
            orders = (last_result("list_orders") or {}).get("orders", [])
            if not orders:
                return AIMessage(content="你还没有订单。")
            if len(orders) == 2:
                return AIMessage(content="你有两笔近期订单，请选择要咨询的商品。")
            return AIMessage(content=f"你有 {len(orders)} 笔近期订单，请选择要咨询的商品。")
        return AIMessage(content="你好，我是小禾。可以帮你查猫粮物流、选胸背带尺码或申请换货。")
