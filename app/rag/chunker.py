"""
中文文本分块器 - 基于 LangChain RecursiveCharacterTextSplitter
"""

import logging
from typing import List

from langchain_text_splitters import RecursiveCharacterTextSplitter

logger = logging.getLogger(__name__)

# 中文友好的分隔符优先级: 
# 段落 → 句子 → 中文标点 → 空格 → 字符极限
CHINESE_SEPARATORS = [
    "\n\n",    # 段落
    "\n",      # 换行
    "。",      # 句号
    "！",      # 感叹号
    "？",      # 问号
    "；",      # 分号
    "，",      # 逗号
    "、",      # 顿号
    " ",       # 空格
    "",        # 字符极限
]

# 默认配置
DEFAULT_CHUNK_SIZE = 500      # 每块最大字符数
DEFAULT_CHUNK_OVERLAP = 80    # 相邻块重叠字符数


def create_chunker(
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> RecursiveCharacterTextSplitter:
    """
    创建中文优化的文本分块器
    
    Args:
        chunk_size: 每块最大字符数，默认 500
        chunk_overlap: 相邻块重叠字符数，默认 80
    """
    return RecursiveCharacterTextSplitter(
        separators=CHINESE_SEPARATORS,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        is_separator_regex=False,
    )


def split_text(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[str]:
    """
    将文本分块
    
    Args:
        text: 原始文本
        chunk_size: 块大小
        chunk_overlap: 重叠大小
    
    Returns:
        文本块列表
    """
    if not text or not text.strip():
        logger.warning("Empty text, skipping chunking")
        return []

    splitter = create_chunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    chunks = splitter.split_text(text)
    logger.info(f"Split text into {len(chunks)} chunks (chunk_size={chunk_size}, overlap={chunk_overlap})")
    return chunks


def split_document(
    text: str,
    file_path: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[str]:
    """
    分块 + 记录日志
    
    Args:
        text: 文档全文
        file_path: 文件路径（用于日志）
        chunk_size: 块大小
        chunk_overlap: 重叠大小
    
    Returns:
        文本块列表
    """
    if not text or not text.strip():
        logger.warning(f"Empty text from {file_path}, no chunks created")
        return []

    chunks = split_text(text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    logger.info(f"Document {file_path}: {len(chunks)} chunks created from {len(text)} chars")
    return chunks
