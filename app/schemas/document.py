from typing import Optional
from datetime import datetime

from pydantic import BaseModel, Field


class DocumentCreate(BaseModel):
    filename: str
    original_filename: str
    file_path: str
    file_type: str
    file_size: int = 0
    knowledge_base_id: int


class DocumentUpdate(BaseModel):
    status: Optional[str] = None
    chunk_count: Optional[int] = None
    error_message: Optional[str] = None


class DocumentBatchDelete(BaseModel):
    """批量删除文档请求"""
    ids: list[int] = Field(..., min_length=1)


class DocumentResponse(BaseModel):
    id: int
    filename: str
    original_filename: str
    file_path: str
    file_type: str
    file_size: int
    knowledge_base_id: int
    uploader_id: int
    status: str
    chunk_count: int
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
