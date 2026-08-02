"""评测服务层 — 数据集管理 + 评测执行 + 报告生成"""

import logging
from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.evaluation import EvaluationDataset, EvaluationTask, EvaluationResult
from app.models.knowledge_base import KnowledgeBase
from app.rag.embeddings import embed_query
from app.rag.vector_store import hybrid_search, get_collection
from app.rag.evaluator import (
    evaluate_faithfulness,
    evaluate_answer_relevancy,
    evaluate_context_precision,
    evaluate_context_recall,
    evaluate_answer_correctness,
    compute_overall_score,
    generate_interpretation,
)
from app.rag.dataset_generator import generate_dataset_from_docs
from app.core.config import settings
from openai import OpenAI

logger = logging.getLogger(__name__)


# ─── 数据集 CRUD ─────────────────────────

def create_dataset(
    db: Session,
    kb_id: int,
    user_id: int,
    name: str,
    source: str = "manual",
    items: list = None,
    ai_generate_count: int = None,
) -> EvaluationDataset:
    """
    创建数据集 — 手动或 AI 生成

    如果是 ai_generated:
      1. 从知识库的向量存储中获取所有文档文本
      2. 调用 DeepSeek 生成问答对
    """
    if source == "ai_generated" and ai_generate_count:
        # 从 ChromaDB 提取文档文本
        doc_texts = []
        try:
            collection = get_collection(kb_id)
            all_data = collection.get(include=["documents"])
            if all_data.get("documents"):
                doc_texts = all_data["documents"]
        except Exception as e:
            logger.warning(f"Failed to get documents from ChromaDB: {e}")

        items = generate_dataset_from_docs(doc_texts, count=ai_generate_count)

    if not items:
        raise ValueError("数据集不能为空")

    # 转换格式
    item_dicts = []
    for item in items:
        if isinstance(item, dict):
            item_dicts.append(item)
        else:
            # Pydantic model
            item_dicts.append(item.model_dump())

    dataset = EvaluationDataset(
        kb_id=kb_id,
        user_id=user_id,
        name=name,
        source=source,
        items=item_dicts,
        item_count=len(item_dicts),
    )
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return dataset


def get_dataset(db: Session, dataset_id: int, user_id: int) -> Optional[EvaluationDataset]:
    """获取数据集（用户隔离）"""
    return db.query(EvaluationDataset).filter(
        EvaluationDataset.id == dataset_id,
        EvaluationDataset.user_id == user_id,
    ).first()


def list_datasets(db: Session, kb_id: int, user_id: int) -> List[EvaluationDataset]:
    """列出知识库下所有数据集"""
    return db.query(EvaluationDataset).filter(
        EvaluationDataset.kb_id == kb_id,
        EvaluationDataset.user_id == user_id,
    ).order_by(EvaluationDataset.created_at.desc()).all()


def delete_dataset(db: Session, dataset_id: int, user_id: int) -> bool:
    """删除数据集（级联删除关联的评测任务和结果）"""
    dataset = get_dataset(db, dataset_id, user_id)
    if not dataset:
        return False
    db.delete(dataset)
    db.commit()
    return True


# ─── 评���执行 ────────────────────────────

def _generate_answer(question: str, contexts: List[str]) -> str:
    """调用 DeepSeek 用检索上下文生成答案"""
    client = OpenAI(
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
    )
    ctx_text = "\n\n".join(f"[{i+1}] {c}" for i, c in enumerate(contexts))

    try:
        resp = client.chat.completions.create(
            model=settings.LLM_MODEL_NAME,
            messages=[
                {
                    "role": "system",
                    "content": f"请根据以下参考资料回答问题，不要编造信息。\n\n参考资料：\n{ctx_text}"
                },
                {"role": "user", "content": question},
            ],
            temperature=0.3,
            max_tokens=1000,
        )
        return resp.choices[0].message.content
    except Exception as e:
        logger.error(f"Answer generation failed: {e}")
        return f"[生成失败: {e}]"


def _retrieve_contexts(kb_id: int, question: str, top_k: int = 5) -> List[str]:
    """检索相关上下文"""
    query_vec = embed_query(question)
    if not query_vec:
        return []
    results = hybrid_search(
        kb_id,
        query_vec,
        question,
        top_k=top_k,
        bm25_weight=settings.RAG_BM25_WEIGHT,
    )
    return [r["text"] for r in results]


def run_evaluation_task(task_id: int):
    """
    执行评测任务（BackgroundTasks 异步调用）

    流程:
      1. 逐题执行: 检索 → 生成 → 评分
      2. 每完成一题更新进度
      3. 全部完成后聚合分数、生成报告
    """
    from app.core.database import SessionLocal

    db = SessionLocal()
    start_time = datetime.utcnow()

    try:
        task = db.query(EvaluationTask).filter(EvaluationTask.id == task_id).first()
        if not task:
            return

        dataset = db.query(EvaluationDataset).filter(
            EvaluationDataset.id == task.dataset_id
        ).first()
        if not dataset or not dataset.items:
            _fail_task(db, task, "数据集为空")
            return

        items = dataset.items
        task.status = "running"
        task.total_items = len(items)
        db.commit()

        # 累计分数
        sum_faith = sum_relev = sum_precision = 0.0
        sum_recall = sum_correctness = 0.0
        has_gt = False

        for idx, item in enumerate(items):
            question = item.get("question", "")
            ground_truth = item.get("ground_truth")

            if not question:
                continue

            # 1️⃣ 检索
            contexts = _retrieve_contexts(task.kb_id, question, top_k=5)

            # 2️⃣ 生成答案
            answer = _generate_answer(question, contexts)

            # 3️⃣ 评分
            faith = evaluate_faithfulness(question, answer, contexts)
            relev = evaluate_answer_relevancy(question, answer)
            precision = evaluate_context_precision(question, contexts)

            recall = None
            correctness = None
            if ground_truth:
                has_gt = True
                recall = evaluate_context_recall(ground_truth, contexts)
                correctness = evaluate_answer_correctness(answer, ground_truth)

            # 4️⃣ 保存结果
            result = EvaluationResult(
                task_id=task.id,
                question=question,
                answer=answer,
                contexts=contexts,
                ground_truth=ground_truth,
                faithfulness=faith,
                answer_relevancy=relev,
                context_precision=precision,
                context_recall=recall,
                answer_correctness=correctness,
            )
            db.add(result)

            # 累计
            sum_faith += faith
            sum_relev += relev
            sum_precision += precision
            if recall is not None:
                sum_recall += recall
            if correctness is not None:
                sum_correctness += correctness

            # 更新进度
            task.progress = idx + 1
            db.commit()

        # ─── 聚合 ───
        total = len(items) or 1
        gt_count = sum(1 for item in items if item.get("ground_truth")) or 1

        avg_faith = round(sum_faith / total, 4)
        avg_relev = round(sum_relev / total, 4)
        avg_precision = round(sum_precision / total, 4)
        avg_recall = round(sum_recall / gt_count, 4) if has_gt else None
        avg_correctness = round(sum_correctness / gt_count, 4) if has_gt else None

        overall = compute_overall_score(
            avg_faith, avg_relev, avg_precision, avg_recall, avg_correctness,
        )

        task.avg_faithfulness = avg_faith
        task.avg_answer_relevancy = avg_relev
        task.avg_context_precision = avg_precision
        task.avg_context_recall = avg_recall
        task.avg_answer_correctness = avg_correctness
        task.overall_score = overall
        task.status = "completed"
        task.completed_at = datetime.utcnow()
        task.duration_seconds = round(
            (task.completed_at - start_time).total_seconds(), 1
        )
        db.commit()

        logger.info(f"Evaluation task #{task_id} completed: overall={overall}")

    except Exception as e:
        logger.error(f"Evaluation task #{task_id} failed: {e}")
        _fail_task(db, task, str(e))
    finally:
        db.close()


def _fail_task(db: Session, task: EvaluationTask, error: str):
    """标记任务失败"""
    if task:
        task.status = "failed"
        task.error_message = error
        db.commit()


# ─── 查询 ────────────────────────────────

def get_task(db: Session, task_id: int, user_id: int) -> Optional[EvaluationTask]:
    """获取评测任务"""
    return db.query(EvaluationTask).filter(
        EvaluationTask.id == task_id,
        EvaluationTask.user_id == user_id,
    ).first()


def list_tasks(db: Session, kb_id: int, user_id: int) -> List[EvaluationTask]:
    """列出知识库的历史评测任务"""
    return db.query(EvaluationTask).filter(
        EvaluationTask.kb_id == kb_id,
        EvaluationTask.user_id == user_id,
    ).order_by(EvaluationTask.created_at.desc()).all()


def delete_task(db: Session, task_id: int, user_id: int) -> bool:
    """删除评测任务"""
    task = get_task(db, task_id, user_id)
    if not task:
        return False
    db.delete(task)
    db.commit()
    return True


def get_task_results(
    db: Session, task_id: int, user_id: int
) -> List[EvaluationResult]:
    """获取评测任务的所有逐题结果"""
    task = get_task(db, task_id, user_id)
    if not task:
        return []
    return db.query(EvaluationResult).filter(
        EvaluationResult.task_id == task_id
    ).all()


def get_dashboard(
    db: Session, kb_id: int, user_id: int
) -> dict:
    """
    获取评测仪表盘数据

    Returns:
        {
            kb_id, kb_name,
            latest_task, latest_metrics,
            task_count, trend: { overall_change, ... }
        }
    """
    kb = db.query(KnowledgeBase).filter(
        KnowledgeBase.id == kb_id,
        KnowledgeBase.owner_id == user_id,
    ).first()

    tasks = list_tasks(db, kb_id, user_id)
    completed = [t for t in tasks if t.status == "completed"]

    result = {
        "kb_id": kb_id,
        "kb_name": kb.name if kb else "",
        "latest_task": None,
        "latest_metrics": None,
        "task_count": len(tasks),
        "trend": None,
    }

    if completed:
        latest = completed[0]
        result["latest_task"] = latest
        result["latest_metrics"] = {
            "avg_faithfulness": latest.avg_faithfulness,
            "avg_answer_relevancy": latest.avg_answer_relevancy,
            "avg_context_precision": latest.avg_context_precision,
            "avg_context_recall": latest.avg_context_recall,
            "avg_answer_correctness": latest.avg_answer_correctness,
            "overall_score": latest.overall_score,
        }

        # 趋势：最近 2 次对比
        if len(completed) >= 2:
            prev = completed[1]
            result["trend"] = {
                "overall_change": (
                    round(latest.overall_score - prev.overall_score, 4)
                    if latest.overall_score and prev.overall_score else None
                ),
                "faithfulness_change": (
                    round(latest.avg_faithfulness - prev.avg_faithfulness, 4)
                    if latest.avg_faithfulness and prev.avg_faithfulness else None
                ),
            }

    return result
