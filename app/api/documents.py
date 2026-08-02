import os
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, BackgroundTasks
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.document import DocumentCreate, DocumentUpdate, DocumentResponse
from app.schemas.document import DocumentBatchDelete
from app.services.document_service import (
    create_document,
    get_documents,
    get_document,
    update_document,
    delete_document,
)
from app.services.knowledge_base_service import get_knowledge_base
from app.rag.ingestion import process_document

router = APIRouter(prefix="/knowledge-bases/{kb_id}/documents")

ALLOWED_EXTENSIONS = {"pdf", "docx", "md", "txt"}


def _verify_kb_access(db: Session, kb_id: int, user_id: int):
    """校验知识库是否存在且属于当前用户"""
    kb = get_knowledge_base(db, kb_id, user_id)
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return kb


def _delete_document(db: Session, kb_id: int, doc_id: int) -> bool:
    """删除单个文档：磁盘文件 + 向量数据 + DB 记录。返回是否成功。"""
    doc = get_document(db, doc_id)
    if not doc or doc.knowledge_base_id != kb_id:
        return False

    try:
        if os.path.exists(doc.file_path):
            os.remove(doc.file_path)
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"Failed to delete file {doc.file_path}: {e}")

    from app.rag.vector_store import delete_document as delete_vec_doc
    delete_vec_doc(kb_id, doc_id)
    delete_document(db, doc_id)
    return True


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_file(
    kb_id: int,
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    上传文档文件到知识库（支持 PDF / Word / Markdown / TXT）

    文件会被保存到磁盘，然后由后台任务自动:
    1. 解析文档文本
    2. 中文智能分块
    3. 生成 BGE 向量嵌入
    4. 存入 ChromaDB

    返回文档记录（status=uploaded），处理完成后 status 变为 completed
    """
    _verify_kb_access(db, kb_id, current_user.id)

    # 1. 校验文件扩展名
    original_filename = file.filename or "unknown"
    ext = original_filename.rsplit(".", 1)[-1].lower() if "." in original_filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的文件类型 .{ext}，支持: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    # 2. 校验文件大小
    content = await file.read()
    file_size = len(content)

    if file_size > settings.MAX_FILE_SIZE:
        max_mb = settings.MAX_FILE_SIZE // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"文件过大，最大 {max_mb}MB",
        )

    if file_size == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不能上传空文件")

    # 3. 保存文件到磁盘
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    # 用 UUID 生成唯一文件名，避免冲突
    date_prefix = datetime.now().strftime("%Y%m%d")
    saved_filename = f"{date_prefix}_{uuid.uuid4().hex[:12]}.{ext}"
    saved_path = os.path.join(settings.UPLOAD_DIR, saved_filename)

    with open(saved_path, "wb") as f:
        f.write(content)

    # 4. 创建数据库记录
    doc_data = DocumentCreate(
        filename=saved_filename,
        original_filename=original_filename,
        file_path=saved_path,
        file_type=ext,
        file_size=file_size,
        knowledge_base_id=kb_id,
    )

    doc = create_document(db, doc_data, current_user.id)

    # 5. 触发后台入库任务
    background_tasks.add_task(process_document, doc.id)

    return {
        "id": doc.id,
        "filename": doc.filename,
        "original_filename": doc.original_filename,
        "file_path": doc.file_path,
        "file_type": doc.file_type,
        "file_size": doc.file_size,
        "knowledge_base_id": doc.knowledge_base_id,
        "uploader_id": doc.uploader_id,
        "status": doc.status,
        "chunk_count": doc.chunk_count,
        "error_message": doc.error_message,
        "created_at": doc.created_at.isoformat(),
        "updated_at": doc.updated_at.isoformat(),
        "message": "文件已上传，正在后台处理中...",
    }


@router.post("", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
def create(
    kb_id: int,
    doc_data: DocumentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """创建文档记录（不实际上传文件，仅用于测试/兼容）"""
    _verify_kb_access(db, kb_id, current_user.id)

    if doc_data.knowledge_base_id != kb_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="knowledge_base_id in body must match URL path",
        )

    doc = create_document(db, doc_data, current_user.id)
    return doc


@router.get("", response_model=list[DocumentResponse])
def list_all(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """列出知识库下所有文档"""
    _verify_kb_access(db, kb_id, current_user.id)
    return get_documents(db, kb_id)


@router.post("/batch-delete")
def batch_delete(
    kb_id: int,
    data: DocumentBatchDelete,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """批量删除文档：磁盘文件 + 向量数据 + DB 记录"""
    _verify_kb_access(db, kb_id, current_user.id)

    deleted: list[int] = []
    failed_ids: list[int] = []
    for doc_id in data.ids:
        if _delete_document(db, kb_id, doc_id):
            deleted.append(doc_id)
        else:
            failed_ids.append(doc_id)

    return {
        "deleted": len(deleted),
        "failed": len(failed_ids),
        "failed_ids": failed_ids,
    }


@router.post("/{doc_id}/retry")
def retry(
    kb_id: int,
    doc_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """重试失败的文档入库任务"""
    _verify_kb_access(db, kb_id, current_user.id)
    doc = get_document(db, doc_id)
    if not doc or doc.knowledge_base_id != kb_id:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.status != "failed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only failed documents can be retried",
        )

    doc.status = "uploaded"
    doc.error_message = None
    db.commit()
    db.refresh(doc)
    background_tasks.add_task(process_document, doc.id)
    return {"message": "Retry triggered", "id": doc.id, "status": doc.status}


@router.get("/{doc_id}", response_model=DocumentResponse)
def get_one(
    kb_id: int,
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取单个文档详情"""
    _verify_kb_access(db, kb_id, current_user.id)
    doc = get_document(db, doc_id)
    if not doc or doc.knowledge_base_id != kb_id:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.put("/{doc_id}", response_model=DocumentResponse)
def update(
    kb_id: int,
    doc_id: int,
    doc_data: DocumentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """更新文档状态"""
    _verify_kb_access(db, kb_id, current_user.id)
    doc = get_document(db, doc_id)
    if not doc or doc.knowledge_base_id != kb_id:
        raise HTTPException(status_code=404, detail="Document not found")
    return update_document(db, doc_id, doc_data)


@router.delete("/{doc_id}")
def delete(
    kb_id: int,
    doc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除文档（含磁盘文件 + 向量数据）"""
    _verify_kb_access(db, kb_id, current_user.id)
    if not _delete_document(db, kb_id, doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return {"message": "Document deleted successfully"}
