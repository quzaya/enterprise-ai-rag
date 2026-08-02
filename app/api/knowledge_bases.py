from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.knowledge_base import (
    KnowledgeBaseCreate,
    KnowledgeBaseUpdate,
    KnowledgeBaseResponse,
)
from app.services.knowledge_base_service import (
    create_knowledge_base,
    get_knowledge_bases,
    get_knowledge_base,
    update_knowledge_base,
    delete_knowledge_base,
    get_document_count,
)

router = APIRouter(prefix="/knowledge-bases")


@router.post("", response_model=KnowledgeBaseResponse, status_code=status.HTTP_201_CREATED)
def create(
    kb_data: KnowledgeBaseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """创建知识库（需登录）"""
    kb = create_knowledge_base(db, kb_data, current_user.id)
    return _to_response(kb, db)


@router.get("", response_model=list[KnowledgeBaseResponse])
def list_mine(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """列出当前用户的所有知识库"""
    kbs = get_knowledge_bases(db, current_user.id)
    return [_to_response(kb, db) for kb in kbs]


@router.get("/{kb_id}", response_model=KnowledgeBaseResponse)
def get_one(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取单个知识库详情（只能看自己的）"""
    kb = get_knowledge_base(db, kb_id, current_user.id)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return _to_response(kb, db)


@router.put("/{kb_id}", response_model=KnowledgeBaseResponse)
def update(
    kb_id: int,
    kb_data: KnowledgeBaseUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """更新知识库（只能改自己的）"""
    kb = update_knowledge_base(db, kb_id, current_user.id, kb_data)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return _to_response(kb, db)


@router.delete("/{kb_id}")
def delete(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除知识库及其下所有文档（只能删自己的）"""
    kb = delete_knowledge_base(db, kb_id, current_user.id)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return {"message": "Knowledge base deleted successfully"}


def _to_response(kb, db: Session):
    """将 ORM 模型转为响应格式，附带文档计数"""
    return KnowledgeBaseResponse(
        id=kb.id,
        name=kb.name,
        description=kb.description,
        owner_id=kb.owner_id,
        is_active=kb.is_active,
        document_count=get_document_count(db, kb.id),
        created_at=kb.created_at,
        updated_at=kb.updated_at,
    )
