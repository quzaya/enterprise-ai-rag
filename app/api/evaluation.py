"""
评测 API — 数据集管理 + 评测执行 + 报告查询
"""

import logging
import csv
import io
import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.evaluation import (
    DatasetCreate,
    DatasetResponse,
    DatasetDetail,
    TaskCreate,
    TaskResponse,
    ResultItem,
    EvalReport,
    EvalMetrics,
    DashboardResponse,
)
from app.services.evaluation_service import (
    create_dataset,
    get_dataset,
    list_datasets,
    delete_dataset,
    run_evaluation_task,
    get_task,
    list_tasks,
    delete_task,
    get_task_results,
    get_dashboard,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/eval")


# ─── 数据集 CRUD ─────────────────────────

@router.post("/kb/{kb_id}/datasets", response_model=DatasetResponse, status_code=201)
def create_ds(
    kb_id: int,
    data: DatasetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """创建数据集 — 手动上传或 AI 自动生成"""
    try:
        ds = create_dataset(
            db, kb_id, current_user.id,
            name=data.name,
            source=data.source,
            items=[item.model_dump() for item in data.items] if data.items else [],
            ai_generate_count=data.ai_generate_count,
        )
        return ds
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/kb/{kb_id}/datasets", response_model=List[DatasetResponse])
def list_ds(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """列出知识库下所有数据集"""
    return list_datasets(db, kb_id, current_user.id)


@router.get("/datasets/{dataset_id}", response_model=DatasetDetail)
def get_ds(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取数据集详情"""
    ds = get_dataset(db, dataset_id, current_user.id)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return ds


@router.delete("/datasets/{dataset_id}")
def delete_ds(
    dataset_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除数据集"""
    if not delete_dataset(db, dataset_id, current_user.id):
        raise HTTPException(status_code=404, detail="Dataset not found")
    return {"message": "Dataset deleted"}


# ─── 评测任务 ────────────────────────────

@router.post("/kb/{kb_id}/run", response_model=TaskResponse, status_code=201)
def run_eval(
    kb_id: int,
    data: TaskCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """启动评测任务（后台异步执行）"""
    from app.models.evaluation import EvaluationTask

    # 验证数据集
    ds = get_dataset(db, data.dataset_id, current_user.id)
    if not ds or ds.kb_id != kb_id:
        raise HTTPException(status_code=404, detail="Dataset not found")

    # 检查 LLM API Key
    from app.core.config import settings
    if not settings.LLM_API_KEY:
        raise HTTPException(
            status_code=400,
            detail="请先配置 LLM_API_KEY 环境变量"
        )

    # 创建任务
    task = EvaluationTask(
        kb_id=kb_id,
        user_id=current_user.id,
        dataset_id=data.dataset_id,
        status="pending",
        total_items=ds.item_count,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # 后台异步执行
    background_tasks.add_task(run_evaluation_task, task.id)

    return task


@router.get("/tasks/{task_id}", response_model=TaskResponse)
def get_eval(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取评测任务状态"""
    task = get_task(db, task_id, current_user.id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.get("/kb/{kb_id}/tasks", response_model=List[TaskResponse])
def list_eval_tasks(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """列出知识库的历史评测任务"""
    return list_tasks(db, kb_id, current_user.id)


@router.delete("/tasks/{task_id}")
def delete_eval(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除评测任务"""
    if not delete_task(db, task_id, current_user.id):
        raise HTTPException(status_code=404, detail="Task not found")
    return {"message": "Task deleted"}


# ─── 评测报告 ────────────────────────────

@router.get("/tasks/{task_id}/report", response_model=EvalReport)
def get_report(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取评测报告（聚合指标 + 逐题明细 + 解读）"""
    task = get_task(db, task_id, current_user.id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status not in ("completed",):
        raise HTTPException(status_code=400, detail="Task not completed yet")

    results = get_task_results(db, task_id, current_user.id)

    from app.rag.evaluator import generate_interpretation

    metrics_dict = {
        "faithfulness": task.avg_faithfulness,
        "answer_relevancy": task.avg_answer_relevancy,
        "context_precision": task.avg_context_precision,
        "context_recall": task.avg_context_recall,
    }

    metrics = EvalMetrics(
        avg_faithfulness=task.avg_faithfulness,
        avg_answer_relevancy=task.avg_answer_relevancy,
        avg_context_precision=task.avg_context_precision,
        avg_context_recall=task.avg_context_recall,
        avg_answer_correctness=task.avg_answer_correctness,
        overall_score=task.overall_score,
    )

    return EvalReport(
        task=TaskResponse.model_validate(task),
        metrics=metrics,
        results=[
            ResultItem(
                id=r.id,
                question=r.question,
                answer=r.answer,
                contexts=r.contexts,
                ground_truth=r.ground_truth,
                faithfulness=r.faithfulness,
                answer_relevancy=r.answer_relevancy,
                context_precision=r.context_precision,
                context_recall=r.context_recall,
                answer_correctness=r.answer_correctness,
            )
            for r in results
        ],
        interpretation=generate_interpretation(metrics_dict),
    )


@router.get("/tasks/{task_id}/report/export")
def export_report(
    task_id: int,
    fmt: str = "json",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """导出评测报告（fmt=json | csv）"""
    task = get_task(db, task_id, current_user.id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status != "completed":
        raise HTTPException(status_code=400, detail="Task not completed yet")

    results = get_task_results(db, task_id, current_user.id)

    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow([
            "question", "answer", "ground_truth",
            "faithfulness", "answer_relevancy", "context_precision",
            "context_recall", "answer_correctness",
        ])
        for r in results:
            writer.writerow([
                r.question, r.answer, r.ground_truth,
                r.faithfulness, r.answer_relevancy, r.context_precision,
                r.context_recall, r.answer_correctness,
            ])
        content = buf.getvalue()
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f"attachment; filename=eval_task_{task_id}.csv"
            },
        )

    payload = {
        "task_id": task.id,
        "kb_id": task.kb_id,
        "status": task.status,
        "overall_score": task.overall_score,
        "metrics": {
            "avg_faithfulness": task.avg_faithfulness,
            "avg_answer_relevancy": task.avg_answer_relevancy,
            "avg_context_precision": task.avg_context_precision,
            "avg_context_recall": task.avg_context_recall,
            "avg_answer_correctness": task.avg_answer_correctness,
            "overall_score": task.overall_score,
        },
        "results": [
            {
                "question": r.question,
                "answer": r.answer,
                "contexts": r.contexts,
                "ground_truth": r.ground_truth,
                "faithfulness": r.faithfulness,
                "answer_relevancy": r.answer_relevancy,
                "context_precision": r.context_precision,
                "context_recall": r.context_recall,
                "answer_correctness": r.answer_correctness,
            }
            for r in results
        ],
    }
    return Response(
        content=json.dumps(payload, ensure_ascii=False, indent=2),
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=eval_task_{task_id}.json"
        },
    )


# ─── 仪表盘 ──────────────────────────────

@router.get("/kb/{kb_id}/dashboard", response_model=DashboardResponse)
def get_dashboard_data(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取评测仪表盘数据"""
    data = get_dashboard(db, kb_id, current_user.id)

    latest_task = None
    latest_metrics = None

    if data.get("latest_task"):
        latest_task = TaskResponse.model_validate(data["latest_task"])
    if data.get("latest_metrics"):
        latest_metrics = EvalMetrics(**data["latest_metrics"])

    return DashboardResponse(
        kb_id=data["kb_id"],
        kb_name=data["kb_name"],
        latest_task=latest_task,
        latest_metrics=latest_metrics,
        task_count=data["task_count"],
        trend=data.get("trend"),
    )
