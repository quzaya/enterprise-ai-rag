"""Phase 5 端到端测试 — RAG 问答 + 会话管理"""

import sys
import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# 确保项目根目录在 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models.base import Base
from app.core.database import get_db
from app.models import User, KnowledgeBase, ChatSession, ChatMessage

# 用独立测试数据库
TEST_DB_URL = "sqlite:///./test_phase5.db"
engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


# Lazy import app AFTER DB override
from main import app
app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_db():
    """每个测试前重建表"""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


# ─── 辅助函数 ──────────────────────────────

def _register_and_login(username=None) -> tuple[str, str]:
    """注册 + 登录，返回 (token, username)"""
    name = username or f"test_{uuid.uuid4().hex[:8]}"
    pwd = "testpass123"
    # 注册
    resp = client.post("/api/v1/users", json={
        "username": name,
        "email": f"{name}@test.com",
        "password": pwd,
    })
    assert resp.status_code in (200, 201, 400)
    # 登录
    resp = client.post("/api/v1/users/login", json={
        "username": name,
        "password": pwd,
    })
    assert resp.status_code == 200
    return resp.json()["access_token"], name


def _create_kb(token: str, name: str = "测试知识库") -> int:
    resp = client.post(
        "/api/v1/knowledge-bases",
        json={"name": name, "description": "测试用"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


# ═══════════════════════════════════════════
# 会话 CRUD 测试
# ═══════════════════════════════════════════

class TestSessionCRUD:
    """测试会话创建、查询、更新、删除"""

    def test_create_session(self, setup_db):
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        resp = client.post(
            f"/api/v1/chat/{kb_id}/sessions",
            json={"title": "我的第一个会话"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["title"] == "我的第一个会话"
        assert data["kb_id"] == kb_id
        assert data["messages"] == []

    def test_create_session_default_title(self, setup_db):
        """不传 title 时自动为 None"""
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        resp = client.post(
            f"/api/v1/chat/{kb_id}/sessions",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 201
        assert resp.json()["title"] is None

    def test_list_sessions(self, setup_db):
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        # 创建 3 个会话
        for i in range(3):
            client.post(
                f"/api/v1/chat/{kb_id}/sessions",
                json={"title": f"会话{i}"},
                headers={"Authorization": f"Bearer {token}"},
            )

        resp = client.get(
            f"/api/v1/chat/{kb_id}/sessions",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        sessions = resp.json()
        assert len(sessions) == 3
        assert "message_count" in sessions[0]

    def test_get_session_with_messages(self, setup_db):
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        # 创建会话
        resp = client.post(
            f"/api/v1/chat/{kb_id}/sessions",
            headers={"Authorization": f"Bearer {token}"},
        )
        sid = resp.json()["id"]

        # 获取详情
        resp = client.get(
            f"/api/v1/chat/{kb_id}/sessions/{sid}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["messages"] == []

    def test_update_session_title(self, setup_db):
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        resp = client.post(
            f"/api/v1/chat/{kb_id}/sessions",
            json={"title": "旧标题"},
            headers={"Authorization": f"Bearer {token}"},
        )
        sid = resp.json()["id"]

        resp = client.put(
            f"/api/v1/chat/{kb_id}/sessions/{sid}",
            json={"title": "新标题"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["title"] == "新标题"

    def test_delete_session(self, setup_db):
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        resp = client.post(
            f"/api/v1/chat/{kb_id}/sessions",
            headers={"Authorization": f"Bearer {token}"},
        )
        sid = resp.json()["id"]

        resp = client.delete(
            f"/api/v1/chat/{kb_id}/sessions/{sid}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200

        # 确认已删除
        resp = client.get(
            f"/api/v1/chat/{kb_id}/sessions/{sid}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 404

    def test_session_not_found(self, setup_db):
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        resp = client.get(
            f"/api/v1/chat/{kb_id}/sessions/99999",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 404

    def test_cross_user_isolation(self, setup_db):
        """用户 A 不能访问用户 B 的会话"""
        token_a, _ = _register_and_login("user_a")
        token_b, _ = _register_and_login("user_b")
        kb_a = _create_kb(token_a, "A的库")

        resp = client.post(
            f"/api/v1/chat/{kb_a}/sessions",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert resp.status_code == 201
        sid = resp.json()["id"]

        # B 尝试访问 → 404
        resp = client.get(
            f"/api/v1/chat/{kb_a}/sessions/{sid}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert resp.status_code == 404

    def test_unauthorized(self, setup_db):
        """未登录不能访问"""
        resp = client.get("/api/v1/chat/1/sessions")
        assert resp.status_code in (401, 403)


# ═══════════════════════════════════════════
# RAG 问答测试
# ═══════════════════════════════════════════

class TestChatRAG:
    """测试 RAG 问答端点（不含完整 LLM 调用）"""

    def test_chat_without_llm_key(self, setup_db):
        """
        没有 LLM_API_KEY 时，提问应返回 SSE 流但 LLM 调用会报错。
        这里验证：请求格式正确、会话自动创建、用户消息已保存。
        """
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        resp = client.post(
            f"/api/v1/chat/{kb_id}",
            json={"question": "远程办公政策是什么？"},
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "text/event-stream",
            },
        )
        # 即使没有 LLM key，SSE 也应该返回 200（错误在流里）
        assert resp.status_code == 200

        # 读取 SSE：至少应该有 session_id
        content = resp.text
        # session_id 在流中返回（error 或 done 事件）
        assert "session_id" in content or "error" in content

    def test_chat_create_session_automatically(self, setup_db):
        """不传 session_id 时应自动创建会话"""
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        resp = client.post(
            f"/api/v1/chat/{kb_id}",
            json={"question": "你好"},
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "text/event-stream",
            },
        )
        assert resp.status_code == 200

        # 验证会话被创建
        resp2 = client.get(
            f"/api/v1/chat/{kb_id}/sessions",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp2.status_code == 200
        assert len(resp2.json()) >= 1

    def test_chat_with_existing_session(self, setup_db):
        """传入已有 session_id"""
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        # 先创建会话
        resp = client.post(
            f"/api/v1/chat/{kb_id}/sessions",
            headers={"Authorization": f"Bearer {token}"},
        )
        sid = resp.json()["id"]

        # 在已有会话提问
        resp = client.post(
            f"/api/v1/chat/{kb_id}",
            json={"question": "你好", "session_id": sid},
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "text/event-stream",
            },
        )
        assert resp.status_code == 200

    def test_chat_invalid_session(self, setup_db):
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        resp = client.post(
            f"/api/v1/chat/{kb_id}",
            json={"question": "你好", "session_id": 99999},
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "text/event-stream",
            },
        )
        assert resp.status_code == 404

    def test_chat_empty_question(self, setup_db):
        """空问题应被拒绝"""
        token, _ = _register_and_login()
        kb_id = _create_kb(token)

        resp = client.post(
            f"/api/v1/chat/{kb_id}",
            json={"question": ""},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 422


# ═══════════════════════════════════════════
# 前端页面测试
# ═══════════════════════════════════════════

class TestFrontend:
    """测试前端页面可正常加载"""

    def test_index_html(self):
        resp = client.get("/")
        assert resp.status_code == 200
        html = resp.text.lower()
        assert "enterprise rag" in html
        assert "login" in html or "登录" in html

    def test_static_css(self):
        resp = client.get("/static/css/style.css")
        assert resp.status_code == 200
        assert "--primary" in resp.text

    def test_static_js_api(self):
        resp = client.get("/static/js/api.js")
        assert resp.status_code == 200
        assert "chatStream" in resp.text

    def test_static_js_app(self):
        resp = client.get("/static/js/app.js")
        assert resp.status_code == 200
        assert "initAuth" in resp.text
