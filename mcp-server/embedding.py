"""文本向量化：优先火山方舟 Ark 的 Doubao-embedding；不可用时退化为确定性哈希向量。"""
from __future__ import annotations

import hashlib
import logging
import math
import os
import re
from typing import Any

logger = logging.getLogger(__name__)


def use_fake_embedding() -> bool:
    if os.getenv("AI_FAKE", "0").lower() in {"1", "true", "yes", "on"}:
        return True
    return not bool(os.getenv("ARK_API_KEY", "").strip())


def _hash_embedding(text: str, dim: int) -> list[float]:
    """基于字符 unigram/bigram 的哈希向量，保证离线环境下检索仍可用。"""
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


class Embedder:
    def __init__(self) -> None:
        self.dim = int(os.getenv("EMBEDDING_DIM", "2048"))
        self.model = os.getenv("ARK_EMBEDDING_MODEL", "doubao-embedding-large-text-250515")
        self.base_url = os.getenv("ARK_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3").rstrip("/")
        self.api_key = os.getenv("ARK_API_KEY", "").strip()
        self.fake = use_fake_embedding()
        self._client: Any = None
        self._fallback_warned = False

    @property
    def is_multimodal(self) -> bool:
        """doubao-embedding-vision 等多模态模型走 /embeddings/multimodal 接口。"""
        return "vision" in self.model.lower()

    def _ark_client(self) -> Any:
        if self._client is None:
            from openai import AsyncOpenAI

            self._client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)
        return self._client

    async def _embed_multimodal(self, text: str) -> list[float]:
        import httpx

        payload = {
            "model": self.model,
            "input": [{"type": "text", "text": text}],
            "encoding_format": "float",
            "dimensions": self.dim,
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{self.base_url}/embeddings/multimodal",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        return [float(x) for x in data["data"]["embedding"]]

    async def embed(self, text: str) -> list[float]:
        if self.fake:
            return _hash_embedding(text, self.dim)
        try:
            if self.is_multimodal:
                return await self._embed_multimodal(text)
            resp = await self._ark_client().embeddings.create(model=self.model, input=[text])
            return [float(x) for x in resp.data[0].embedding]
        except Exception as exc:  # 模型未开通/网络异常时回退本地哈希向量，保证 RAG 可用
            if not self._fallback_warned:
                logger.warning("Ark embedding 调用失败，已回退本地哈希向量：%s", exc)
                self._fallback_warned = True
            return _hash_embedding(text, self.dim)


_embedder: Embedder | None = None


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        _embedder = Embedder()
    return _embedder


def vector_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in vec) + "]"
