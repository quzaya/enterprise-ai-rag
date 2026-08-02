"""批量删除端点 + 重试端点集成测试"""

import os
import sys
import tempfile
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 向量库使用独立临时目录，避免污染真实 data/chroma_db
_CHROMA_TMP = tempfile.mkdtemp(prefix="chroma_bt_")
os.environ["CHROMA_PERSIST_DIR"] = _CHROMA_TMP

from app.models.base import Base
from app.core.database import get_db

TEST_DB_URL = "sqlite:///./test_batch_delete.db"
engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


from main import app

app.dependency_overrides[get_db] = override_get_db

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def teardown_module():
    engine.dispose()
    db_path = os.path.join(os.path.dirname(__file__), "..", "test_batch_delete.db")
    if os.path.exists(db_path):
        os.remove(db_path)


def _auth():
    name = f"bt_{uuid.uuid4().hex[:8]}"
    client.post(
        "/api/v1/users",
        json={"username": name, "email": f"{name}@t.com", "password": "test123456"},
    )
    r = client.post("/api/v1/users/login", json={"username": name, "password": "test123456"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _create_kb(auth):
    r = client.post(
        "/api/v1/knowledge-bases",
        json={"name": f"kb-{uuid.uuid4().hex[:6]}"},
        headers=auth,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _create_doc(auth, kb_id, name="doc.txt"):
    r = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        json={
            "filename": name,
            "original_filename": name,
            "file_path": f"./data/uploads/{name}",
            "file_type": "txt",
            "file_size": 10,
            "knowledge_base_id": kb_id,
        },
        headers=auth,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


class TestBatchDelete:
    def test_batch_delete(self, setup_db):
        auth = _auth()
        kb_id = _create_kb(auth)
        ids = [_create_doc(auth, kb_id) for _ in range(3)]
        r = client.post(
            f"/api/v1/knowledge-bases/{kb_id}/documents/batch-delete",
            json={"ids": ids},
            headers=auth,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["deleted"] == 3
        assert data["failed"] == 0
        assert client.get(f"/api/v1/knowledge-bases/{kb_id}/documents", headers=auth).json() == []

    def test_batch_delete_partial(self, setup_db):
        auth = _auth()
        kb_id = _create_kb(auth)
        doc_id = _create_doc(auth, kb_id)
        r = client.post(
            f"/api/v1/knowledge-bases/{kb_id}/documents/batch-delete",
            json={"ids": [doc_id, 99999]},
            headers=auth,
        )
        assert r.status_code == 200
        assert r.json()["deleted"] == 1
        assert r.json()["failed_ids"] == [99999]

    def test_batch_delete_empty_rejected(self, setup_db):
        auth = _auth()
        kb_id = _create_kb(auth)
        r = client.post(
            f"/api/v1/knowledge-bases/{kb_id}/documents/batch-delete",
            json={"ids": []},
            headers=auth,
        )
        assert r.status_code == 422

    def test_batch_delete_requires_auth(self, setup_db):
        r = client.post("/api/v1/knowledge-bases/1/documents/batch-delete", json={"ids": [1]})
        assert r.status_code in (401, 403)

    def test_batch_delete_cross_user(self, setup_db):
        auth_a = _auth()
        auth_b = _auth()
        kb_a = _create_kb(auth_a)
        doc_id = _create_doc(auth_a, kb_a)
        r = client.post(
            f"/api/v1/knowledge-bases/{kb_a}/documents/batch-delete",
            json={"ids": [doc_id]},
            headers=auth_b,
        )
        assert r.status_code == 404


class TestRetry:
    def test_retry_failed_doc(self, setup_db):
        auth = _auth()
        kb_id = _create_kb(auth)
        doc_id = _create_doc(auth, kb_id)
        upd = client.put(
            f"/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}",
            json={"status": "failed", "error_message": "boom"},
            headers=auth,
        )
        assert upd.status_code == 200
        r = client.post(f"/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}/retry", headers=auth)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "uploaded"
        assert r.json()["message"] == "Retry triggered"

    def test_retry_only_failed(self, setup_db):
        auth = _auth()
        kb_id = _create_kb(auth)
        doc_id = _create_doc(auth, kb_id)  # status=uploaded
        r = client.post(f"/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}/retry", headers=auth)
        assert r.status_code == 400

    def test_retry_not_found(self, setup_db):
        auth = _auth()
        kb_id = _create_kb(auth)
        r = client.post(f"/api/v1/knowledge-bases/{kb_id}/documents/99999/retry", headers=auth)
        assert r.status_code == 404


class TestDeleteKnowledgeBase:
    def test_delete_kb_cascades_related_data(self, setup_db):
        """删除知识库应级联删除文档、会话与评测数据（回归：NOT NULL kb_id 报错）"""
        from app.models.chat import ChatSession
        from app.models.evaluation import EvaluationDataset, EvaluationTask, EvaluationResult

        name = f"kbd_{uuid.uuid4().hex[:8]}"
        r = client.post(
            "/api/v1/users",
            json={"username": name, "email": f"{name}@t.com", "password": "test123456"},
        )
        uid = r.json()["id"]
        r = client.post("/api/v1/users/login", json={"username": name, "password": "test123456"})
        auth = {"Authorization": f"Bearer {r.json()['access_token']}"}

        kb_id = _create_kb(auth)
        _create_doc(auth, kb_id)

        s = client.post(f"/api/v1/chat/{kb_id}/sessions", json={"title": "s"}, headers=auth)
        assert s.status_code == 201
        r = client.post(
            f"/api/v1/eval/kb/{kb_id}/datasets",
            json={"name": "ds", "source": "manual", "items": [{"question": "q", "ground_truth": "a"}]},
            headers=auth,
        )
        assert r.status_code == 201
        ds_id = r.json()["id"]

        db = TestingSessionLocal()
        task = EvaluationTask(
            kb_id=kb_id, user_id=uid, dataset_id=ds_id,
            status="completed", total_items=1, overall_score=0.9,
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        task_id = task.id
        db.add(EvaluationResult(task_id=task_id, question="q", answer="a", faithfulness=0.9))
        db.commit()
        db.close()

        r = client.delete(f"/api/v1/knowledge-bases/{kb_id}", headers=auth)
        assert r.status_code == 200, r.text

        db = TestingSessionLocal()
        try:
            assert db.query(ChatSession).filter(ChatSession.kb_id == kb_id).count() == 0
            assert db.query(EvaluationDataset).filter(EvaluationDataset.kb_id == kb_id).count() == 0
            assert db.query(EvaluationTask).filter(EvaluationTask.kb_id == kb_id).count() == 0
            assert db.query(EvaluationResult).filter(EvaluationResult.task_id == task_id).count() == 0
        finally:
            db.close()
