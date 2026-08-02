"""聊天请求/响应 Schema"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ─── 请求 ────────────────────────────────

class ChatRequest(BaseModel):
    """RAG 问答请求"""
    question: str = Field(..., min_length=1, max_length=5000)
    session_id: Optional[int] = None  # None 则自动创建新会话


class SessionCreate(BaseModel):
    """创建会话"""
    title: Optional[str] = Field(None, max_length=200)


class SessionUpdate(BaseModel):
    """更新会话标题"""
    title: str = Field(..., min_length=1, max_length=200)


# ─── 响应 ────────────────────────────────

class MessageResponse(BaseModel):
    """消息响应"""
    id: int
    role: str
    content: str
    created_at: datetime

    class Config:
        from_attributes = True


class SessionResponse(BaseModel):
    """会话响应"""
    id: int
    kb_id: int
    title: Optional[str]
    created_at: datetime
    updated_at: datetime
    messages: list[MessageResponse] = []

    class Config:
        from_attributes = True


class SessionListItem(BaseModel):
    """会话列表项（不含消息）"""
    id: int
    kb_id: int
    title: Optional[str]
    created_at: datetime
    updated_at: datetime
    message_count: int = 0

    class Config:
        from_attributes = True
