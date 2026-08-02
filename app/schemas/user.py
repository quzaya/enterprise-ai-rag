from typing import Optional

from pydantic import BaseModel


class UserLogin(BaseModel):
    """登录请求：用户名 + 密码"""
    username: str
    password: str


class UserCreate(BaseModel):
    """注册请求：全部必填"""
    username: str
    email: str
    password: str


class UserUpdate(BaseModel):
    """更新用户：所有字段可选，只传需要改的"""
    username: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None


class UserResponse(BaseModel):
    """对外返回的用户信息（不含密码）"""
    id: int
    username: str
    email: str
    is_active: bool

    class Config:
        from_attributes = True


class Token(BaseModel):
    """登录成功后返回的 token"""
    access_token: str
    token_type: str = "bearer"
