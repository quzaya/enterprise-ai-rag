"""
ChromaDB 向量存储 - 每个知识库一个独立 Collection
"""

import logging
import os
import re
from typing import List, Dict, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import settings

logger = logging.getLogger(__name__)

# 全局 ChromaDB 客户端
_chroma_client = None

# BM25 关键词检索（rank_bm25 未安装时自动退化为纯向量检索）
try:
    from rank_bm25 import BM25Okapi
    _BM25_AVAILABLE = True
except ImportError:  # pragma: no cover
    BM25Okapi = None
    _BM25_AVAILABLE = False


def _tokenize_zh(text: str) -> List[str]:
    """中文场景的轻量分词：汉字二元组 + 英文/数字单词"""
    if not text:
        return []
    cjk = re.findall(r"[\u4e00-\u9fff]", text)
    bigrams = [a + b for a, b in zip(cjk, cjk[1:])]
    words = re.findall(r"[a-zA-Z0-9]+", text.lower())
    return bigrams + words


def _ensure_dir(path: str):
    """确保目录存在"""
    os.makedirs(path, exist_ok=True)


def get_chroma_client() -> chromadb.PersistentClient:
    """获取 ChromaDB 持久化客户端（单例）"""
    global _chroma_client

    if _chroma_client is not None:
        return _chroma_client

    persist_dir = settings.CHROMA_PERSIST_DIR
    _ensure_dir(persist_dir)

    logger.info(f"Initializing ChromaDB at {persist_dir}")
    _chroma_client = chromadb.PersistentClient(
        path=persist_dir,
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    return _chroma_client


def _collection_name(kb_id: int) -> str:
    """生成 Collection 名称"""
    return f"kb_{kb_id}"


def get_collection(kb_id: int):
    """获取或创建知识库的 Collection"""
    client = get_chroma_client()
    name = _collection_name(kb_id)
    return client.get_or_create_collection(name=name)


def add_chunks(
    kb_id: int,
    doc_id: int,
    chunks: List[str],
    embeddings: List[List[float]],
) -> int:
    """
    将分块 + 向量存入 ChromaDB
    
    Args:
        kb_id: 知识库 ID
        doc_id: 文档 ID
        chunks: 文本块列表
        embeddings: 对应的向量列表
    
    Returns:
        存入的分块数量
    """
    if not chunks or not embeddings:
        return 0

    collection = get_collection(kb_id)

    # 生成唯一 ID
    ids = [f"doc_{doc_id}_chunk_{i}" for i in range(len(chunks))]

    # metadata: 记录来源文档
    metadatas = [{"doc_id": doc_id, "chunk_index": i} for i in range(len(chunks))]

    collection.add(
        ids=ids,
        embeddings=embeddings,
        documents=chunks,
        metadatas=metadatas,
    )

    logger.info(f"Added {len(chunks)} chunks to kb_{kb_id} (doc_id={doc_id})")
    return len(chunks)


def search(
    kb_id: int,
    query_embedding: List[float],
    top_k: int = 5,
) -> List[Dict]:
    """
    向量相似度搜索
    
    Args:
        kb_id: 知识库 ID
        query_embedding: 查询向量
        top_k: 返回最相似的 K 个结果
    
    Returns:
        结果列表 [{text, metadata, distance}, ...]
    """
    collection = get_collection(kb_id)

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )

    # 转换为友好格式
    items = []
    if results["documents"] and results["documents"][0]:
        for i in range(len(results["documents"][0])):
            items.append({
                "text": results["documents"][0][i],
                "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                "distance": results["distances"][0][i] if results["distances"] else None,
            })

    return items


def hybrid_search(
    kb_id: int,
    query_embedding: List[float],
    query_text: str,
    top_k: int = 5,
    bm25_weight: float = 0.3,
    vector_top_k: int = 20,
) -> List[Dict]:
    """
    混合检索：向量相似度 + BM25 关键词加权融合。

    当 rank_bm25 未安装、query_text 为空或 bm25_weight <= 0 时，
    自动退化为纯向量检索（与 search 行为一致）。
    """
    vector_results = search(kb_id, query_embedding, top_k=vector_top_k)
    if not vector_results:
        return []

    if bm25_weight <= 0 or not _BM25_AVAILABLE or not query_text.strip():
        return vector_results[:top_k]

    # 读取知识库全部片段构建 BM25 索引
    collection = get_collection(kb_id)
    try:
        all_data = collection.get(include=["documents", "metadatas"])
    except Exception as e:
        logger.warning(f"Failed to read collection for BM25: {e}, fallback to vector search")
        return vector_results[:top_k]

    docs = all_data.get("documents") or []
    metas = all_data.get("metadatas") or []
    if len(docs) < 2:
        return vector_results[:top_k]

    # BM25 打分 + 归一化
    tokenized_docs = [_tokenize_zh(d) for d in docs]
    bm25 = BM25Okapi(tokenized_docs)
    bm25_scores = bm25.get_scores(_tokenize_zh(query_text))
    b_min, b_max = min(bm25_scores), max(bm25_scores)
    norm_b = [(s - b_min) / (b_max - b_min) if b_max > b_min else 0.0 for s in bm25_scores]

    # 向量相似度归一化（distance 越小越相似）
    vec_scores = [
        1.0 - r.get("distance") if r.get("distance") is not None else 0.0
        for r in vector_results
    ]
    v_min, v_max = min(vec_scores), max(vec_scores)
    norm_v = [(s - v_min) / (v_max - v_min) if v_max > v_min else 0.0 for s in vec_scores]

    # 候选集合 = 向量 top-N ∪ BM25 top-N
    meta_key = {}
    for i, meta in enumerate(metas):
        meta_key[(meta.get("doc_id"), meta.get("chunk_index"))] = i
    vec_idx = [
        meta_key.get((r["metadata"].get("doc_id"), r["metadata"].get("chunk_index")))
        for r in vector_results
    ]
    vec_score_by_idx = {
        idx: norm_v[j] for j, idx in enumerate(vec_idx) if idx is not None
    }
    top_bm_idx = sorted(
        range(len(bm25_scores)), key=lambda i: bm25_scores[i], reverse=True
    )[:vector_top_k]
    candidates = set(vec_score_by_idx.keys()) | set(top_bm_idx)

    # 融合打分
    combined = []
    for i in candidates:
        v = vec_score_by_idx.get(i, 0.0)
        b = norm_b[i]
        score = (1.0 - bm25_weight) * v + bm25_weight * b
        combined.append((score, i))
    combined.sort(key=lambda x: x[0], reverse=True)

    results = []
    for score, i in combined[:top_k]:
        results.append({
            "text": docs[i],
            "metadata": metas[i],
            "score": round(score, 4),
        })
    return results


def delete_document(kb_id: int, doc_id: int) -> bool:
    """
    删除知识库中指定文档的所有分块
    
    Args:
        kb_id: 知识库 ID
        doc_id: 文档 ID
    
    Returns:
        是否成功
    """
    try:
        client = get_chroma_client()
        name = _collection_name(kb_id)

        try:
            collection = client.get_collection(name=name)
        except Exception:
            logger.warning(f"Collection {name} not found, nothing to delete")
            return True

        # 查询所有属于该文档的 chunk IDs
        result = collection.get(
            where={"doc_id": doc_id},
            include=[],
        )

        if result["ids"]:
            collection.delete(ids=result["ids"])
            logger.info(f"Deleted {len(result['ids'])} chunks of doc_id={doc_id} from kb_{kb_id}")

        return True
    except Exception as e:
        logger.error(f"Failed to delete document chunks: {e}")
        return False


def delete_knowledge_base(kb_id: int) -> bool:
    """删除整个知识库的 Collection"""
    try:
        client = get_chroma_client()
        name = _collection_name(kb_id)

        try:
            client.delete_collection(name=name)
            logger.info(f"Deleted collection: {name}")
        except Exception:
            logger.warning(f"Collection {name} not found, nothing to delete")

        return True
    except Exception as e:
        logger.error(f"Failed to delete knowledge base collection: {e}")
        return False
