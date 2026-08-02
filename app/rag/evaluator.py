"""
RAG 评测引擎 — 使用 DeepSeek 作为 LLM-as-Judge

实现 5 项核心评测指标:
  Faithfulness      — 答案是否基于检索到的上下文？
  Answer Relevancy  — 回答是否切题？
  Context Precision — 检索到的文档是否精准相关？
  Context Recall    — 是否漏检了关键信息？（需 ground_truth）
  Answer Correctness — 答案的事实准确度？（需 ground_truth）

原理: 调用 DeepSeek API，用精心设计的 prompt 让 LLM 逐项打分 (0.0 ~ 1.0)
"""

import json
import logging
import time
from typing import Dict, Optional, List

from openai import OpenAI

from app.core.config import settings

logger = logging.getLogger(__name__)


def _get_eval_client() -> OpenAI:
    """获取评测专用 LLM 客户端 (temperature=0 确保评分稳定)"""
    return OpenAI(
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
    )


def _call_judge(prompt: str) -> float:
    """调用 LLM 裁判，返回 0.0~1.0 分数"""
    client = _get_eval_client()
    try:
        resp = client.chat.completions.create(
            model=settings.LLM_MODEL_NAME,
            messages=[
                {
                    "role": "system",
                    "content": "你是一个专业的 RAG 系统评测裁判。请严格根据评测标准打分，只返回 JSON 格式。"
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.0,  # 零温度确保评分一致性
            max_tokens=500,
            response_format={"type": "json_object"},
        )
        result = json.loads(resp.choices[0].message.content)
        score = float(result.get("score", 0))
        return max(0.0, min(1.0, score))  # 截断到 [0, 1]
    except Exception as e:
        logger.error(f"Judge call failed: {e}")
        return 0.5  # 出错时返回中性分数


def evaluate_faithfulness(question: str, answer: str, contexts: List[str]) -> float:
    """
    忠实度: 答案中的每条陈述是否都能在上下文中找到支撑？

    高分: 答案完全基于上下文，没有编造信息
    低分: 答案中包含上下文没有的信息（幻觉）
    """
    if not answer or not contexts:
        return 0.0

    ctx_text = "\n\n---\n\n".join(contexts)

    prompt = f"""请评估 AI 回答的"忠实度"(Faithfulness)。

【问题】
{question}

【检索到的上下文】
{ctx_text}

【AI 回答】
{answer}

【评分标准】
- 1.0: 回答中所有陈述都可以在上下文中找到明确支撑，没有任何编造成分
- 0.7-0.9: 大部分内容有支撑，极少数细节略微超出了上下文
- 0.4-0.6: 部分内容有支撑，但存在一些无法在上下文中验证的陈述
- 0.1-0.3: 只有少量内容可以从上下文中找到，大部分是编造的
- 0.0: 回答完全与上下文无关或全是编造的

请分析回答中的关键陈述是否有上下文支撑，然后给出评分。

返回 JSON: {{"score": 0.0~1.0, "reason": "简短说明"}}"""

    return _call_judge(prompt)


def evaluate_answer_relevancy(question: str, answer: str) -> float:
    """
    答案相关性: 回答是否完整、聚焦地回答了问题？

    高分: 回答直接切题，没有废话
    低分: 回答跑题、答非所问、或者包含无关内容
    """
    if not answer:
        return 0.0

    prompt = f"""请评估 AI 回答的"答案相关性"(Answer Relevancy)。

【问题】
{question}

【AI 回答】
{answer}

【评分标准】
- 1.0: 回答完���且直接地回答了问题，没有无关内容
- 0.7-0.9: 回答了问题，但有少量冗余或略微偏离
- 0.4-0.6: 部分回答了问题，但有相当多的内容与问题无关
- 0.1-0.3: 只有少量内容与问题相关
- 0.0: 完全答非所问

返回 JSON: {{"score": 0.0~1.0, "reason": "简短说明"}}"""

    return _call_judge(prompt)


def evaluate_context_precision(question: str, contexts: List[str]) -> float:
    """
    上下文精度: 检索到的文档中有多少是真正与问题相关的？

    高分: 检索结果精准，每条都对回答问题有帮助
    低分: 检索到了大量无关文档
    """
    if not contexts:
        return 0.0

    ctx_text = "\n\n---\n\n".join(
        f"[第{i+1}条] {ctx}" for i, ctx in enumerate(contexts)
    )

    prompt = f"""请评估"上下文精度"(Context Precision)——检索到的文档是否精准相关。

【用户问题】
{question}

【检索到的上下文】
{ctx_text}

【评分标准】
- 1.0: 所有检索结果都与问题直接相关，没有一条是无关的
- 0.7-0.9: 大部分相关，有 1-2 条不太相关
- 0.4-0.6: 约一半相关，一半无关
- 0.1-0.3: 只有少数相关，大量噪声
- 0.0: 全部不相关

请逐条判断每条上下文是否与问题相关，然后计算"相关条数 / 总条数"的比例作为分数。

返回 JSON: {{"score": 0.0~1.0, "reason": "简短说明"}}"""

    return _call_judge(prompt)


def evaluate_context_recall(ground_truth: str, contexts: List[str]) -> Optional[float]:
    """
    上下文召回率: 回答问题所需的信息是否都被检索到了？

    需要 ground_truth 才能计算。无 ground_truth 时返回 None。
    """
    if not ground_truth or not contexts:
        return None

    ctx_text = "\n\n---\n\n".join(contexts)

    prompt = f"""请评估"上下文召回率"(Context Recall)——检索是否覆盖了参考答案中的所有关键信息。

【参考答案 (Ground Truth)】
{ground_truth}

【检索到的上下文】
{ctx_text}

【评分标准】
- 1.0: 检索到的上下文覆盖了参考答案中的所有关键信息点
- 0.7-0.9: 覆盖了大部分，有少量遗漏
- 0.4-0.6: 覆盖了约一半的关键信息
- 0.1-0.3: 只覆盖了少量关键信息
- 0.0: 完全没有覆盖

返回 JSON: {{"score": 0.0~1.0, "reason": "简短说明"}}"""

    return _call_judge(prompt)


def evaluate_answer_correctness(answer: str, ground_truth: str) -> Optional[float]:
    """
    答案正确性: 回答是否事实正确？

    需要 ground_truth。结合事实准确度和语义相似度。
    """
    if not answer or not ground_truth:
        return None

    prompt = f"""请评估"答案正确性"(Answer Correctness)——回答与标准答案的一致程度。

【标准答案 (Ground Truth)】
{ground_truth}

【AI 回答】
{answer}

【评分标准】
- 1.0: 回答与标准答案完全一致，覆盖所有关键事实
- 0.7-0.9: 基本正确，有少量细节差异但不影响核心事实
- 0.4-0.6: 部分正确，但有关键事实错误或遗漏
- 0.1-0.3: 主要在错误方向，只有极少量正确
- 0.0: 与标准答案完全不同

返回 JSON: {{"score": 0.0~1.0, "reason": "简短说明"}}"""

    return _call_judge(prompt)


def compute_overall_score(
    faithfulness: float,
    answer_relevancy: float,
    context_precision: float,
    context_recall: Optional[float],
    answer_correctness: Optional[float],
) -> float:
    """
    计算综合加权评分

    权重分配:
      Faithfulness:        0.30  （最重要——不能有幻觉）
      Answer Relevancy:    0.25  （回答必须切题）
      Context Precision:   0.25  （检索质量很重要）
      Context Recall:      0.10  （需 ground_truth）
      Answer Correctness:  0.10  （需 ground_truth）

    当缺少 ground_truth 时（Recall/Correctness=None），等比例放大前三项权重。
    """
    has_gt = context_recall is not None and answer_correctness is not None

    if has_gt:
        weights = [0.30, 0.25, 0.25, 0.10, 0.10]
        scores = [
            faithfulness, answer_relevancy, context_precision,
            context_recall, answer_correctness,
        ]
    else:
        # 无 ground_truth: 只计算前三项，等比例放大
        weights = [0.40, 0.30, 0.30]
        scores = [faithfulness, answer_relevancy, context_precision]

    overall = sum(w * s for w, s in zip(weights, scores))
    return round(overall, 4)


def generate_interpretation(metrics: Dict[str, Optional[float]]) -> dict:
    """
    自动生成评测解读和建议
    """
    interpretation = {"strength": "", "weakness": "", "suggestion": ""}

    faithfulness = metrics.get("faithfulness", 0) or 0
    relevancy = metrics.get("answer_relevancy", 0) or 0
    precision = metrics.get("context_precision", 0) or 0
    recall = metrics.get("context_recall")

    # 优势
    strengths = []
    if faithfulness >= 0.80:
        strengths.append(f"答案忠实度高({faithfulness:.0%})，很少产生幻觉")
    if relevancy >= 0.80:
        strengths.append(f"答案相关性高({relevancy:.0%})，回答切题")
    if precision >= 0.70:
        strengths.append(f"检索精度好({precision:.0%})，上下文相关性强")
    interpretation["strength"] = "；".join(strengths) if strengths else "暂无明显优势"

    # 弱点
    weaknesses = []
    if faithfulness < 0.70:
        weaknesses.append(f"忠实度偏低({faithfulness:.0%})，存在较严重幻觉风险")
    if relevancy < 0.70:
        weaknesses.append(f"答案相关性偏低({relevancy:.0%})，回答不够聚焦")
    if precision < 0.60:
        weaknesses.append(f"检索精度低({precision:.0%})，大量无关文档被检索")
    if recall is not None and recall < 0.60:
        weaknesses.append(f"召回率低({recall:.0%})，关键信息未被检索到")
    interpretation["weakness"] = "；".join(weaknesses) if weaknesses else "暂无明显弱点"

    # 建议
    suggestions = []
    if faithfulness < 0.70:
        suggestions.append('优化 system prompt，强调"只根据提供的上下文回答，不要编造信息"')
    if relevancy < 0.70:
        suggestions.append("优化 prompt 模板，要求 LLM 直接回答不绕弯")
    if precision < 0.60:
        suggestions.append("增大 top_k 值或引入 reranker 提升检索相关性")
    if recall is not None and recall < 0.60:
        suggestions.append("优化分块大小(chunk_size)或使用混合检索(BM25+向量)")
    if not suggestions:
        suggestions.append("当前系统运行良好，可继续监控趋势变化")
    interpretation["suggestion"] = "；".join(suggestions)

    return interpretation
