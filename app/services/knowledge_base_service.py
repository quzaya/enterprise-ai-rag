from typing import Optional

from sqlalchemy.orm import Session

from app.models.knowledge_base import KnowledgeBase
from app.models.document import Document
from app.schemas.knowledge_base import KnowledgeBaseCreate, KnowledgeBaseUpdate


def create_knowledge_base(db: Session, kb_data: KnowledgeBaseCreate, owner_id: int) -> KnowledgeBase:
    """创建知识库，关联所有者"""
    kb = KnowledgeBase(
        name=kb_data.name,
        description=kb_data.description,
        owner_id=owner_id,
    )
    db.add(kb)
    db.commit()
    db.refresh(kb)
    return kb


def get_knowledge_bases(db: Session, owner_id: int) -> list[KnowledgeBase]:
    """获取某个用户的所有知识库，附带文档数量"""
    return db.query(KnowledgeBase).filter(KnowledgeBase.owner_id == owner_id).all()


def get_knowledge_base(db: Session, kb_id: int, owner_id: int) -> Optional[KnowledgeBase]:
    """获取单个知识库（必须属于该用户）"""
    return (
        db.query(KnowledgeBase)
        .filter(KnowledgeBase.id == kb_id, KnowledgeBase.owner_id == owner_id)
        .first()
    )


def update_knowledge_base(
    db: Session, kb_id: int, owner_id: int, kb_data: KnowledgeBaseUpdate
) -> Optional[KnowledgeBase]:
    """更新知识库（必须属于该用户）"""
    kb = get_knowledge_base(db, kb_id, owner_id)
    if not kb:
        return None

    if kb_data.name is not None:
        kb.name = kb_data.name
    if kb_data.description is not None:
        kb.description = kb_data.description

    db.commit()
    db.refresh(kb)
    return kb


def delete_knowledge_base(db: Session, kb_id: int, owner_id: int) -> Optional[KnowledgeBase]:
    """删除知识库（级联删除其下所有文档）"""
    kb = get_knowledge_base(db, kb_id, owner_id)
    if kb:
        db.delete(kb)
        db.commit()
    return kb


def get_document_count(db: Session, kb_id: int) -> int:
    """获取知识库下的文档数量"""
    return db.query(Document).filter(Document.knowledge_base_id == kb_id).count()
