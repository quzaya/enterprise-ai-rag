"""Phase 6: 评测系统测试 — 单元测��� + API 集成测试"""

import sys
import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models.base import Base
from app.core.database import get_db

# 独立测试数据库
TEST_DB_URL = "sqlite:///./test_phase6.db"
engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


# Override BEFORE importing app
from main import app
app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_db():
    """每个测试前创建表，测试后清理"""
    Base.metadata.create_all(bind=engine)
    yield
    # 只清理评测相关的表
    with engine.connect() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            if table.name.startswith("evaluation_"):
                conn.execute(table.delete())
        # 清理用户和知识库
        from app.models import User, KnowledgeBase
        conn.execute(KnowledgeBase.__table__.delete())
        conn.execute(User.__table__.delete())
        conn.commit()


def teardown_module():
    """测试结束后删除 DB 文件"""
    engine.dispose()
    db_path = os.path.join(os.path.dirname(__file__), "..", "test_phase6.db")
    if os.path.exists(db_path):
        os.remove(db_path)


# ════════════════════════════════════════════
# Helpers
# ════════════════════════════════════════════

def register_and_login(username=None, password="test123456"):
    """注册 + 登录，返回 auth headers。username 为 None 时自动生成唯一名"""
    if username is None:
        username = f"evaltest_{uuid.uuid4().hex[:8]}"
    client.post("/api/v1/users", json={
        "username": username,
        "email": f"{username}@test.com",
        "password": password,
    })
    resp = client.post("/api/v1/users/login", json={
        "username": username,
        "password": password,
    })
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def create_kb(auth):
    """创建测试知识库"""
    resp = client.post("/api/v1/knowledge-bases", json={
        "name": f"评测测试KB-{uuid.uuid4().hex[:6]}",
        "description": "测试用",
    }, headers=auth)
    return resp.json()["id"]


# ════════════════════════════════════════════
# 单元测试: evaluator
# ════════════════════════════════════════════

LLM_AVAILABLE = bool(os.environ.get("LLM_API_KEY"))


class TestEvaluator:
    """评测引擎单元测试"""

    def test_compute_overall_no_gt(self):
        """综合评分 — 无 ground_truth"""
        from app.rag.evaluator import compute_overall_score
        score = compute_overall_score(0.9, 0.8, 0.85, None, None)
        assert 0.0 <= score <= 1.0
        # 0.4*0.9 + 0.3*0.8 + 0.3*0.85 = 0.855
        assert abs(score - 0.855) < 0.01

    def test_compute_overall_with_gt(self):
        """综合评分 — 有 ground_truth"""
        from app.rag.evaluator import compute_overall_score
        score = compute_overall_score(0.9, 0.8, 0.85, 0.7, 0.75)
        assert 0.0 <= score <= 1.0
        expected = 0.30*0.9 + 0.25*0.8 + 0.25*0.85 + 0.10*0.7 + 0.10*0.75
        assert abs(score - expected) < 0.01

    def test_generate_interpretation_has_all_fields(self):
        """自动解读包含所有字段"""
        from app.rag.evaluator import generate_interpretation
        metrics = {"faithfulness": 0.85, "answer_relevancy": 0.50, "context_precision": 0.45}
        result = generate_interpretation(metrics)
        assert "strength" in result
        assert "weakness" in result
        assert "suggestion" in result

    def test_generate_interpretation_all_good(self):
        """全优时的解读"""
        from app.rag.evaluator import generate_interpretation
        metrics = {"faithfulness": 0.90, "answer_relevancy": 0.88, "context_precision": 0.85}
        result = generate_interpretation(metrics)
        assert result["strength"] is not None


# ════════════════════════════════════════════
# API 集成测试: 数据集
# ════════════════════════════════════════════

class TestDatasetAPI:
    """数据集 CRUD"""

    def test_create_manual_dataset(self):
        """创建手动数据集"""
        auth = register_and_login()
        kb_id = create_kb(auth)

        resp = client.post(f"/api/v1/eval/kb/{kb_id}/datasets", json={
            "name": "测试数据集",
            "source": "manual",
            "items": [
                {"question": "什么是人工智能？", "ground_truth": "人工智能是计算机科学的分支"},
                {"question": "RAG 是什么？", "ground_truth": "检索增强生成技术"},
            ],
        }, headers=auth)
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["name"] == "测试数据集"
        assert data["item_count"] == 2
        assert data["source"] == "manual"

    def test_list_datasets(self):
        """列出数据集"""
        auth = register_and_login()
        kb_id = create_kb(auth)

        client.post(f"/api/v1/eval/kb/{kb_id}/datasets", json={
            "name": "列表测试",
            "source": "manual",
            "items": [{"question": "test?"}],
        }, headers=auth)

        resp = client.get(f"/api/v1/eval/kb/{kb_id}/datasets", headers=auth)
        assert resp.status_code == 200
        datasets = resp.json()
        assert len(datasets) >= 1

    def test_get_dataset_detail(self):
        """获取数据集详情"""
        auth = register_and_login()
        kb_id = create_kb(auth)

        create_resp = client.post(f"/api/v1/eval/kb/{kb_id}/datasets", json={
            "name": "详情测试",
            "source": "manual",
            "items": [{"question": "Q1?", "ground_truth": "A1"}],
        }, headers=auth)
        ds_id = create_resp.json()["id"]

        resp = client.get(f"/api/v1/eval/datasets/{ds_id}", headers=auth)
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "详情测试"
        assert len(data["items"]) == 1
        assert data["items"][0]["question"] == "Q1?"

    def test_delete_dataset(self):
        """删除数据集"""
        auth = register_and_login()
        kb_id = create_kb(auth)

        create_resp = client.post(f"/api/v1/eval/kb/{kb_id}/datasets", json={
            "name": "删除测试",
            "source": "manual",
            "items": [{"question": "Q?"}],
        }, headers=auth)
        ds_id = create_resp.json()["id"]

        resp = client.delete(f"/api/v1/eval/datasets/{ds_id}", headers=auth)
        assert resp.status_code == 200

        # 确认已删除
        resp2 = client.get(f"/api/v1/eval/datasets/{ds_id}", headers=auth)
        assert resp2.status_code == 404

    def test_create_empty_dataset_rejected(self):
        """空数据集应拒绝"""
        auth = register_and_login()
        kb_id = create_kb(auth)

        resp = client.post(f"/api/v1/eval/kb/{kb_id}/datasets", json={
            "name": "空",
            "source": "manual",
            "items": [],
        }, headers=auth)
        assert resp.status_code == 422  # Pydantic min_length validation

    def test_unauthorized(self):
        """未认证访问应拒绝"""
        resp = client.get("/api/v1/eval/kb/1/datasets")
        assert resp.status_code == 401

    def test_user_isolation(self):
        """不同用户的数据隔离"""
        auth1 = register_and_login("user_a", "pass123456")
        auth2 = register_and_login("user_b", "pass123456")
        kb1 = create_kb(auth1)

        # user_a 创建数据集
        ds_resp = client.post(f"/api/v1/eval/kb/{kb1}/datasets", json={
            "name": "user_a的数据集",
            "source": "manual",
            "items": [{"question": "Q?"}],
        }, headers=auth1)
        ds_id = ds_resp.json()["id"]

        # user_b 无法访问
        resp = client.get(f"/api/v1/eval/datasets/{ds_id}", headers=auth2)
        assert resp.status_code == 404


# ════════════════════════════════════════════
# API 集成测试: 任务
# ════════════════════════════════════════════

class TestTaskAPI:
    """评测任务 API"""

    def test_create_task(self):
        """创建评测任务"""
        if not LLM_AVAILABLE:
            pytest.skip("LLM_API_KEY not set")

        auth = register_and_login()
        kb_id = create_kb(auth)

        ds_resp = client.post(f"/api/v1/eval/kb/{kb_id}/datasets", json={
            "name": "评测任务测试",
            "source": "manual",
            "items": [{"question": "测试问题"}],
        }, headers=auth)
        ds_id = ds_resp.json()["id"]

        resp = client.post(f"/api/v1/eval/kb/{kb_id}/run", json={
            "dataset_id": ds_id,
        }, headers=auth)
        assert resp.status_code == 201, resp.text
        task = resp.json()
        assert task["status"] in ("pending", "running")

    def test_get_dashboard(self):
        """获取仪表盘数据"""
        auth = register_and_login()
        kb_id = create_kb(auth)

        resp = client.get(f"/api/v1/eval/kb/{kb_id}/dashboard", headers=auth)
        assert resp.status_code == 200
        data = resp.json()
        assert data["kb_id"] == kb_id
        assert "task_count" in data

    def test_list_tasks_empty(self):
        """空任务列表"""
        auth = register_and_login()
        kb_id = create_kb(auth)

        resp = client.get(f"/api/v1/eval/kb/{kb_id}/tasks", headers=auth)
        assert resp.status_code == 200
        assert resp.json() == []

    def test_task_not_found(self):
        """查询不存在的任务"""
        auth = register_and_login()
        resp = client.get("/api/v1/eval/tasks/99999", headers=auth)
        assert resp.status_code == 404

    def test_report_not_ready(self):
        """未完成的任务请求报告应报错"""
        if not LLM_AVAILABLE:
            pytest.skip("LLM_API_KEY not set")

        auth = register_and_login()
        kb_id = create_kb(auth)

        ds_resp = client.post(f"/api/v1/eval/kb/{kb_id}/datasets", json={
            "name": "未完成测试",
            "source": "manual",
            "items": [{"question": "Q?"}],
        }, headers=auth)
        ds_id = ds_resp.json()["id"]

        resp = client.post(f"/api/v1/eval/kb/{kb_id}/run", json={
            "dataset_id": ds_id,
        }, headers=auth)
        task_id = resp.json()["id"]

        # 请求报告 (pending 状态)
        resp2 = client.get(f"/api/v1/eval/tasks/{task_id}/report", headers=auth)
        assert resp2.status_code == 400  # "Task not completed yet"


# ════════════════════════════════════════════
# 前端页面加载
# ════════════════════════════════════════════

class TestFrontend:
    """前端静态资源"""

    def test_frontend_html_served(self):
        resp = client.get("/")
        assert resp.status_code == 200

    def test_eval_css_served(self):
        resp = client.get("/static/css/evaluation.css")
        assert resp.status_code == 200

    def test_eval_js_served(self):
        resp = client.get("/static/js/evaluation.js")
        assert resp.status_code == 200
