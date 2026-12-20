"""在单次 AI 调用链路中传递当前客户/会话身份，供工具注入 customer_id。"""
from contextvars import ContextVar

current_customer_id: ContextVar[int] = ContextVar("current_customer_id", default=0)
current_session_id: ContextVar[int] = ContextVar("current_session_id", default=0)
