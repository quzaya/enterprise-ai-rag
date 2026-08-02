"""
AI 数据集生成器 — 从知识库文档自动生成评测问答对

调用 DeepSeek 从知识库中的文档内容生成不同难度的问题和参考答案。
"""

import json
import logging
from typing import List, Dict

from openai import OpenAI

from app.core.config import settings

logger = logging.getLogger(__name__)


def dedupe_items(items: List[Dict[str, str]], count: int) -> List[Dict[str, str]]:
    """按问题文本去重（忽略大小写与首尾空白），并截断到目标数量"""
    seen = set()
    unique = []
    for item in items:
        q = (item.get("question") or "").strip()
        if not q:
            continue
        key = q.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique[:count]


def _get_gen_client() -> OpenAI:
    return OpenAI(
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
    )


def generate_dataset_from_docs(
    documents: List[str],
    count: int = 10,
) -> List[Dict[str, str]]:
    """
    从文档内容生成评测数据集

    Args:
        documents: 文档内容列表（从知识库中提取的文本片段）
        count: 要生成的问答对数量

    Returns:
        [{"question": "...", "ground_truth": "..."}, ...]
    """
    if not documents:
        logger.warning("No documents provided for dataset generation")
        return []

    # 截取文档内容，避免超出 token 限制
    combo = "\n\n---\n\n".join(documents[:10])  # 最多取 10 篇
    if len(combo) > 8000:
        combo = combo[:8000] + "\n...(内容已截断)"

    client = _get_gen_client()

    prompt = f"""你是一个专业的数据集生成器。请根据以下知识库文档内容，生成 {count} 个中文问答对，
用于评测 RAG 系统的质量。

【文档内容】
{combo}

【要求】
1. 问题覆盖不同类型：
   - 简单事实查询（约 40%）— 直接从文档中找答案的问题
   - 需要综合理解（约 35%）— 需要跨段落理解的问题
   - 需要推理判断（约 25%）— 需要基于文档逻辑推理的问题
2. 每个问题附带参考答案 (ground_truth)，答案必须基于文档内容
3. 问题要自然，像是真实用户会问的问题
4. 问题难度要有梯度

返回 JSON 数组格式:
{{
  "items": [
    {{"question": "问题文本", "ground_truth": "参考答案", "difficulty": "simple|moderate|hard"}},
    ...
  ]
}}"""

    try:
        resp = client.chat.completions.create(
            model=settings.LLM_MODEL_NAME,
            messages=[
                {
                    "role": "system",
                    "content": "你是一个专业的数据集生成器，擅长从文档中提取关键信息并生成自然的问答对。只返回 JSON 格式。"
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.7,
            max_tokens=4000,
            response_format={"type": "json_object"},
        )

        result = json.loads(resp.choices[0].message.content)
        items = result.get("items", [])

        # 去重并截取到目标数量
        items = dedupe_items(items, count)
        logger.info(f"Generated {len(items)} Q&A pairs from documents")
        return items

    except Exception as e:
        logger.error(f"Dataset generation failed: {e}")
        return []
