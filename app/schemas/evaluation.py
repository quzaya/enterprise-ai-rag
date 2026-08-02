"""评测 Pydantic Schema"""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field


# ─── 数据集 ──────────────────────────────

class DatasetItem(BaseModel):
    """单条评测题目"""
    question: str
    ground_truth: Optional[str] = None


class DatasetCreate(BaseModel):
    """创建数据集"""
    name: str = Field(..., min_length=1, max_length=200)
    source: str = "manual"  # "manual" | "ai_generated"
    items: List[DatasetItem] = Field(..., min_length=1, max_length=100)
    # AI 生成时需要的参数
    ai_generate_count: Optional[int] = Field(None, ge=1, le=50)


class DatasetResponse(BaseModel):
    """数据集响应"""
    id: int
    kb_id: int
    name: str
    source: str
    item_count: int
    created_at: datetime

    class Config:
        from_attributes = True


class DatasetDetail(DatasetResponse):
    """数据集详情（含全部题目）"""
    items: List[DatasetItem]


# ─── 评测任务 ────────────────────────────

class TaskCreate(BaseModel):
    """创建评测任务"""
    dataset_id: int


class TaskResponse(BaseModel):
    """评测任务响应（简要）"""
    id: int
    kb_id: int
    dataset_id: int
    status: str
    progress: int
    total_items: int
    overall_score: Optional[float] = None
    duration_seconds: Optional[float] = None
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


# ─── 逐题结果 ────────────────────────────

class ResultItem(BaseModel):
    """单题评测结果"""
    id: int
    question: str
    answer: Optional[str] = None
    contexts: Optional[List[str]] = None
    ground_truth: Optional[str] = None
    faithfulness: Optional[float] = None
    answer_relevancy: Optional[float] = None
    context_precision: Optional[float] = None
    context_recall: Optional[float] = None
    answer_correctness: Optional[float] = None

    class Config:
        from_attributes = True


# ─── 评测报告 ────────────────────────────

class EvalMetrics(BaseModel):
    """聚合指标"""
    avg_faithfulness: Optional[float] = None
    avg_answer_relevancy: Optional[float] = None
    avg_context_precision: Optional[float] = None
    avg_context_recall: Optional[float] = None
    avg_answer_correctness: Optional[float] = None
    overall_score: Optional[float] = None


class EvalReport(BaseModel):
    """评测报告"""
    task: TaskResponse
    metrics: EvalMetrics
    results: List[ResultItem]
    interpretation: dict  # {"strength": "...", "weakness": "...", "suggestion": "..."}


# ─── 仪表盘 ──────────────────────────────

class DashboardResponse(BaseModel):
    """评测仪表盘数据"""
    kb_id: int
    kb_name: str
    latest_task: Optional[TaskResponse] = None
    latest_metrics: Optional[EvalMetrics] = None
    task_count: int = 0
    trend: Optional[dict] = None  # 最近 2 次评测的趋势变化
