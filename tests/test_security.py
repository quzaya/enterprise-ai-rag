"""安全加固测试：用户接口仅本人可见 + 登录失败限流"""

import os
import sys
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.models.base import Base
from app.core.database import get_db

TEST_DB_URL = "sqlite:///./test_security.db"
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
    db_path = os.path.join(os.path.dirname(__file__), "..", "test_security.db")
    if os.path.exists(db_path):
        os.remove(db_path)


def _register(username=None):
    name = username or f"sec_{uuid.uuid4().hex[:8]}"
    r = client.post(
        "/api/v1/users",
        json={"username": name, "email": f"{name}@t.com", "password": "test123456"},
    )
    assert r.status_code == 200, r.text
    uid = r.json()["id"]
    r = client.post("/api/v1/users/login", json={"username": name, "password": "test123456"})
    assert r.status_code == 200, r.text
    return uid, {"Authorization": f"Bearer {r.json()['access_token']}"}


class TestUserSelfOnly:
    def test_list_users_returns_only_self(self, setup_db):
        uid, auth = _register()
        r = client.get("/api/v1/users", headers=auth)
        assert r.status_code == 200
        data = r.json()
        assert len(data) == 1
        assert data[0]["id"] == uid

    def test_get_other_user_forbidden(self, setup_db):
        _, auth_a = _register()
        uid_b, _ = _register()
        r = client.get(f"/api/v1/users/{uid_b}", headers=auth_a)
        assert r.status_code == 403

    def test_get_own_user_ok(self, setup_db):
        uid, auth = _register()
        r = client.get(f"/api/v1/users/{uid}", headers=auth)
        assert r.status_code == 200
        assert r.json()["id"] == uid

    def test_update_other_user_forbidden(self, setup_db):
        _, auth_a = _register()
        uid_b, _ = _register()
        r = client.put(
            f"/api/v1/users/{uid_b}",
            json={"username": "hacked"},
            headers=auth_a,
        )
        assert r.status_code == 403

    def test_delete_other_user_forbidden(self, setup_db):
        _, auth_a = _register()
        uid_b, _ = _register()
        r = client.delete(f"/api/v1/users/{uid_b}", headers=auth_a)
        assert r.status_code == 403


class TestLoginRateLimit:
    USERNAME = "nosuch_user_xyz"

    def test_rate_limit_after_repeated_failures(self, setup_db):
        for _ in range(5):
            r = client.post(
                "/api/v1/users/login",
                json={"username": self.USERNAME, "password": "wrong"},
            )
            assert r.status_code == 401
        r = client.post(
            "/api/v1/users/login",
            json={"username": self.USERNAME, "password": "wrong"},
        )
        assert r.status_code == 429

    def test_successful_login_resets_limit(self, setup_db):
        # 失败若干次后，正确登录应成功且不受影响（不同用户名不互相影响）
        uid, auth = _register("ok_user_reset")
        for _ in range(3):
            client.post(
                "/api/v1/users/login",
                json={"username": "ok_user_reset", "password": "wrong"},
            )
        r = client.post(
            "/api/v1/users/login",
            json={"username": "ok_user_reset", "password": "test123456"},
        )
        assert r.status_code == 200


class TestDuplicateRegistration:
    def test_duplicate_username_returns_409(self, setup_db):
        name = f"dup_{uuid.uuid4().hex[:6]}"
        r1 = client.post(
            "/api/v1/users",
            json={"username": name, "email": f"{name}@t.com", "password": "test123456"},
        )
        assert r1.status_code == 200
        r2 = client.post(
            "/api/v1/users",
            json={"username": name, "email": f"{name}2@t.com", "password": "test123456"},
        )
        assert r2.status_code == 409
        assert "已被使用" in r2.json()["detail"]

    def test_duplicate_email_returns_409(self, setup_db):
        name = f"dup_{uuid.uuid4().hex[:6]}"
        email = f"{name}@t.com"
        r1 = client.post(
            "/api/v1/users",
            json={"username": name, "email": email, "password": "test123456"},
        )
        assert r1.status_code == 200
        r2 = client.post(
            "/api/v1/users",
            json={"username": f"{name}x", "email": email, "password": "test123456"},
        )
        assert r2.status_code == 409
