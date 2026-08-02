"""
文档入库管道 — 解析 → 分块 → 嵌入 → 存入 ChromaDB

调用方: 文档上传 API（通过 BackgroundTasks 异步执行）
"""

import logging
import os
import threading

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.config import settings
from app.rag.parser import parse_document
from app.rag.chunker import split_document
from app.rag.embeddings import embed_texts
from app.rag.vector_store import add_chunks

logger = logging.getLogger(__name__)

# 控制并发入库数量，避免多文件同时加载模型/打满 CPU
_INGESTION_SEMAPHORE = threading.Semaphore(2)


def process_document(doc_id: int):
    """文档入库入口：限制并发后执行完整入库流程"""
    with _INGESTION_SEMAPHORE:
        _process_document(doc_id)


def _process_document(doc_id: int):
    """
    完整的文档入库流程（后台异步执行）

    流程:
    1. 从数据库获取文档记录
    2. 更新状态为 processing
    3. 解析文档文本
    4. 中文分块
    5. 生成向量嵌入
    6. 存入 ChromaDB
    7. 更新状态为 completed（或 failed）
    """
    db: Session = SessionLocal()

    try:
        from app.models.document import Document

        # 1. 获取文档记录
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            logger.error(f"Document {doc_id} not found, aborting ingestion")
            return

        # 2. 更新状态
        doc.status = "processing"
        db.commit()
        logger.info(f"Document {doc_id}: status -> processing")

        # 3. 验证文件存在
        if not os.path.exists(doc.file_path):
            raise FileNotFoundError(f"File not found: {doc.file_path}")

        # 4. 解析文档
        text = parse_document(doc.file_path, doc.file_type)
        if not text or not text.strip():
            raise ValueError("No extractable text found in document")

        # 5. 中文分块（分块参数可在配置中调整）
        chunks = split_document(
            text,
            doc.file_path,
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP,
        )
        if not chunks:
            raise ValueError("No text chunks created")

        # 6. 生成向量嵌入
        logger.info(f"Generating embeddings for {len(chunks)} chunks...")
        embeddings = embed_texts(chunks)
        if not embeddings or len(embeddings) != len(chunks):
            raise ValueError("Embedding generation failed")

        # 7. 存入 ChromaDB
        count = add_chunks(doc.knowledge_base_id, doc_id, chunks, embeddings)
        if count == 0:
            raise ValueError("Failed to store chunks in vector store")

        # 8. 更新状态
        doc.status = "completed"
        doc.chunk_count = count
        db.commit()
        logger.info(f"Document {doc_id}: ingestion completed ({count} chunks)")

    except Exception as e:
        logger.error(f"Document {doc_id}: ingestion failed - {e}", exc_info=True)
        db.rollback()

        # 记录错误
        try:
            from app.models.document import Document

            doc = db.query(Document).filter(Document.id == doc_id).first()
            if doc:
                doc.status = "failed"
                doc.error_message = str(e)[:1000]  # 截断过长错误信息
                db.commit()
        except Exception as inner_e:
            logger.error(f"Failed to update error status: {inner_e}")

    finally:
        db.close()
