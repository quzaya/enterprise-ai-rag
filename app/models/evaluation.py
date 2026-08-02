"""
评测数据模型 — EvaluationDataset, EvaluationTask, EvaluationResult

三表关系:
  EvaluationDataset (题目集) → EvaluationTask (评测任务) → EvaluationResult (逐题结果)
  每个 Dataset 属于一个 KnowledgeBase + 一个 User
  每个 Task 关联一个 Dataset，执行后生成多条 Results
"""

from datetime import datetime

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey, Text, JSON,
)
from sqlalchemy.orm import relationship

from app.models.base import Base


class EvaluationDataset(Base):
    """评测数据集 — 存储问答对"""

    __tablename__ = "evaluation_datasets"

    id = Column(Integer, primary_key=True, index=True)
    kb_id = Column(Integer, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    name = Column(String(200), nullable=False)
    source = Column(String(20), default="manual")  # "manual" | "ai_generated"
    items = Column(JSON, nullable=False)  # [{"question": "...", "ground_truth": "..."?}, ...]
    item_count = Column(Integer, default=0)

    created_at = Column(DateTime, default=datetime.utcnow)

    # 关系
    knowledge_base = relationship("KnowledgeBase", back_populates="datasets")
    user = relationship("User", backref="datasets")
    tasks = relationship(
        "EvaluationTask", back_populates="dataset",
        cascade="all, delete-orphan",
    )


class EvaluationTask(Base):
    """评测任务 — 一次完整的 RAGAS 评测运行"""

    __tablename__ = "evaluation_tasks"

    id = Column(Integer, primary_key=True, index=True)
    kb_id = Column(Integer, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    dataset_id = Column(Integer, ForeignKey("evaluation_datasets.id", ondelete="CASCADE"), nullable=False)

    # 状态与进度
    status = Column(String(20), default="pending")  # pending → running → completed / failed
    progress = Column(Integer, default=0)  # 已完成题目数
    total_items = Column(Integer, default=0)  # 总题目数

    # 聚合指标 (5 项核心指标的平均值)
    avg_faithfulness = Column(Float)
    avg_answer_relevancy = Column(Float)
    avg_context_precision = Column(Float)
    avg_context_recall = Column(Float)
    avg_answer_correctness = Column(Float)
    overall_score = Column(Float)  # 综合加权评分

    # 性能指标
    duration_seconds = Column(Float)  # 评测总耗时

    # 错误信息 (status=failed 时记录)
    error_message = Column(Text)

    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)

    # 关系
    knowledge_base = relationship("KnowledgeBase", back_populates="eval_tasks")
    user = relationship("User", backref="eval_tasks")
    dataset = relationship("EvaluationDataset", back_populates="tasks")
    results = relationship(
        "EvaluationResult", back_populates="task",
        cascade="all, delete-orphan",
    )


class EvaluationResult(Base):
    """评测结果 — 每道题的详细评分"""

    __tablename__ = "evaluation_results"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("evaluation_tasks.id", ondelete="CASCADE"), nullable=False)

    question = Column(Text, nullable=False)
    answer = Column(Text)          # LLM 生成的答案
    contexts = Column(JSON)        # 检索到的上下文 [text, ...]
    ground_truth = Column(Text)    # 参考答案（可选）

    # 5 项 RAGAS 指标 (0.0 ~ 1.0)
    faithfulness = Column(Float)
    answer_relevancy = Column(Float)
    context_precision = Column(Float)
    context_recall = Column(Float)
    answer_correctness = Column(Float)

    # 关系
    task = relationship("EvaluationTask", back_populates="results")
