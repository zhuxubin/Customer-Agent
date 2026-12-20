"""商品咨询的 Clarification（需求澄清）文案、快捷选项与槽位判定（真实 LLM 与假模型共用）。"""
from __future__ import annotations

import re

CLARIFY_BOTH_TEXT = "好呀～想给猫咪还是狗狗挑呢？主要想买主粮、零食、玩具，还是猫砂、出行用品呀？"
CLARIFY_PET_TEXT = "是给猫咪还是狗狗用呢？"
CLARIFY_CATEGORY_TEMPLATE = "想给{pet}买主粮、零食、玩具、猫砂还是出行用品呀？"

GENERIC_OPTIONS = ["给猫咪用", "给狗狗用", "主粮", "零食 / 玩具", "猫砂", "出行用品"]
PET_OPTIONS = ["给猫咪用", "给狗狗用"]
CATEGORY_OPTIONS = ["主粮", "零食 / 玩具", "猫砂", "出行用品"]

# Catalog Match：search_products 返回的相关度分达到阈值即视为命中商品，直接推荐
MATCH_THRESHOLD = 0.32
FALLBACK_SEARCH_QUERY = "热销 推荐 通用"

NOT_FOUND_TEXT = (
    "暂时没有找到相关商品，你可以看看主粮、零食、玩具、猫砂、清洁护理或出行用品，"
    "也可以转人工帮你找找。"
)
NOT_FOUND_OPTIONS = ["主粮", "零食", "猫砂", "转人工"]

_CLARIFY_FIXED_TEXTS = {CLARIFY_BOTH_TEXT, CLARIFY_PET_TEXT}
_CLARIFY_CATEGORY_PATTERN = re.compile(r"^想给.+买主粮、零食、玩具、猫砂还是出行用品呀？$")

# 品类关键词（顺序即优先级）：命中即认为品类/用途槽位已提供
_CATEGORY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("主粮/零食", re.compile(r"吃的|食物|食品|能吃的|零嘴")),
    ("猫砂", re.compile(r"猫砂|豆腐砂|膨润土")),
    ("玩具", re.compile(r"玩具|逗猫棒|剑麻|老鼠|飞盘|漏食球")),
    ("零食", re.compile(r"零食|冻干|猫条|肉干|磨牙棒|饼干|奶酪|布丁")),
    ("主粮", re.compile(r"主粮|口粮|猫粮|狗粮|成猫|幼猫粮|幼犬粮|粮")),
    ("出行用品", re.compile(r"出行|胸背|牵引|遛狗|溜狗|航空箱|外出包|推车|携带")),
    ("清洁护理", re.compile(r"清洁|护理|沐浴|湿巾|洁眼|洁耳|牙刷|指甲剪|针梳|除蚤|推剪|洗护")),
    ("窝垫家具", re.compile(r"窝垫|猫窝|狗窝|宠物窝|猫爬架|猫屋|睡垫|凉垫|沙发垫|窝")),
    ("食具饮水", re.compile(r"食具|食盆|食碗|宠食碗|饮水机|喂食器|喂食机|慢食碗|水碗")),
]


def clarify_text_for(pet: str | None, category: str | None, *, repeat: bool = False) -> str | None:
    """根据缺失的槽位返回澄清话术；两个槽位齐全时返回 None。"""
    if pet and category:
        return None
    if not pet and not category:
        return CLARIFY_PET_TEXT if repeat else CLARIFY_BOTH_TEXT
    if not pet:
        return CLARIFY_PET_TEXT
    pet_name = "猫咪和狗狗" if pet == "猫狗" else pet
    return CLARIFY_CATEGORY_TEMPLATE.format(pet=pet_name)


def extract_slots(text: str) -> tuple[str | None, str | None]:
    """从一段客户文本提取（宠物类型, 品类/用途）。品类自带对象时自动补全宠物类型。"""
    has_cat = bool(re.search(r"猫|幼猫|小猫", text))
    has_dog = bool(re.search(r"狗|犬|幼犬|小狗", text))
    category: str | None = None
    for name, pattern in _CATEGORY_PATTERNS:
        if pattern.search(text):
            category = name
            break
    # 品类词本身已限定宠物对象（猫砂、逗猫棒、猫粮 → 猫；胸背带、牵引绳 → 狗）
    if category == "猫砂" or re.search(r"逗猫棒|猫粮", text):
        has_cat = True
    if re.search(r"胸背|牵引", text):
        has_dog = True
    pet: str | None = None
    if has_cat and has_dog:
        pet = "猫狗"
    elif has_cat:
        pet = "猫咪"
    elif has_dog:
        pet = "狗狗"
    return pet, category


def is_clarify_text(text: str | None) -> bool:
    value = (text or "").strip()
    return value in _CLARIFY_FIXED_TEXTS or bool(_CLARIFY_CATEGORY_PATTERN.match(value))


def clarify_options_for_text(text: str | None) -> list[str] | None:
    """根据澄清话术返回对应的快捷选项；非澄清话术返回 None。"""
    normalized = (text or "").strip()
    if not normalized:
        return None
    if normalized == CLARIFY_BOTH_TEXT:
        return GENERIC_OPTIONS
    if normalized == CLARIFY_PET_TEXT:
        return PET_OPTIONS
    if _CLARIFY_CATEGORY_PATTERN.match(normalized):
        return CATEGORY_OPTIONS
    # 兜底：兼容真实 LLM 的自由澄清话术（仅限简短的疑问句，避免把推荐文案误判为澄清）
    is_question = normalized.endswith(("？", "?", "呀？", "呢？"))
    looks_like_reply = bool(
        re.search(r"元|¥|￥|下单|价格|查看|挑了几款|推荐了", normalized)
    )
    if not is_question or looks_like_reply or len(normalized) > 90:
        return None
    mentions_cat_dog = bool(re.search(r"猫咪|猫", normalized)) and bool(
        re.search(r"狗狗|狗", normalized)
    )
    mentions_category = bool(re.search(r"主粮|零食|玩具|猫砂|出行用品", normalized))
    if mentions_cat_dog and mentions_category and re.search(r"想|买|挑|选", normalized):
        return GENERIC_OPTIONS
    if mentions_cat_dog and not mentions_category and re.search(r"猫咪|狗狗", normalized):
        return PET_OPTIONS
    if mentions_category and not mentions_cat_dog and re.search(
        r"想买|哪类|哪些|买什么|选哪种|品类", normalized
    ):
        return CATEGORY_OPTIONS
    return None


def not_found_options_for_text(text: str | None) -> list[str] | None:
    """目录无匹配时的话术对应的快捷选项。"""
    if re.search(r"没有找到|未找到|暂无.*商品", text or ""):
        return NOT_FOUND_OPTIONS
    return None


def pet_code(pet: str | None) -> str | None:
    """把澄清槽位里的宠物称呼映射为 search_products 的 pet_type 参数。"""
    return {"猫咪": "cat", "狗狗": "dog"}.get(pet or "")


_SLOT_CATEGORY_FILTER = {
    "主粮/零食": "主粮,零食",
    "猫砂": "日用",
    "玩具": "玩具",
    "零食": "零食",
    "主粮": "主粮",
    "出行用品": "宠物出行",
    "清洁护理": "清洁护理",
    "窝垫家具": "窝垫家具",
    "食具饮水": "食具饮水",
}


def category_filter_for(category: str | None) -> str | None:
    """把澄清槽位的品类映射为 search_products 的 category 过滤值（逗号分隔可多选）。"""
    return _SLOT_CATEGORY_FILTER.get(category or "")


_SPECIFIC_CARD_PATTERN = re.compile(
    r"胸围|尺码|选码|怎么量|怎么选|怎么样|特点|好吗|评价|多少钱|价格|保存|开封|怎么|如何"
)


def product_name_hit(name: str, text: str) -> bool:
    """客户文本是否直接点名了某个商品（含「豆腐猫砂 · 原味除臭」这类主名）。"""
    if not name:
        return False
    if name in text:
        return True
    base = name.split(" · ")[0].strip()
    return len(base) >= 3 and base in text


def should_show_product_list(text: str, products: list[dict]) -> bool:
    """宽泛需求 / 品类级咨询返回商品列表；具体商品名或明确规格保持单商品卡。"""
    if not products:
        return False
    if any(product_name_hit(str(item.get("name") or ""), text or "") for item in products[:3]):
        return False
    if _SPECIFIC_CARD_PATTERN.search(text or ""):
        return False
    return True


def list_reply_text(category: str | None, pet: str | None) -> str:
    if category == "主粮/零食":
        label = "主粮和零食"
    elif category:
        label = category
    else:
        label = "商品"
    pet_part = f"给{pet}的" if pet and pet != "猫狗" else ""
    return f"为你挑选了几款{pet_part}{label}，可以看看有没有喜欢的；想更精准也可以继续告诉我偏好～"
