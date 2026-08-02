from typing import Optional

from sqlalchemy.orm import Session

from app.models.document import Document
from app.schemas.document import DocumentCreate, DocumentUpdate


def create_document(db: Session, doc_data: DocumentCreate, uploader_id: int) -> Document:
    """创建文档记录"""
    doc = Document(
        filename=doc_data.filename,
        original_filename=doc_data.original_filename,
        file_path=doc_data.file_path,
        file_type=doc_data.file_type,
        file_size=doc_data.file_size,
        knowledge_base_id=doc_data.knowledge_base_id,
        uploader_id=uploader_id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def get_documents(db: Session, kb_id: int) -> list[Document]:
    """获取某个知识库下的所有文档"""
    return db.query(Document).filter(Document.knowledge_base_id == kb_id).all()


def get_document(db: Session, doc_id: int) -> Optional[Document]:
    """按 ID 获取单个文档"""
    return db.query(Document).filter(Document.id == doc_id).first()


def update_document(db: Session, doc_id: int, doc_data: DocumentUpdate) -> Optional[Document]:
    """更新文档状态（处理进度、错误信息等）"""
    doc = get_document(db, doc_id)
    if not doc:
        return None

    if doc_data.status is not None:
        doc.status = doc_data.status
    if doc_data.chunk_count is not None:
        doc.chunk_count = doc_data.chunk_count
    if doc_data.error_message is not None:
        doc.error_message = doc_data.error_message

    db.commit()
    db.refresh(doc)
    return doc


def delete_document(db: Session, doc_id: int) -> Optional[Document]:
    """删除文档"""
    doc = get_document(db, doc_id)
    if doc:
        db.delete(doc)
        db.commit()
    return doc
