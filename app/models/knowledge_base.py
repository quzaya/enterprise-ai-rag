from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.models.base import Base


class KnowledgeBase(Base):
    """知识库 — 每个用户可创建多个"""

    __tablename__ = "knowledge_bases"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)

    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    owner = relationship("User", back_populates="knowledge_bases")
    documents = relationship("Document", back_populates="knowledge_base", cascade="all, delete-orphan")
    chat_sessions = relationship(
        "ChatSession", back_populates="knowledge_base", cascade="all, delete-orphan"
    )
    datasets = relationship(
        "EvaluationDataset", back_populates="knowledge_base", cascade="all, delete-orphan"
    )
    eval_tasks = relationship(
        "EvaluationTask", back_populates="knowledge_base", cascade="all, delete-orphan"
    )
