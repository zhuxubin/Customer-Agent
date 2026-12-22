"""幂等种子脚本：写入演示账号、商品、订单、物流、优惠券与知识库。

用法（在 backend 目录下）：python -m scripts.seed
默认库中已有用户时跳过；设置 FORCE_RESEED=1 可强制清空重建。
"""
from __future__ import annotations

import asyncio
import hashlib
import math
import os
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal, engine
from app.models import (
    Agent,
    Coupon,
    KnowledgeChunk,
    KnowledgeDocument,
    Order,
    OrderItem,
    Product,
    ProductSku,
    Shipment,
    ShipmentEvent,
    User,
)

SHANGHAI = ZoneInfo("Asia/Shanghai")
DEMO_PASSWORD = "demo1234"

TABLES_IN_TRUNCATE = (
    "messages, sessions, aftersales, shipment_events, shipments, order_items, orders, "
    "user_coupons, coupons, product_skus, products, knowledge_chunks, knowledge_documents, "
    "agents, users"
)


# ---------------------------------------------------------------------------
# 向量化（算法与 mcp-server/embedding.py 保持一致）
# ---------------------------------------------------------------------------

def _hash_embedding(text: str, dim: int) -> list[float]:
    vec = [0.0] * dim
    cleaned = re.sub(r"\s+", "", text.lower())
    tokens: list[str] = list(cleaned)
    tokens += [cleaned[i : i + 2] for i in range(len(cleaned) - 1)]
    if not tokens:
        tokens = ["∅"]
    for token in tokens:
        digest = hashlib.md5(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class SeedEmbedder:
    def __init__(self) -> None:
        self.dim = settings.EMBEDDING_DIM
        self.fake = settings.use_fake_ai
        self.model = settings.ARK_EMBEDDING_MODEL
        self.base_url = settings.ARK_BASE_URL.rstrip("/")
        self._client = None

    @property
    def is_multimodal(self) -> bool:
        """doubao-embedding-vision 等多模态模型走 /embeddings/multimodal 接口。"""
        return "vision" in self.model.lower()

    async def _embed_multimodal(self, text_value: str) -> list[float]:
        import httpx

        payload = {
            "model": self.model,
            "input": [{"type": "text", "text": text_value}],
            "encoding_format": "float",
            "dimensions": self.dim,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self.base_url}/embeddings/multimodal",
                headers={"Authorization": f"Bearer {settings.ARK_API_KEY}"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        return [float(x) for x in data["data"]["embedding"]]

    async def embed(self, text_value: str) -> list[float]:
        if self.fake:
            return _hash_embedding(text_value, self.dim)
        if self._client is None:
            from openai import AsyncOpenAI

            self._client = AsyncOpenAI(
                api_key=settings.ARK_API_KEY, base_url=settings.ARK_BASE_URL
            )
        try:
            if self.is_multimodal:
                vector = await self._embed_multimodal(text_value)
            else:
                resp = await self._client.embeddings.create(
                    model=self.model, input=[text_value]
                )
                vector = [float(x) for x in resp.data[0].embedding]
        except Exception as exc:  # 模型未开通/网络异常时回退本地哈希向量，保证种子与检索一致
            print(f"[warn] Ark embedding 调用失败，已回退本地哈希向量：{exc}")
            self.fake = True
            return _hash_embedding(text_value, self.dim)
        if len(vector) != self.dim:
            raise RuntimeError(
                f"EMBEDDING_DIM={self.dim} 与模型 {settings.ARK_EMBEDDING_MODEL} "
                f"返回维度 {len(vector)} 不一致，请调整 .env 后重建数据库"
            )
        return vector


def split_chunks(content: str, max_len: int = 450) -> list[str]:
    paragraphs = [p.strip() for p in content.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        if current and len(current) + len(para) + 1 > max_len:
            chunks.append(current)
            current = para
        else:
            current = f"{current}\n{para}" if current else para
    if current:
        chunks.append(current)
    return chunks or [content]


# ---------------------------------------------------------------------------
# 种子内容
# ---------------------------------------------------------------------------

KNOWLEDGE_DOCS: list[dict] = [
    {
        "title": "商品说明：轻行犬用胸背带",
        "doc_type": "product",
        "product_key": "harness",
        "content": (
            "轻行犬用胸背带为透气网布材质，配可调节胸带，背部带牵引扣，适合日常遛狗与出行。"
            "海湾蓝配色，有 S、M、L、XL 四个尺码可选，原价 129 元。\n\n"
            "当前活动：轻行犬用胸背带可用满 100 减 20 的店铺券，领券后预计到手 109 元，优惠以结算页为准。"
        ),
    },
    {
        "title": "尺码指南：胸背带怎么选码",
        "doc_type": "guide",
        "product_key": "harness",
        "content": (
            "轻行犬用胸背带尺码表：S 码适合胸围 32–39 cm；M 码适合胸围 40–47 cm；"
            "L 码适合胸围 48–55 cm；XL 码适合胸围 56–65 cm。\n\n"
            "测量方法：让狗狗自然站立，用软尺绕前腿后方胸部最宽处量一圈，贴合毛发但不要勒紧，再对照尺码表选择。"
        ),
    },
    {
        "title": "商品说明：鲜鸡全价成猫粮",
        "doc_type": "product",
        "product_key": "food",
        "content": (
            "鲜鸡全价成猫粮为鸡肉配方，每袋 2 kg，售价 168 元，适合成年猫。\n\n"
            "开封后请封紧袋口，放在阴凉干燥处保存，避免阳光直射，并尽快喂食完毕。"
        ),
    },
    {
        "title": "商品说明：深海鱼全价幼猫粮",
        "doc_type": "product",
        "product_key": "kitten_food",
        "content": (
            "深海鱼全价幼猫粮为三文鱼配方，每袋 1.5 kg，售价 139 元，适合 2–12 月龄幼猫，"
            "添加 DHA 与牛磺酸，颗粒更小便于幼猫咀嚼。\n\n"
            "换粮请用 7 天左右循序渐进过渡；开封后请封紧袋口，放在阴凉干燥处保存。"
        ),
    },
    {
        "title": "商品说明：冻干鸡肉粒零食",
        "doc_type": "product",
        "product_key": "freeze_dried",
        "content": (
            "冻干鸡肉粒零食为单一鸡肉配方，猫犬通用，-35℃ 冻干锁鲜，可作训练奖励或拌入主粮。"
            "100 g 售价 59 元，200 g 售价 99 元。\n\n"
            "每日喂食量建议不超过主粮的 10%，开封后请密封并在 30 天内喂完，介意受潮可冷藏保存。"
        ),
    },
    {
        "title": "商品说明：豆腐猫砂 · 原味除臭",
        "doc_type": "product",
        "product_key": "litter",
        "content": (
            "豆腐猫砂采用植物豆腐渣原料，原味无香精，结团快、粉尘低，可直接冲入马桶。"
            "6 L 售价 79 元，12 L 售价 139 元。\n\n"
            "建议铺砂厚度 5–6 cm，每日清理结团；开封后请放在阴凉干燥处，避免受潮。"
        ),
    },
    {
        "title": "商品说明：逗猫棒玩具套装",
        "doc_type": "product",
        "product_key": "toy",
        "content": (
            "逗猫棒玩具套装包含羽毛逗猫棒、剑麻球与布艺小老鼠各一件，混色三件套售价 39 元。\n\n"
            "使用时请在旁看护，避免猫咪吞食线绳；玩具出现破损请及时更换。"
        ),
    },
    {
        "title": "商品说明：轻行反光牵引绳",
        "doc_type": "product",
        "product_key": "leash",
        "content": (
            "轻行反光牵引绳可与轻行胸背带搭配使用，长度 1.5 m，海湾蓝配色，夜间反光织带更醒目，售价 69 元。\n\n"
            "遛狗时请握紧手柄并注意来往车辆，避免牵引绳缠绕；不可用于拴养。"
        ),
    },
    {
        "title": "售后政策：退换货规则",
        "doc_type": "policy",
        "product_key": "harness",
        "content": (
            "胸背带签收 7 天内，未使用且吊牌齐全，可申请换货。提交申请后请等待人工审核，审核通过后再寄回原商品。\n\n"
            "宠粮等食品类商品如无质量问题不支持退换；如遇质量问题请联系人工客服处理。"
        ),
    },
    {
        "title": "优惠活动规则：满 100 减 20",
        "doc_type": "policy",
        "product_key": "harness",
        "content": (
            "轻行犬用胸背带单笔订单满 100 元可减 20 元，每人限领一张，领取后 7 天内有效，"
            "不与其他店铺券叠加，优惠以结算页为准。"
        ),
    },
    {
        "title": "常见问题 FAQ",
        "doc_type": "faq",
        "product_key": None,
        "content": (
            "修改收货地址：订单发货后修改地址需要配送员确认，可转人工客服协助跟进。\n\n"
            "放驿站代收：需要配送员确认驿站能否代收，可转人工客服，客服会把订单和对话记录一并查看。\n\n"
            "物流查询：猫粮订单由顺丰速运配送，可在「我的订单」查看物流轨迹与预计送达时间。\n\n"
            "人工客服：在对话中点击「转人工」或输入“转人工”，系统会为你排队接入人工客服，接入后会看到之前的对话和订单。"
        ),
    },
]


CATEGORY_DESCRIPTIONS = {
    "主粮": "{name}配方营养均衡，颗粒大小适中，适合日常主食喂养。换粮请循序渐进，开封后请封紧袋口并置于阴凉干燥处保存。",
    "零食": "{name}精选食材制作，可用于日常奖励或训练互动。请根据宠物体型适量喂食，开封后请密封保存并尽快喂完。",
    "日用": "{name}，帮助保持居家环境干净清爽。请放置于阴凉干燥处，开封后请尽快使用。",
    "玩具": "{name}，适合与宠物互动玩耍，增进感情。使用时请在旁看护，出现破损请及时更换。",
    "宠物出行": "{name}，让外出更从容安心。使用后请清洁并晾干，存放于通风处。",
    "清洁护理": "{name}，温和配方，适合日常清洁护理使用。请置于儿童不易触及处，避免接触眼睛。",
    "窝垫家具": "{name}，为宠物提供舒适自在的休息空间。外套可拆洗，日常可用湿布擦拭或吸尘器清洁。",
    "食具饮水": "{name}，食品级材质，安全易清洗。请定期清洗并保持干燥。",
}

CATEGORY_IMAGE_KEYS = {
    "主粮": "food",
    "零食": "food",
    "日用": "litter",
    "玩具": "toy",
    "宠物出行": "harness",
    "清洁护理": "care",
    "窝垫家具": "bed",
    "食具饮水": "bowl",
}


def infer_pet_type(name: str, category: str) -> str:
    """根据商品名与品类推断适用宠物：cat / dog / both。"""
    if "犬猫" in name or "猫犬" in name:
        return "both"
    has_cat = "猫" in name
    has_dog = "犬" in name or "狗" in name
    if has_cat and has_dog:
        return "both"
    if has_cat:
        return "cat"
    if has_dog:
        return "dog"
    if category == "宠物出行" and any(k in name for k in ("胸背", "牵引", "车载安全座椅")):
        return "dog"
    if category == "玩具" and any(k in name for k in ("咬绳", "飞盘")):
        return "dog"
    if category == "日用" and "猫砂" in name:
        return "cat"
    return "both"


def build_extra_catalog() -> list[tuple[str, str, list[tuple[str, int]]]]:
    """生成额外 93 个 SPU / 188 个 SKU，与 7 个核心商品合计 100 SPU / 200 SKU。"""
    specs: list[tuple[str, str, list[tuple[str, int]]]] = []

    def add(category: str, items: list[tuple[str, list[tuple[str, int]]]]) -> None:
        for name, skus in items:
            specs.append((name, category, skus))

    add(
        "主粮",
        [
            ("乐享鸡肉全价成猫粮", [("鸡肉味 / 2 kg", 149), ("鸡肉味 / 5 kg", 319)]),
            ("乐享三文鱼全价成猫粮", [("三文鱼味 / 2 kg", 159), ("三文鱼味 / 5 kg", 339)]),
            ("轻野鸭肉全价成猫粮", [("鸭肉味 / 1.5 kg", 129), ("鸭肉味 / 4 kg", 279)]),
            ("优选牛肉全价成猫粮", [("牛肉味 / 2 kg", 169), ("牛肉味 / 6 kg", 399)]),
            ("海洋金枪鱼全价成猫粮", [("金枪鱼味 / 1.5 kg", 139), ("金枪鱼味 / 4.5 kg", 299)]),
            ("牧场鸡肉全价幼猫粮", [("鸡肉味 / 1.5 kg", 145), ("鸡肉味 / 4 kg", 309)]),
            ("乐享三文鱼全价幼猫粮", [("三文鱼味 / 1.5 kg", 155), ("三文鱼味 / 4 kg", 329)]),
            ("优选牛肉全价幼猫粮", [("牛肉味 / 1.5 kg", 165), ("牛肉味 / 4 kg", 349)]),
            ("乐享鸡肉老年猫粮", [("鸡肉味 / 2 kg", 139), ("鸡肉味 / 5 kg", 299)]),
            ("轻野兔肉全价猫粮", [("兔肉味 / 1.5 kg", 169), ("兔肉味 / 4 kg", 369)]),
            ("乐享鸡肉全价成犬粮", [("鸡肉味 / 2.5 kg", 129), ("鸡肉味 / 7.5 kg", 299)]),
            ("优选牛肉全价成犬粮", [("牛肉味 / 2.5 kg", 139), ("牛肉味 / 7.5 kg", 319)]),
            ("轻野鸭肉全价成犬粮", [("鸭肉味 / 2.5 kg", 135), ("鸭肉味 / 7.5 kg", 309)]),
            ("海洋三文鱼全价成犬粮", [("三文鱼味 / 2 kg", 149), ("三文鱼味 / 6 kg", 349)]),
            ("牧场鸡肉全价幼犬粮", [("鸡肉味 / 2 kg", 139), ("鸡肉味 / 5 kg", 319)]),
            ("乐享牛肉全价幼犬粮", [("牛肉味 / 2 kg", 145), ("牛肉味 / 5 kg", 329)]),
            ("优选羊肉全价成犬粮", [("羊肉味 / 2.5 kg", 155), ("羊肉味 / 7.5 kg", 359)]),
            ("轻野鹿肉全价猫粮", [("鹿肉味 / 1.5 kg", 179), ("鹿肉味 / 4 kg", 389)]),
        ],
    )
    add(
        "零食",
        [
            ("三文鱼冻干猫零食", [("原味 / 60 g", 49), ("原味 / 120 g", 85)]),
            ("金枪鱼猫条", [("混合口味 / 30 支", 39), ("金枪鱼味 / 60 支", 69)]),
            ("鸡肉冻干犬零食", [("原味 / 100 g", 55), ("原味 / 200 g", 95)]),
            ("牛肉粒犬用零食", [("原味 / 150 g", 49), ("原味 / 300 g", 89)]),
            ("洁齿磨牙棒", [("鸡肉味 / 10 支", 45), ("鸡肉味 / 20 支", 79)]),
            ("小猫饼干", [("鸡肉味 / 80 g", 29), ("三文鱼味 / 160 g", 49)]),
            ("冻干蛋黄粒零食", [("原味 / 50 g", 45), ("原味 / 100 g", 79)]),
            ("风干鸭肉条", [("原味 / 120 g", 42), ("原味 / 240 g", 75)]),
            ("羊奶酪宠物零食", [("原味 / 60 粒", 39), ("原味 / 120 粒", 69)]),
            ("猫薄荷洁牙饼干", [("原味 / 70 g", 32), ("原味 / 140 g", 55)]),
            ("鸡肉绕薯条", [("原味 / 10 支", 36), ("原味 / 20 支", 65)]),
            ("鳕鱼冻干犬猫零食", [("原味 / 60 g", 58), ("原味 / 120 g", 99)]),
            ("宠物奶酪块", [("原味 / 100 g", 35), ("原味 / 200 g", 62)]),
            ("混合冻干桶", [("六拼 / 500 g", 129), ("六拼 / 1 kg", 239)]),
            ("洁齿软肉干", [("原味 / 100 g", 38), ("原味 / 200 g", 69)]),
            ("羊奶布丁猫零食", [("原味 / 12 杯", 42), ("原味 / 24 杯", 75)]),
        ],
    )
    add(
        "日用",
        [
            ("原味膨润土猫砂", [("原味 / 10 kg", 59), ("原味 / 20 kg", 105)]),
            ("绿茶除臭混合猫砂", [("绿茶味 / 6 L", 75), ("绿茶味 / 12 L", 135)]),
            ("活性炭除臭猫砂", [("原味 / 6 L", 69), ("原味 / 12 L", 125)]),
            (
                "豆腐混合猫砂",
                [("原味 / 6 L", 72), ("原味 / 12 L", 129), ("原味 / 18 L", 179)],
            ),
            ("加厚宠物尿垫", [("S 码 / 50 片", 49), ("L 码 / 50 片", 69)]),
            ("可降解拾便袋", [("绿色 / 8 卷", 25), ("绿色 / 16 卷", 45)]),
            ("宠物除臭喷雾", [("清新味 / 300 ml", 39), ("清新味 / 500 ml", 59)]),
            ("宠物湿巾", [("无香 / 80 抽", 22), ("无香 / 160 抽", 39)]),
            ("猫砂除臭珠", [("原味 / 400 g", 29), ("原味 / 800 g", 49)]),
            ("双层猫砂垫", [("灰色 / 60×45 cm", 45), ("灰色 / 80×60 cm", 65)]),
            ("宠物粘毛滚筒", [("两卷装", 29), ("四卷装", 49)]),
            ("宠物足部清洁泡沫", [("无香 / 200 ml", 35), ("无香 / 400 ml", 55)]),
            ("宠物垃圾袋收纳盒", [("灰色 / 1 个", 19), ("灰色 / 2 个", 33)]),
            ("宠物空气清新剂", [("柑橘味 / 400 ml", 32), ("柑橘味 / 800 ml", 52)]),
        ],
    )
    add(
        "玩具",
        [
            ("耐咬橡胶漏食球", [("黄色 / M 码", 39), ("黄色 / L 码", 55)]),
            ("羽毛逗猫棒替换装", [("混色 / 5 支", 19), ("混色 / 10 支", 33)]),
            ("剑麻猫抓板", [("圆形 / 40 cm", 49), ("椭圆形 / 50 cm", 69)]),
            ("瓦楞纸猫抓窝", [("原色 / 45 cm", 69), ("原色 / 55 cm", 95)]),
            ("发声小黄鸭", [("黄色 / 1 只", 18), ("黄色 / 3 只", 42)]),
            ("棉绳咬绳玩具", [("混色 / 1 根", 25), ("混色 / 2 根", 45)]),
            ("益智漏食陀螺", [("绿色 / 1 个", 45), ("绿色 / 2 个", 79)]),
            ("猫咪隧道玩具", [("藏青色 / 1 个", 59), ("藏青色 / 2 个", 99)]),
            ("宠物飞盘", [("蓝色 / 18 cm", 26), ("蓝色 / 22 cm", 36)]),
            ("毛绒老鼠玩具", [("混色 / 3 只", 16), ("混色 / 6 只", 28)]),
            ("自动滚动逗猫球", [("蓝色 / 1 个", 49), ("蓝色 / 2 个", 85)]),
            ("响纸藏食玩具", [("橙色 / 1 个", 29), ("橙色 / 2 个", 49)]),
        ],
    )
    add(
        "宠物出行",
        [
            ("轻便宠物外出包", [("灰色 / S 码", 129), ("灰色 / L 码", 179)]),
            ("透气宠物航空箱", [("米白 / 小号", 169), ("米白 / 中号", 229)]),
            ("宠物车载安全座椅", [("灰色 / 均码", 199), ("棕色 / 大号", 239)]),
            ("便携折叠饮水碗", [("蓝色 / 300 ml", 29), ("蓝色 / 600 ml", 45)]),
            ("宠物外出水杯", [("蓝色 / 200 ml", 49), ("蓝色 / 400 ml", 69)]),
            ("反光夜间遛狗牵引带", [("荧光绿 / 1.5 m", 59), ("荧光绿 / 2 m", 69)]),
            ("宠物推车雨罩", [("透明 / 常规", 59), ("透明 / 加大", 79)]),
            ("宠物安全座椅垫", [("灰色 / 单座", 89), ("灰色 / 双座", 129)]),
            ("宠物折叠便携笼", [("黑色 / S 码", 149), ("黑色 / M 码", 199)]),
            ("宠物外出背包", [("太空舱灰 / 均码", 159), ("太空舱粉 / 均码", 169)]),
        ],
    )
    add(
        "清洁护理",
        [
            ("低敏宠物沐浴露", [("燕麦味 / 300 ml", 45), ("燕麦味 / 500 ml", 65)]),
            ("宠物免洗泡沫", [("无香 / 150 ml", 39), ("无香 / 300 ml", 59)]),
            ("针梳宠物梳", [("蓝色 / 中号", 35), ("蓝色 / 大号", 45)]),
            ("宠物指甲剪", [("黄色 / 小号", 25), ("黄色 / 大号", 35)]),
            ("宠物牙刷套装", [("薄荷味 / 单支", 32), ("薄荷味 / 双支", 52)]),
            ("宠物洁耳液", [("温和型 / 100 ml", 42), ("温和型 / 200 ml", 62)]),
            ("宠物洁眼湿巾", [("无香 / 60 片", 29), ("无香 / 120 片", 45)]),
            ("宠物除蚤梳", [("绿色 / 均码", 22), ("蓝色 / 均码", 26)]),
            ("宠物毛发开结喷雾", [("无香 / 250 ml", 48), ("无香 / 500 ml", 72)]),
            ("宠物剃毛电推剪", [("白色 / 基础款", 119), ("白色 / 静音款", 169)]),
        ],
    )
    add(
        "窝垫家具",
        [
            ("四季通用宠物窝", [("米色 / M 码", 129), ("米色 / L 码", 169)]),
            ("记忆棉护脊狗窝", [("深蓝 / M 码", 199), ("深蓝 / L 码", 259)]),
            ("夏季凉感宠物垫", [("浅蓝 / M 码", 79), ("浅蓝 / L 码", 109)]),
            ("半封闭猫咪窝", [("粉色 / 均码", 119), ("灰色 / 均码", 139)]),
            ("实木猫爬架", [("原木色 / 小号", 259), ("原木色 / 大号", 389)]),
            ("宠物沙发垫", [("灰色 / 60×40 cm", 89), ("灰色 / 90×60 cm", 139)]),
            ("瓦楞纸猫屋", [("原色 / 小号", 99), ("原色 / 大号", 149)]),
        ],
    )
    add(
        "食具饮水",
        [
            ("陶瓷高脚宠食碗", [("米白 / 小号", 49), ("米白 / 大号", 69)]),
            ("双碗倾斜宠食盆", [("燕麦黄 / 中号", 69), ("燕麦黄 / 大号", 89)]),
            ("慢食防噎碗", [("灰色 / 小号", 39), ("灰色 / 大号", 55)]),
            ("自动循环饮水机", [("白色 / 2 L", 149), ("白色 / 3 L", 199)]),
            ("不锈钢食盆", [("银色 / 500 ml", 35), ("银色 / 1000 ml", 49)]),
            ("宠物喂食器", [("白色 / 3 L", 199), ("白色 / 5 L", 269), ("白色 / 6 L 摄像版", 399)]),
        ],
    )
    return specs


async def reset_data() -> None:
    async with engine.begin() as conn:
        exists = await conn.scalar(text("SELECT to_regclass('public.users')"))
        if exists:
            await conn.execute(text(f"TRUNCATE TABLE {TABLES_IN_TRUNCATE} RESTART IDENTITY CASCADE"))
        # 重置 LangGraph 检查点，避免旧会话状态串到新的 session id
        has_ckpt = await conn.scalar(text("SELECT to_regclass('public.checkpoints')"))
        if has_ckpt:
            for tbl in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
                if await conn.scalar(text(f"SELECT to_regclass('public.{tbl}')")):
                    await conn.execute(text(f"TRUNCATE TABLE {tbl} CASCADE"))
    try:
        import redis.asyncio as aioredis

        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await r.delete("handoff:queue")
        await r.aclose()
    except Exception:
        pass


async def seed() -> None:
    force = os.getenv("FORCE_RESEED", "0").lower() in {"1", "true", "yes"}
    async with SessionLocal() as db:
        existing = await db.scalar(text("SELECT COUNT(*) FROM users"))
        if existing and not force:
            print("数据库已有数据，跳过种子（设置 FORCE_RESEED=1 可强制重建）")
            return
    if existing:
        await reset_data()

    now = datetime.now(SHANGHAI)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    embedder = SeedEmbedder()

    async with SessionLocal() as db:
        # ===== 账号 =====
        customer = User(
            username="lin",
            password_hash=hash_password(DEMO_PASSWORD),
            role="customer",
            display_name="林同学",
        )
        agent_users = [
            User(
                username="xiaolin",
                password_hash=hash_password(DEMO_PASSWORD),
                role="agent",
                display_name="小林",
            ),
            User(
                username="xiaozhou",
                password_hash=hash_password(DEMO_PASSWORD),
                role="agent",
                display_name="周周",
            ),
            User(
                username="xiaochen",
                password_hash=hash_password(DEMO_PASSWORD),
                role="agent",
                display_name="陈晨",
            ),
        ]
        db.add_all([customer, *agent_users])
        await db.flush()
        for agent_user in agent_users:
            db.add(Agent(user_id=agent_user.id, status="offline", max_concurrent=2))

        # ===== 商品 =====
        harness = Product(
            name="轻行犬用胸背带",
            subtitle="海湾蓝 / S 至 XL 码",
            description="透气网布配可调节胸带，背部带牵引扣。请按狗狗胸围选码，穿好后确认松紧合适。",
            category="宠物出行",
            original_price=129,
            sale_price=129,
            image_key="harness",
            pet_type="dog",
            meta={
                "size_chart": [
                    {"name": "S", "min": 32, "max": 39},
                    {"name": "M", "min": 40, "max": 47},
                    {"name": "L", "min": 48, "max": 55},
                    {"name": "XL", "min": 56, "max": 65},
                ]
            },
        )
        food = Product(
            name="鲜鸡全价成猫粮",
            subtitle="鸡肉味 / 2 kg × 1",
            description="鲜鸡全价成猫粮为鸡肉配方，每袋 2 kg，适合成年猫。开封后请封紧袋口，放在阴凉干燥处。",
            category="主粮",
            original_price=168,
            sale_price=168,
            image_key="food",
            pet_type="cat",
            meta={},
        )
        kitten_food = Product(
            name="深海鱼全价幼猫粮",
            subtitle="三文鱼味 / 1.5 kg × 1",
            description=(
                "深海鱼全价幼猫粮为三文鱼配方，每袋 1.5 kg，适合 2–12 月龄幼猫，"
                "添加 DHA 与牛磺酸，颗粒更小便于幼猫咀嚼。换粮请用 7 天左右循序渐进过渡。"
            ),
            category="主粮",
            original_price=139,
            sale_price=139,
            image_key="food",
            pet_type="cat",
            meta={},
        )
        freeze_dried = Product(
            name="冻干鸡肉粒零食",
            subtitle="原味 / 100 g × 1",
            description=(
                "冻干鸡肉粒零食为单一鸡肉配方，猫犬通用，-35℃ 冻干锁鲜。"
                "每日喂食量建议不超过主粮的 10%，开封后请密封并在 30 天内喂完。"
            ),
            category="零食",
            original_price=59,
            sale_price=59,
            image_key="food",
            pet_type="both",
            meta={},
        )
        litter = Product(
            name="豆腐猫砂 · 原味除臭",
            subtitle="原味 / 6 L × 1",
            description=(
                "豆腐猫砂采用植物豆腐渣原料，原味无香精，结团快、粉尘低，可直接冲入马桶。"
                "开封后请放在阴凉干燥处，避免受潮。"
            ),
            category="日用",
            original_price=79,
            sale_price=79,
            image_key="litter",
            pet_type="cat",
            meta={},
        )
        toy = Product(
            name="逗猫棒玩具套装",
            subtitle="混色 / 三件套 × 1",
            description=(
                "逗猫棒玩具套装包含羽毛逗猫棒、剑麻球与布艺小老鼠各一件。"
                "使用时请在旁看护，线绳破损请及时更换。"
            ),
            category="玩具",
            original_price=39,
            sale_price=39,
            image_key="toy",
            pet_type="cat",
            meta={},
        )
        leash = Product(
            name="轻行反光牵引绳",
            subtitle="海湾蓝 / 1.5 m",
            description=(
                "轻行反光牵引绳可与轻行胸背带搭配使用，长度 1.5 m，夜间反光织带更醒目。"
                "遛狗时请握紧手柄并注意来往车辆。"
            ),
            category="宠物出行",
            original_price=69,
            sale_price=69,
            image_key="harness",
            pet_type="dog",
            meta={},
        )
        db.add_all([harness, food, kitten_food, freeze_dried, litter, toy, leash])
        await db.flush()

        harness_skus = [
            ProductSku(product_id=harness.id, title="海湾蓝 / S 码", price=129, stock=12),
            ProductSku(product_id=harness.id, title="海湾蓝 / M 码", price=129, stock=20),
            ProductSku(product_id=harness.id, title="海湾蓝 / L 码", price=129, stock=15),
            ProductSku(product_id=harness.id, title="海湾蓝 / XL 码", price=129, stock=8),
        ]
        food_sku = ProductSku(product_id=food.id, title="鸡肉味 / 2 kg", price=168, stock=30)
        kitten_food_sku = ProductSku(
            product_id=kitten_food.id, title="三文鱼味 / 1.5 kg", price=139, stock=26
        )
        freeze_dried_skus = [
            ProductSku(product_id=freeze_dried.id, title="原味 / 100 g", price=59, stock=40),
            ProductSku(product_id=freeze_dried.id, title="原味 / 200 g", price=99, stock=22),
        ]
        litter_skus = [
            ProductSku(product_id=litter.id, title="原味 / 6 L", price=79, stock=35),
            ProductSku(product_id=litter.id, title="原味 / 12 L", price=139, stock=18),
        ]
        toy_sku = ProductSku(product_id=toy.id, title="混色 / 三件套", price=39, stock=50)
        leash_sku = ProductSku(product_id=leash.id, title="海湾蓝 / 1.5 m", price=69, stock=24)
        db.add_all(
            [
                *harness_skus,
                food_sku,
                kitten_food_sku,
                *freeze_dried_skus,
                *litter_skus,
                toy_sku,
                leash_sku,
            ]
        )
        await db.flush()

        # ===== 扩展商品目录：93 个 SPU / 188 个 SKU（合计 100 SPU / 200 SKU）=====
        extra_products: list[tuple[Product, list[tuple[str, int]]]] = []
        for catalog_index, (name, category, sku_specs) in enumerate(build_extra_catalog()):
            first_title, first_price = sku_specs[0]
            product = Product(
                name=name,
                subtitle=f"{first_title} × 1",
                description=CATEGORY_DESCRIPTIONS[category].format(name=name),
                category=category,
                original_price=first_price,
                sale_price=first_price,
                image_key=CATEGORY_IMAGE_KEYS[category],
                pet_type=infer_pet_type(name, category),
                meta={},
            )
            db.add(product)
            await db.flush()
            for sku_index, (sku_title, sku_price) in enumerate(sku_specs):
                db.add(
                    ProductSku(
                        product_id=product.id,
                        title=sku_title,
                        price=sku_price,
                        stock=10 + (catalog_index * 7 + sku_index * 5) % 36,
                    )
                )
            extra_products.append((product, sku_specs))
        await db.flush()

        # ===== 优惠券 =====
        coupon = Coupon(
            title="满 100 减 20",
            threshold_amount=100,
            discount_amount=20,
            valid_days=7,
            per_user_limit=1,
            description="轻行犬用胸背带单笔订单满 100 元可减 20 元，每人限领一张，领取后 7 天内有效，不与其他店铺券叠加。",
            product_id=harness.id,
        )
        db.add(coupon)

        # ===== 订单：猫粮（运输中）=====
        food_order = Order(
            order_no=f"XH{today:%Y%m%d}3892",
            customer_id=customer.id,
            status="shipping",
            paid_amount=168,
            discount_amount=0,
            receiver_name="林同学",
            receiver_phone="138****1234",
            receiver_address="浙江省杭州市西湖区文三路 100 号",
            created_at=now - timedelta(hours=7),
            updated_at=now - timedelta(hours=7),
        )
        db.add(food_order)
        await db.flush()
        db.add(
            OrderItem(
                order_id=food_order.id,
                product_id=food.id,
                sku_id=food_sku.id,
                product_name=food.name,
                sku_title="鸡肉味 / 2 kg",
                quantity=1,
                unit_price=168,
            )
        )
        shipment = Shipment(
            order_id=food_order.id,
            carrier="顺丰速运",
            tracking_no="SF•••• 5861",
            eta_text="今天 14:00 – 18:00",
        )
        db.add(shipment)
        await db.flush()
        events = [
            ("顺丰速运已揽收", now - timedelta(hours=21, minutes=30)),
            ("已到达嘉兴转运中心", now - timedelta(hours=15, minutes=15)),
            ("已离开嘉兴转运中心", now - timedelta(hours=9, minutes=40)),
            ("已到达杭州西湖集散中心", now - timedelta(hours=6, minutes=25)),
        ]
        for description, occurred_at in events:
            db.add(
                ShipmentEvent(
                    shipment_id=shipment.id, description=description, occurred_at=occurred_at
                )
            )

        # ===== 订单：胸背带（已签收）=====
        harness_order = Order(
            order_no=f"XH{today:%Y%m%d}7603",
            customer_id=customer.id,
            status="delivered",
            paid_amount=109,
            discount_amount=20,
            receiver_name="林同学",
            receiver_phone="138****1234",
            receiver_address="浙江省杭州市西湖区文三路 100 号",
            created_at=now - timedelta(days=3),
            updated_at=now - timedelta(days=1),
        )
        db.add(harness_order)
        await db.flush()
        db.add(
            OrderItem(
                order_id=harness_order.id,
                product_id=harness.id,
                sku_id=harness_skus[0].id,
                product_name=harness.name,
                sku_title="海湾蓝 / S 码",
                quantity=1,
                unit_price=129,
            )
        )

        # ===== 知识库 =====
        product_ids = {
            "harness": harness.id,
            "food": food.id,
            "kitten_food": kitten_food.id,
            "freeze_dried": freeze_dried.id,
            "litter": litter.id,
            "toy": toy.id,
            "leash": leash.id,
        }
        docs_to_seed: list[dict] = list(KNOWLEDGE_DOCS)
        for product, sku_specs in extra_products:
            spec_text = "；".join(f"{title} {price} 元" for title, price in sku_specs)
            docs_to_seed.append(
                {
                    "title": f"商品说明：{product.name}",
                    "doc_type": "product",
                    "product_id": product.id,
                    "content": f"{product.description}\n\n可选规格：{spec_text}。",
                }
            )
        for doc_data in docs_to_seed:
            product_id = doc_data.get("product_id") or (
                product_ids[doc_data["product_key"]] if doc_data.get("product_key") else None
            )
            document = KnowledgeDocument(
                title=doc_data["title"], doc_type=doc_data["doc_type"], product_id=product_id
            )
            db.add(document)
            await db.flush()
            for index, chunk_text in enumerate(split_chunks(doc_data["content"])):
                embedding = await embedder.embed(chunk_text)
                db.add(
                    KnowledgeChunk(
                        document_id=document.id,
                        chunk_index=index,
                        content=chunk_text,
                        meta={"doc_type": doc_data["doc_type"], "product_id": product_id},
                        embedding=embedding,
                    )
                )

        await db.commit()

    print("种子数据写入完成：")
    print("  客户账号：lin / demo1234（林同学）")
    print("  坐席账号：xiaolin、xiaozhou、xiaochen / demo1234")
    print(
        "  商品：100 个 SPU / 200 个 SKU（含核心商品：轻行犬用胸背带、鲜鸡全价成猫粮、"
        "深海鱼全价幼猫粮、冻干鸡肉粒零食、豆腐猫砂 · 原味除臭、逗猫棒玩具套装、轻行反光牵引绳）；"
        "订单：尾号 3892、7603"
    )


if __name__ == "__main__":
    asyncio.run(seed())
