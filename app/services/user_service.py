from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate
from app.core.security import hash_password, verify_password


def create_user(db: Session, user: UserCreate) -> User:
    """创建用户：密码经 bcrypt 哈希后存入 hashed_password 列"""
    new_user = User(
        username=user.username,
        email=user.email,
        hashed_password=hash_password(user.password),
    )
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValueError("用户名或邮箱已被使用，请更换后重试")
    db.refresh(new_user)
    return new_user


def get_users(db: Session) -> list[User]:
    """获取全部用户列表"""
    return db.query(User).all()


def get_user(db: Session, user_id: int) -> Optional[User]:
    """按 ID 查找用户，不存在返回 None"""
    return db.query(User).filter(User.id == user_id).first()


def get_user_by_username(db: Session, username: str) -> Optional[User]:
    """按用户名查找（用于登录认证）"""
    return db.query(User).filter(User.username == username).first()


def update_user(db: Session, user_id: int, user_data: UserUpdate) -> Optional[User]:
    """部分更新用户：只更新传入的非 None 字段，密码自动哈希"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return None

    if user_data.username is not None:
        user.username = user_data.username
    if user_data.email is not None:
        user.email = user_data.email
    if user_data.password is not None:
        user.hashed_password = hash_password(user_data.password)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValueError("用户名或邮箱已被其他账号使用")
    db.refresh(user)
    return user


def delete_user(db: Session, user_id: int) -> Optional[User]:
    """删除用户，返回被删除的 User（不存在返回 None）"""
    user = db.query(User).filter(User.id == user_id).first()
    if user:
        db.delete(user)
        db.commit()
    return user


def authenticate_user(db: Session, username: str, password: str) -> Optional[User]:
    """校验用户名密码，成功返回 User，失败返回 None"""
    user = get_user_by_username(db, username)
    if not user:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user
