"""
Phase 3+4 集成测试 — 文档解析 → 分块 → 嵌入 → ChromaDB 存储
"""

import os
import sys
import tempfile

import pytest
from fastapi.testclient import TestClient

# 将项目根目录加入 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 隔离运行环境：使用临时目录与独立数据库，避免污染真实数据
_CHROMA_TMP = tempfile.mkdtemp(prefix="chroma_p34_")
_UPLOAD_TMP = tempfile.mkdtemp(prefix="upload_p34_")
os.environ["CHROMA_PERSIST_DIR"] = _CHROMA_TMP
os.environ["UPLOAD_DIR"] = _UPLOAD_TMP
os.environ["DATABASE_URL"] = "sqlite:///./test_phase34.db"

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import get_db
from app.models.base import Base
import app.models  # noqa: F401  注册全部模型

TEST_DB_URL = "sqlite:///./test_phase34.db"
engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()

from app.rag.parser import parse_pdf, parse_docx, parse_markdown, parse_txt, parse_document
from app.rag.chunker import split_text, DEFAULT_CHUNK_SIZE, DEFAULT_CHUNK_OVERLAP
from app.rag.vector_store import (
    get_chroma_client,
    get_collection,
    add_chunks,
    search,
    delete_document,
    delete_knowledge_base,
)
from app.core.config import settings

# settings 为进程级单例：直接修改属性指向临时目录，并重置已缓存的 Chroma 客户端
settings.UPLOAD_DIR = _UPLOAD_TMP
settings.CHROMA_PERSIST_DIR = _CHROMA_TMP
import app.rag.vector_store as _vector_store
_vector_store._chroma_client = None

# 注册 DB override（需在导入 main 之后）
from main import app
app.dependency_overrides[get_db] = override_get_db


# ===== 单元测试: 文档解析 =====

class TestParser:
    """文档解析器单元测试"""

    def test_parse_txt(self):
        """测试 TXT 解析"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write("这是一段测试文本。\n包含多行内容。")
            f.flush()
            path = f.name

        try:
            text = parse_txt(path)
            assert "测试文本" in text
            assert "多行内容" in text
        finally:
            os.unlink(path)

    def test_parse_markdown(self):
        """测试 Markdown 解析"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False, encoding="utf-8") as f:
            f.write("# 标题\n\n这是**加粗**文本。\n\n- 列表项1\n- 列表项2")
            f.flush()
            path = f.name

        try:
            text = parse_markdown(path)
            assert "# 标题" in text
            assert "列表项1" in text
        finally:
            os.unlink(path)

    def test_parse_document_dispatch(self):
        """测试统一入口分发"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write("Hello World")
            f.flush()
            path = f.name

        try:
            text = parse_document(path, "txt")
            assert text == "Hello World"
        finally:
            os.unlink(path)

    def test_unsupported_type(self):
        """测试不支持的文件类型"""
        with pytest.raises(ValueError, match="Unsupported file type"):
            parse_document("test.xyz", "xyz")


# ===== 单元测试: 中文分块 =====

class TestChunker:
    """中文分块器单元测试"""

    def test_basic_chunking(self):
        """测试基本分块"""
        text = "人工智能是计算机科学的一个分支。" * 100
        chunks = split_text(text, chunk_size=200, chunk_overlap=30)
        assert len(chunks) > 1
        assert all(len(c) <= 200 for c in chunks)

    def test_short_text_no_split(self):
        """短文本不应被切分"""
        text = "这是一段短文本。"
        chunks = split_text(text, chunk_size=500, chunk_overlap=80)
        assert len(chunks) == 1
        assert chunks[0] == text

    def test_empty_text(self):
        """空文本应返回空列表"""
        chunks = split_text("")
        assert chunks == []

    def test_overlap(self):
        """测试重叠"""
        text = "AAAA" * 100
        chunks = split_text(text, chunk_size=10, chunk_overlap=5)
        assert len(chunks) > 1
        # 检查重叠: chunk[i] 的结尾和 chunk[i+1] 的开头有重叠
        if len(chunks) >= 2:
            tail = chunks[0][-5:]
            head = chunks[1][:5]
            assert tail == head, f"Expected overlap, got tail={tail!r} head={head!r}"


# ===== 单元测试: 向量存储 =====

class TestVectorStore:
    """ChromaDB 向量存储单元测试"""

    TEST_KB_ID = 99999

    def test_client_init(self):
        """测试 ChromaDB 客户端初始化"""
        client = get_chroma_client()
        assert client is not None

    def test_collection_create(self):
        """测试 Collection 创建"""
        collection = get_collection(self.TEST_KB_ID)
        assert collection is not None
        assert collection.name == f"kb_{self.TEST_KB_ID}"

    def test_add_and_search(self):
        """测试添加向量和检索"""
        # 使用简单的随机向量（不加载 BGE 模型来加速测试）
        import random
        random.seed(42)

        dim = 512
        chunks = [f"这是第{i}个测试文档片段。" for i in range(5)]
        embeddings = [[random.random() for _ in range(dim)] for _ in range(5)]

        count = add_chunks(self.TEST_KB_ID, doc_id=99901, chunks=chunks, embeddings=embeddings)
        assert count == 5

        # 搜索
        query_embedding = [random.random() for _ in range(dim)]
        results = search(self.TEST_KB_ID, query_embedding, top_k=3)
        assert len(results) == 3
        assert "text" in results[0]
        assert "metadata" in results[0]
        assert results[0]["metadata"]["doc_id"] == 99901

    def test_delete_document(self):
        """测试删除文档向量"""
        success = delete_document(self.TEST_KB_ID, doc_id=99901)
        assert success is True

    def test_delete_knowledge_base(self):
        """测试删除知识库"""
        success = delete_knowledge_base(self.TEST_KB_ID)
        assert success is True


# ===== 集成测试: 文档上传 API =====

def _register_and_login(client: TestClient):
    """注册并登录，返回 access_token"""
    import secrets
    username = f"test_{secrets.token_hex(4)}"
    password = "test123456"

    # 注册 (POST /api/v1/users)
    resp = client.post("/api/v1/users", json={
        "username": username,
        "email": f"{username}@test.com",
        "password": password,
    })
    assert resp.status_code in (200, 201, 400), f"Register failed: {resp.status_code} {resp.text}"

    # 登录 (POST /api/v1/users/login)
    resp = client.post("/api/v1/users/login", json={
        "username": username,
        "password": password,
    })
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _create_kb(client: TestClient, token: str) -> int:
    """创建测试知识库"""
    resp = client.post("/api/v1/knowledge-bases", json={
        "name": "测试知识库",
        "description": "Phase 3+4 集成测试",
    }, headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


class TestDocumentUpload:
    """文件上传 API 集成测试"""

    @classmethod
    def setup_class(cls):
        cls.client = TestClient(__import__("main").app)
        cls.token = _register_and_login(cls.client)
        cls.kb_id = _create_kb(cls.client, cls.token)

    def test_upload_txt_file(self):
        """测试上传 TXT 文件"""
        content = "人工智能和大语言模型正在改变世界。" * 50
        files = {
            "file": ("test_doc.txt", content.encode("utf-8"), "text/plain"),
        }
        resp = self.client.post(
            f"/api/v1/knowledge-bases/{self.kb_id}/documents/upload",
            files=files,
            headers={"Authorization": f"Bearer {self.token}"},
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["file_type"] == "txt"
        assert data["status"] == "uploaded"  # 刚上传，还没处理完
        assert "message" in data

    def test_upload_md_file(self):
        """测试上传 Markdown 文件"""
        content = "# 测试标题\n\n这是**测试内容**。\n\n- 列表1\n- 列表2\n"
        files = {
            "file": ("test.md", content.encode("utf-8"), "text/markdown"),
        }
        resp = self.client.post(
            f"/api/v1/knowledge-bases/{self.kb_id}/documents/upload",
            files=files,
            headers={"Authorization": f"Bearer {self.token}"},
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["file_type"] == "md"

    def test_reject_unsupported_file(self):
        """测试拒绝不支持的文件类型"""
        files = {
            "file": ("image.png", b"fake_image_data", "image/png"),
        }
        resp = self.client.post(
            f"/api/v1/knowledge-bases/{self.kb_id}/documents/upload",
            files=files,
            headers={"Authorization": f"Bearer {self.token}"},
        )
        assert resp.status_code == 400

    def test_require_auth(self):
        """测试需要登录"""
        files = {
            "file": ("test.txt", b"content", "text/plain"),
        }
        resp = self.client.post(
            f"/api/v1/knowledge-bases/{self.kb_id}/documents/upload",
            files=files,
        )
        assert resp.status_code in (401, 403)

    def test_list_documents(self):
        """测试列出文档"""
        resp = self.client.get(
            f"/api/v1/knowledge-bases/{self.kb_id}/documents",
            headers={"Authorization": f"Bearer {self.token}"},
        )
        assert resp.status_code == 200
        docs = resp.json()
        # 上面已经上传了 2 个文档
        assert len(docs) >= 2

    def test_get_document(self):
        """测试获取单个文档"""
        # 先列出获取一个文档 ID
        resp = self.client.get(
            f"/api/v1/knowledge-bases/{self.kb_id}/documents",
            headers={"Authorization": f"Bearer {self.token}"},
        )
        docs = resp.json()
        doc_id = docs[0]["id"]

        resp = self.client.get(
            f"/api/v1/knowledge-bases/{self.kb_id}/documents/{doc_id}",
            headers={"Authorization": f"Bearer {self.token}"},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["id"] == doc_id

    def test_delete_document(self):
        """测试删除文档"""
        resp = self.client.get(
            f"/api/v1/knowledge-bases/{self.kb_id}/documents",
            headers={"Authorization": f"Bearer {self.token}"},
        )
        docs = resp.json()
        if docs:
            doc_id = docs[-1]["id"]
            resp = self.client.delete(
                f"/api/v1/knowledge-bases/{self.kb_id}/documents/{doc_id}",
                headers={"Authorization": f"Bearer {self.token}"},
            )
            assert resp.status_code == 200, resp.text


def teardown_module():
    """测试结束后清理独立数据库文件"""
    engine.dispose()
    db_path = os.path.join(os.path.dirname(__file__), "..", "test_phase34.db")
    if os.path.exists(db_path):
        os.remove(db_path)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
