"""批次 C（P2 增强）测试：混合检索 / 引用来源 / 报告导出 / 数据集去重"""

import os
import random
import sys
import tempfile
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_CHROMA_TMP = tempfile.mkdtemp(prefix="chroma_p2_")
os.environ["CHROMA_PERSIST_DIR"] = _CHROMA_TMP

from app.models.base import Base
from app.core.database import get_db

TEST_DB_URL = "sqlite:///./test_p2.db"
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
    db_path = os.path.join(os.path.dirname(__file__), "..", "test_p2.db")
    if os.path.exists(db_path):
        os.remove(db_path)


def _auth():
    name = f"p2_{uuid.uuid4().hex[:8]}"
    r = client.post(
        "/api/v1/users",
        json={"username": name, "email": f"{name}@t.com", "password": "test123456"},
    )
    uid = r.json()["id"]
    r = client.post("/api/v1/users/login", json={"username": name, "password": "test123456"})
    return uid, {"Authorization": f"Bearer {r.json()['access_token']}"}


def _create_kb(auth):
    r = client.post(
        "/api/v1/knowledge-bases",
        json={"name": f"kb-{uuid.uuid4().hex[:6]}"},
        headers=auth,
    )
    return r.json()["id"]


class TestDedupe:
    def test_dedupe_items(self):
        from app.rag.dataset_generator import dedupe_items

        items = [
            {"question": "什么是RAG？", "ground_truth": "a"},
            {"question": "什么是RAG？", "ground_truth": "b"},
            {"question": " 什么是RAG？ ", "ground_truth": "c"},
            {"question": "", "ground_truth": "d"},
            {"question": "第二个问题", "ground_truth": "e"},
        ]
        result = dedupe_items(items, 10)
        assert len(result) == 2
        assert result[0]["question"] == "什么是RAG？"
        assert result[1]["question"] == "第二个问题"

    def test_dedupe_truncates(self):
        from app.rag.dataset_generator import dedupe_items

        items = [{"question": f"q{i}", "ground_truth": ""} for i in range(5)]
        assert len(dedupe_items(items, 3)) == 3


class TestHybridSearch:
    KB_ID = 880001

    @pytest.fixture(autouse=True)
    def _seed_chroma(self, setup_db):
        from app.rag.vector_store import add_chunks, delete_knowledge_base

        delete_knowledge_base(self.KB_ID)

        texts = [
            "公司远程办公政策：员工每周最多远程办公两天，需提前一天申请。",
            "员工手册第一章：入职流程与试用期说明。",
            "产品手册：API 接口调用说明与错误码。",
            "团建活动安排与报销规则。",
        ]
        random.seed(42)
        embeddings = [
            [random.random() for _ in range(512)] for _ in range(len(texts))
        ]
        add_chunks(self.KB_ID, doc_id=9001, chunks=texts, embeddings=embeddings)
        yield
        delete_knowledge_base(self.KB_ID)

    def test_hybrid_finds_keyword_match(self):
        from app.rag.vector_store import hybrid_search

        random.seed(43)
        query_vec = [random.random() for _ in range(512)]
        results = hybrid_search(self.KB_ID, query_vec, "远程办公政策", top_k=3, bm25_weight=0.5)
        assert len(results) >= 1
        assert "score" in results[0]
        assert "远程办公" in results[0]["text"]

    def test_hybrid_falls_back_to_vector(self):
        from app.rag.vector_store import hybrid_search

        random.seed(44)
        query_vec = [random.random() for _ in range(512)]
        results = hybrid_search(self.KB_ID, query_vec, "远程办公政策", top_k=3, bm25_weight=0)
        assert len(results) <= 3
        assert "text" in results[0]

    def test_tokenize_zh(self):
        from app.rag.vector_store import _tokenize_zh

        tokens = _tokenize_zh("远程办公")
        assert "远程" in tokens
        assert "程办" in tokens


class TestRagContextSources:
    def test_build_rag_context_returns_sources(self, setup_db):
        from app.rag.vector_store import add_chunks
        from app.models.document import Document
        from app.api.chat import _build_rag_context

        uid, auth = _auth()
        kb_id = _create_kb(auth)

        db = TestingSessionLocal()
        doc = Document(
            filename="stored.txt",
            original_filename="政策文档.txt",
            file_path="/tmp/stored.txt",
            file_type="txt",
            file_size=10,
            knowledge_base_id=kb_id,
            uploader_id=uid,
            status="completed",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        random.seed(45)
        embeddings = [[random.random() for _ in range(512)] for _ in range(2)]
        add_chunks(
            kb_id,
            doc.id,
            ["远程办公政策：每周最多两天。", "与问题无关的内容。"],
            embeddings,
        )

        context, sources = _build_rag_context(db, kb_id, "远程办公政策", top_k=2)
        assert context
        assert sources
        assert sources[0]["doc_id"] == doc.id
        assert sources[0]["filename"] == "政策文档.txt"
        db.close()


class TestReportExport:
    def _seed_completed_task(self):
        from app.models.evaluation import EvaluationDataset, EvaluationTask, EvaluationResult

        uid, auth = _auth()
        kb_id = _create_kb(auth)
        db = TestingSessionLocal()
        ds = EvaluationDataset(
            kb_id=kb_id, user_id=uid, name="ds", source="manual",
            items=[{"question": "q"}], item_count=1,
        )
        db.add(ds)
        db.commit()
        db.refresh(ds)
        task = EvaluationTask(
            kb_id=kb_id, user_id=uid, dataset_id=ds.id,
            status="completed", total_items=1, overall_score=0.85,
            avg_faithfulness=0.9, avg_answer_relevancy=0.8,
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        res = EvaluationResult(
            task_id=task.id, question="q", answer="a", contexts=["c"],
            ground_truth="gt", faithfulness=0.9, answer_relevancy=0.8,
        )
        db.add(res)
        db.commit()
        db.refresh(res)
        task_id = task.id
        db.close()
        return task_id, auth

    def test_export_json(self, setup_db):
        import json as _json

        task_id, auth = self._seed_completed_task()
        r = client.get(f"/api/v1/eval/tasks/{task_id}/report/export?fmt=json", headers=auth)
        assert r.status_code == 200, r.text
        data = _json.loads(r.text)
        assert data["task_id"] == task_id
        assert data["results"][0]["question"] == "q"
        assert data["metrics"]["overall_score"] == 0.85

    def test_export_csv(self, setup_db):
        task_id, auth = self._seed_completed_task()
        r = client.get(f"/api/v1/eval/tasks/{task_id}/report/export?fmt=csv", headers=auth)
        assert r.status_code == 200
        assert "question" in r.text
        assert "faithfulness" in r.text
        assert r.headers.get("content-type", "").startswith("text/csv")

    def test_export_requires_completed(self, setup_db):
        from app.models.evaluation import EvaluationDataset, EvaluationTask

        uid, auth = _auth()
        kb_id = _create_kb(auth)
        db = TestingSessionLocal()
        ds = EvaluationDataset(
            kb_id=kb_id, user_id=uid, name="ds", source="manual",
            items=[{"question": "q"}], item_count=1,
        )
        db.add(ds)
        db.commit()
        db.refresh(ds)
        task = EvaluationTask(
            kb_id=kb_id, user_id=uid, dataset_id=ds.id, status="pending", total_items=1,
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        task_id = task.id
        db.close()
        r = client.get(f"/api/v1/eval/tasks/{task_id}/report/export?fmt=json", headers=auth)
        assert r.status_code == 400
