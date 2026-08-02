"""
文档解析器 - 支持 PDF / Word / Markdown 三种格式
"""

import logging

import pypdf
import docx

logger = logging.getLogger(__name__)

# 支持的文档类型
SUPPORTED_TYPES = {"pdf", "docx", "md", "txt"}


def parse_pdf(file_path: str) -> str:
    """解析 PDF 文件，提取所有页面文本"""
    text_parts = []
    with open(file_path, "rb") as f:
        reader = pypdf.PdfReader(f)
        for i, page in enumerate(reader.pages):
            try:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text.strip())
            except Exception as e:
                logger.warning(f"Failed to extract text from page {i}: {e}")
    result = "\n\n".join(text_parts)
    if not result.strip():
        logger.warning(f"No text extracted from PDF: {file_path}")
    return result


def parse_docx(file_path: str) -> str:
    """解析 Word 文档，提取段落文本"""
    doc = docx.Document(file_path)
    paragraphs = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            paragraphs.append(text)
    # 也提取表格中的文本
    for table in doc.tables:
        for row in table.rows:
            row_text = []
            for cell in row.cells:
                cell_text = cell.text.strip()
                if cell_text:
                    row_text.append(cell_text)
            if row_text:
                paragraphs.append(" | ".join(row_text))
    result = "\n\n".join(paragraphs)
    if not result.strip():
        logger.warning(f"No text extracted from DOCX: {file_path}")
    return result


def parse_markdown(file_path: str) -> str:
    """
    解析 Markdown 文件 — 两种策略:
    1. 取原始纯文本（保留 Markdown 标记，适合 LLM）
    2. 如果文本太少，尝试转为 HTML 再提取
    """
    with open(file_path, "r", encoding="utf-8") as f:
        raw_text = f.read()
    if not raw_text.strip():
        logger.warning(f"Empty Markdown file: {file_path}")
        return ""
    return raw_text


def parse_txt(file_path: str) -> str:
    """解析纯文本文件"""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        with open(file_path, "r", encoding="gbk") as f:
            return f.read()


def parse_document(file_path: str, file_type: str) -> str:
    """
    统一入口: 根据文件类型调用对应的解析器
    
    Args:
        file_path: 文件路径
        file_type: 文件类型 (pdf / docx / md / txt)
    
    Returns:
        提取的纯文本内容
    
    Raises:
        ValueError: 不支持的文件类型
    """
    file_type = file_type.lower()

    parsers = {
        "pdf": parse_pdf,
        "docx": parse_docx,
        "md": parse_markdown,
        "txt": parse_txt,
    }

    parser = parsers.get(file_type)
    if parser is None:
        raise ValueError(
            f"Unsupported file type: {file_type}. Supported: {', '.join(SUPPORTED_TYPES)}"
        )

    logger.info(f"Parsing document: {file_path} (type={file_type})")
    text = parser(file_path)
    logger.info(f"Parsed {len(text)} characters from {file_path}")
    return text
