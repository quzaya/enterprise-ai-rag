"""聊天 API — SSE 流式 RAG 问答 + 会话管理"""

import json
import logging
import asyncio
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from openai import AsyncOpenAI

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.user import User
from app.models.chat import MessageRole
from app.models.document import Document
from app.rag.embeddings import embed_query
from app.rag.vector_store import hybrid_search
from app.schemas.chat import (
    ChatRequest,
    SessionCreate,
    SessionUpdate,
    SessionResponse,
    SessionListItem,
    MessageResponse,
)
from app.services.chat_service import (
    create_session,
    get_session,
    get_sessions,
    update_session,
    delete_session,
    add_message,
    get_messages,
    update_session_title,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat")

# RAG 提示词模板
RAG_SYSTEM_PROMPT = """你是一个专业的企业知识库助手。请严格根据以下参考资料回答用户问题。

【参考资料】
{context}

【规则】
- 仅基于参考资料回答，绝不编造信息
- 如果资料中没有相关信息，请诚实地说"未找到相关信息"
- 引用资料时请说明具体来源
- 保持回答简洁、专业、有条理"""


def _build_rag_context(
    db: Session,
    kb_id: int,
    question: str,
    top_k: int = 5,
) -> tuple[str, list[dict]]:
    """检索 + 构建上下文；同时返回引用来源（doc_id / filename / chunk_index）"""
    query_vec = embed_query(question)
    if not query_vec:
        return "（暂无参考资料）", []

    results = hybrid_search(
        kb_id,
        query_vec,
        question,
        top_k=top_k,
        bm25_weight=settings.RAG_BM25_WEIGHT,
    )
    if not results:
        return "（暂无参考资料）", []

    # 查询来源文件名
    doc_ids = sorted(
        {r["metadata"].get("doc_id") for r in results if r["metadata"].get("doc_id")}
    )
    filename_map: dict = {}
    if doc_ids:
        docs = db.query(Document).filter(Document.id.in_(doc_ids)).all()
        filename_map = {d.id: d.original_filename for d in docs}

    chunks = []
    sources = []
    seen_src = set()
    for i, r in enumerate(results, 1):
        chunks.append(f"[{i}] {r['text']}")
        meta = r.get("metadata") or {}
        doc_id = meta.get("doc_id")
        key = (doc_id, meta.get("chunk_index"))
        if doc_id and key not in seen_src:
            seen_src.add(key)
            sources.append({
                "doc_id": doc_id,
                "filename": filename_map.get(doc_id) or f"doc_{doc_id}",
                "chunk_index": meta.get("chunk_index"),
            })
    return "\n\n".join(chunks), sources


def _build_messages(context: str, history: list, question: str) -> list[dict]:
    """构建发送给 LLM 的消息列表"""
    messages = [
        {"role": "system", "content": RAG_SYSTEM_PROMPT.format(context=context)},
    ]
    # 加入历史消息（最近 10 轮，避免 token 过多）
    for msg in history[-20:]:  # 10 轮 = 20 条消息
        messages.append({"role": msg.role.value, "content": msg.content})
    messages.append({"role": "user", "content": question})
    return messages


async def _stream_chat(
    kb_id: int,
    question: str,
    session_id: int,
    user_id: int,
    db: Session,
) -> AsyncGenerator[str, None]:
    """SSE 流式生成器（复用请求级会话，与依赖注入保持一致）"""
    full_answer = ""
    saved = False

    try:
        # 1️⃣ RAG 检索
        context, sources = _build_rag_context(db, kb_id, question, top_k=settings.RAG_TOP_K)

        # 2️⃣ 获取对话历史
        history = get_messages(db, session_id)

        # 3️⃣ 构建消息
        messages = _build_messages(context, history, question)

        # 4️⃣ 调用 DeepSeek 流式 API
        client = AsyncOpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_BASE_URL,
        )

        stream = await client.chat.completions.create(
            model=settings.LLM_MODEL_NAME,
            messages=messages,
            stream=True,
            temperature=0.7,
            max_tokens=2000,
        )

        # 5️⃣ 逐 token 推送
        async for chunk in stream:
            delta = chunk.choices[0].delta
            if delta.content:
                token = delta.content
                full_answer += token
                yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"

        # 6️⃣ 保存完整回复
        if full_answer:
            add_message(db, session_id, MessageRole.assistant, full_answer)
            saved = True

        # 6.5️⃣ 发送引用来源
        if sources:
            yield f"data: {json.dumps({'sources': sources, 'session_id': session_id}, ensure_ascii=False)}\n\n"

        # 7️⃣ 发送完成信号
        yield f"data: {json.dumps({'done': True, 'session_id': session_id}, ensure_ascii=False)}\n\n"

    except (GeneratorExit, asyncio.CancelledError):
        # 用户中断生成：保留已生成内容
        if full_answer and not saved:
            try:
                add_message(db, session_id, MessageRole.assistant, full_answer)
                saved = True
            except Exception:
                logger.exception("Failed to save partial answer on cancel")
        raise

    except Exception as e:
        logger.error(f"Chat stream error: {e}")
        error_msg = f"抱歉，生成回答时出现错误：{str(e)}"
        if full_answer:
            error_msg = full_answer  # 保留已生成的内容
        yield f"data: {json.dumps({'error': error_msg, 'session_id': session_id}, ensure_ascii=False)}\n\n"


# ─── RAG 问答 ─────────────────────────────

@router.post("/{kb_id}")
async def chat(
    kb_id: int,
    req: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    RAG 问答（SSE 流式输出）

    - 如果未传 session_id，自动创建新会话
    - 返回 SSE 事件流：{token: "字"} ... {done: true, session_id: N}
    """
    # 1️⃣ 获取或创建会话
    if req.session_id:
        session = get_session(db, req.session_id, current_user.id)
        if not session or session.kb_id != kb_id:
            raise HTTPException(status_code=404, detail="Session not found")
    else:
        session = create_session(db, kb_id, current_user.id, SessionCreate())

    # 2️⃣ 保存用户消息
    add_message(db, session.id, MessageRole.user, req.question)

    # 3️⃣ 自动设置标题（新会话首次问答）
    update_session_title(db, session.id, req.question[:30])

    # 4️⃣ 提交 DB（SSE 流开始前必须 commit）
    db.commit()

    # 5️⃣ 返回 SSE 流
    return StreamingResponse(
        _stream_chat(kb_id, req.question, session.id, current_user.id, db),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # 禁用 nginx 缓冲
        },
    )


# ��── 会话 CRUD ────────────────────────────

@router.post("/{kb_id}/sessions", response_model=SessionResponse, status_code=201)
def create(
    kb_id: int,
    data: SessionCreate = SessionCreate(),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """创建新会话"""
    session = create_session(db, kb_id, current_user.id, data)
    return _session_to_response(session)


@router.get("/{kb_id}/sessions", response_model=list[SessionListItem])
def list_sessions(
    kb_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """列出知识库下所有会话"""
    sessions = get_sessions(db, kb_id, current_user.id)
    return [
        SessionListItem(
            id=s.id,
            kb_id=s.kb_id,
            title=s.title,
            created_at=s.created_at,
            updated_at=s.updated_at,
            message_count=len(s.messages),
        )
        for s in sessions
    ]


@router.get("/{kb_id}/sessions/{session_id}", response_model=SessionResponse)
def get_one(
    kb_id: int,
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取会话详情（含消息历史）"""
    session = get_session(db, session_id, current_user.id)
    if not session or session.kb_id != kb_id:
        raise HTTPException(status_code=404, detail="Session not found")
    return _session_to_response(session)


@router.put("/{kb_id}/sessions/{session_id}", response_model=SessionResponse)
def update(
    kb_id: int,
    session_id: int,
    data: SessionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """更新会话标题"""
    session = update_session(db, session_id, current_user.id, data)
    if not session or session.kb_id != kb_id:
        raise HTTPException(status_code=404, detail="Session not found")
    return _session_to_response(session)


@router.delete("/{kb_id}/sessions/{session_id}")
def delete(
    kb_id: int,
    session_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """删除会话（级联删除所有消息）"""
    session = delete_session(db, session_id, current_user.id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"message": "Session deleted"}


# ─── 辅助 ─────────────────────────────────

def _session_to_response(session) -> SessionResponse:
    """ORM → 响应"""
    return SessionResponse(
        id=session.id,
        kb_id=session.kb_id,
        title=session.title,
        created_at=session.created_at,
        updated_at=session.updated_at,
        messages=[
            MessageResponse(
                id=m.id,
                role=m.role.value,
                content=m.content,
                created_at=m.created_at,
            )
            for m in session.messages
        ],
    )
