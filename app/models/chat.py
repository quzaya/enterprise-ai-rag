"""聊天模型 — ChatSession + ChatMessage"""

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Enum as SQLAEnum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

from app.models.base import Base


class MessageRole(str, enum.Enum):
    user = "user"
    assistant = "assistant"


class ChatSession(Base):
    """聊天会话 — 每个知识库可创建多个会话"""

    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, index=True)

    kb_id = Column(Integer, ForeignKey("knowledge_bases.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    title = Column(String(200), nullable=True)  # 自动取首条消息前30字

    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # 关联
    knowledge_base = relationship("KnowledgeBase", back_populates="chat_sessions")
    user = relationship("User", backref="chat_sessions")
    messages = relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
    )


class ChatMessage(Base):
    """聊天消息"""

    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)

    session_id = Column(Integer, ForeignKey("chat_sessions.id"), nullable=False)

    role = Column(SQLAEnum(MessageRole), nullable=False)
    content = Column(Text, nullable=False)

    created_at = Column(DateTime, server_default=func.now())

    # 关联
    session = relationship("ChatSession", back_populates="messages")
