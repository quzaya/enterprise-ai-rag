"""聊天服务 — 会话 + 消息 CRUD"""

from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy.sql import func

from app.models.chat import ChatSession, ChatMessage, MessageRole
from app.schemas.chat import SessionCreate, SessionUpdate


# ─── 会话 CRUD ────────────────────────────

def create_session(
    db: Session,
    kb_id: int,
    user_id: int,
    data: SessionCreate,
) -> ChatSession:
    """创建聊天会话"""
    session = ChatSession(
        kb_id=kb_id,
        user_id=user_id,
        title=data.title,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_sessions(
    db: Session,
    kb_id: int,
    user_id: int,
) -> list[ChatSession]:
    """获取知识库下的所有会话（按更新时间倒序）"""
    return (
        db.query(ChatSession)
        .filter(
            ChatSession.kb_id == kb_id,
            ChatSession.user_id == user_id,
        )
        .order_by(ChatSession.updated_at.desc())
        .all()
    )


def get_session(
    db: Session,
    session_id: int,
    user_id: int,
) -> Optional[ChatSession]:
    """获取单个会话（含消息列表）"""
    return (
        db.query(ChatSession)
        .filter(
            ChatSession.id == session_id,
            ChatSession.user_id == user_id,
        )
        .first()
    )


def update_session(
    db: Session,
    session_id: int,
    user_id: int,
    data: SessionUpdate,
) -> Optional[ChatSession]:
    """更新会话标题"""
    session = get_session(db, session_id, user_id)
    if not session:
        return None
    session.title = data.title
    db.commit()
    db.refresh(session)
    return session


def delete_session(
    db: Session,
    session_id: int,
    user_id: int,
) -> Optional[ChatSession]:
    """删除会话（级联删除所有消息）"""
    session = get_session(db, session_id, user_id)
    if session:
        db.delete(session)
        db.commit()
    return session


# ─── 消息 CRUD ────────────────────────────

def add_message(
    db: Session,
    session_id: int,
    role: MessageRole,
    content: str,
) -> ChatMessage:
    """添加一条消息"""
    msg = ChatMessage(
        session_id=session_id,
        role=role,
        content=content,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


def get_messages(
    db: Session,
    session_id: int,
) -> list[ChatMessage]:
    """获取会话所有消息（按时间顺序）"""
    return (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )


def update_session_title(
    db: Session,
    session_id: int,
    title: str,
):
    """自动设置会话标题（首次问答后取问题前30字）"""
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
    if session and not session.title:
        session.title = title[:30]
        session.updated_at = func.now()
        db.commit()
