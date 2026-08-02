import threading
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_access_token
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate, UserResponse, Token
from app.services.user_service import (
    create_user as service_create_user,
    get_users as service_get_users,
    get_user as service_get_user,
    update_user as service_update_user,
    delete_user as service_delete_user,
    authenticate_user,
)


router = APIRouter()

# ===== 登录限流（内存实现，进程内有效；多实例部署建议换用 Redis）=====
_LOGIN_FAILURES: dict[str, list[float]] = defaultdict(list)
_LOGIN_LOCK = threading.Lock()
LOGIN_RATE_LIMIT = 5      # 窗口内最大失败次数
LOGIN_RATE_WINDOW = 60    # 窗口（秒）


def _client_ip(request: Request) -> str:
    """获取客户端 IP（优先信任 X-Forwarded-For 首段，需反代层过滤）"""
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _record_login_failure(ip: str, username: str):
    """记录一次失败尝试；超过窗口内次数上限时抛 429"""
    key = f"{ip}:{username}"
    now = time.time()
    with _LOGIN_LOCK:
        recent = [t for t in _LOGIN_FAILURES[key] if now - t < LOGIN_RATE_WINDOW]
        if len(recent) >= LOGIN_RATE_LIMIT:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="登录失败次数过多，请稍后再试",
            )
        recent.append(now)
        _LOGIN_FAILURES[key] = recent


def _clear_login_failures(ip: str, username: str):
    """登录成功后清空失败计数"""
    with _LOGIN_LOCK:
        _LOGIN_FAILURES.pop(f"{ip}:{username}", None)


# ========== 公开接口（无需登录） ==========


@router.post("/users/login", response_model=Token)
async def login(request: Request, db: Session = Depends(get_db)):
    """用户登录：同时支持 Swagger UI 的表单格式和程序调用的 JSON 格式"""
    content_type = request.headers.get("content-type", "")

    if "application/json" in content_type:
        body = await request.json()
        username = body.get("username")
        password = body.get("password")
    else:
        form = await request.form()
        username = form.get("username")
        password = form.get("password")

    if not username or not password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="username and password are required",
        )

    ip = _client_ip(request)
    user = authenticate_user(db, username, password)
    if not user:
        _record_login_failure(ip, username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    _clear_login_failures(ip, username)
    access_token = create_access_token(data={"sub": str(user.id)})
    return Token(access_token=access_token, token_type="bearer")


# ========== 需要登录的接口 ==========


@router.get("/users/me", response_model=UserResponse)
def read_current_user(current_user=Depends(get_current_user)):
    """获取当前登录用户的个人信息"""
    return current_user


# ========== CRUD 接口（后���可加认证保护） ==========


@router.post("/users", response_model=UserResponse)
def create_user(user: UserCreate, db: Session = Depends(get_db)):
    try:
        return service_create_user(db, user)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))


@router.get("/users", response_model=list[UserResponse])
def get_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 安全：普通用户只能查询自己的信息，避免泄露全量用户列表
    return [current_user]


@router.get("/users/{id}", response_model=UserResponse)
def get_user(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only view your own account")
    user = service_get_user(db, id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.put("/users/{id}", response_model=UserResponse)
def update_user(
    id: int,
    user_data: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only update your own account")
    try:
        user = service_update_user(db, id, user_data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.delete("/users/{id}")
def delete_user(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only delete your own account")
    user = service_delete_user(db, id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": "User deleted successfully"}
