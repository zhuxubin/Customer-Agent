from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "postgresql+asyncpg://xiaoke:xiaoke@localhost:5432/xiaoke_cs"
    REDIS_URL: str = "redis://localhost:6379/0"

    ARK_API_KEY: str = ""
    ARK_BASE_URL: str = "https://ark.cn-beijing.volces.com/api/v3"
    ARK_CHAT_MODEL: str = "doubao-seed-1-6-250615"
    ARK_EMBEDDING_MODEL: str = "doubao-embedding-large-text-250515"
    EMBEDDING_DIM: int = 2048
    AI_FAKE: bool = False

    JWT_SECRET: str = "xiaoke-cs-dev-secret-change-me"
    JWT_EXPIRE_MINUTES: int = 1440

    MCP_SERVER_URL: str = "http://localhost:8001/mcp"

    LANGFUSE_ENABLED: bool = False
    LANGFUSE_HOST: str = "http://localhost:3000"
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""

    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000

    @property
    def use_fake_ai(self) -> bool:
        """未配置 ARK_API_KEY 或显式开启 AI_FAKE 时使用内置规则假模型。"""
        return self.AI_FAKE or not self.ARK_API_KEY.strip()

    @property
    def use_langfuse(self) -> bool:
        """仅在显式启用、密钥齐全且使用真实模型时开启 Langfuse 追踪。"""
        return (
            self.LANGFUSE_ENABLED
            and bool(self.LANGFUSE_PUBLIC_KEY.strip())
            and bool(self.LANGFUSE_SECRET_KEY.strip())
            and not self.use_fake_ai
        )

    @property
    def psycopg_dsn(self) -> str:
        return self.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
