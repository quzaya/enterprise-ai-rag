"""
BGE 嵌入模型 - 加载 BAAI/bge-small-zh-v1.5
"""

import logging
from typing import List, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

# 全局单例
_embedding_model = None


def get_embedding_model():
    """
    懒加载 BGE 嵌入模型（单例）
    
    模型特点:
    - BAAI/bge-small-zh-v1.5
    - 512 维向量
    - 中文优化
    - CPU 可运行，约 130MB
    """
    global _embedding_model

    if _embedding_model is not None:
        return _embedding_model

    from sentence_transformers import SentenceTransformer

    model_name = settings.EMBEDDING_MODEL
    logger.info(f"Loading embedding model: {model_name} ...")
    try:
        _embedding_model = SentenceTransformer(model_name)
    except Exception as e:
        logger.error(f"Failed to load embedding model {model_name}: {e}", exc_info=True)
        raise RuntimeError(
            f"嵌入模型加载失败：{model_name}。"
            "请检查网络连接，或清理本地模型缓存后重新下载（约 130MB）。"
            f"原始错误：{e}"
        ) from e
    logger.info(f"Embedding model loaded: dim={_embedding_model.get_embedding_dimension()}")
    return _embedding_model


def is_embedding_model_ready() -> bool:
    """嵌入模型是否已加载（供健康检查使用，不触发加载）"""
    return _embedding_model is not None


def preload_embedding_model() -> bool:
    """启动时预加载嵌入模型；失败仅记录日志，不阻断服务启动"""
    try:
        get_embedding_model()
        return True
    except Exception as e:
        logger.error(f"Embedding model preload failed: {e}")
        return False


def embed_texts(texts: List[str]) -> List[List[float]]:
    """
    将文本列表转换为向量
    
    Args:
        texts: 文本列表
    
    Returns:
        向量列表，每个向量 512 维
    """
    if not texts:
        return []

    model = get_embedding_model()
    embeddings = model.encode(
        texts,
        normalize_embeddings=True,       # BGE 推荐: 归一化
        show_progress_bar=False,
    )
    return embeddings.tolist()


def embed_query(query: str) -> List[float]:
    """
    将查询文本转为向量（单条）
    
    BGE 模型对查询有特殊处理: query 前加 instruction 前缀
    """
    if not query or not query.strip():
        return []

    model = get_embedding_model()

    # BGE 查询指令: 为检索任务优化的前缀
    query_with_instruction = f"为这个句子生成表示以用于检索相关文章：{query}"

    embedding = model.encode(
        query_with_instruction,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return embedding.tolist()
