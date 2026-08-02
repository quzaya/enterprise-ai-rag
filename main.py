from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
import os

from app.api.health import router as health_router
from app.api.users import router as users_router
from app.api.knowledge_bases import router as kb_router
from app.api.documents import router as docs_router
from app.api.chat import router as chat_router
from app.api.evaluation import router as eval_router
from app.rag.embeddings import preload_embedding_model
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时预加载嵌入模型（失败不阻断启动，健康检查会暴露状态）"""
    if not settings.DEBUG:
        if (
            settings.SECRET_KEY == "change-me-to-a-real-secret-key-in-production"
            or len(settings.SECRET_KEY) < 32
        ):
            raise RuntimeError(
                "生产环境禁止使用弱 SECRET_KEY：请通过 .env 设置至少 32 位的随机密钥"
            )
    preload_embedding_model()
    yield

app = FastAPI(
    title="Enterprise AI RAG",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS 中间件：支持通过 CORS_ORIGINS 配置白名单（逗号分隔）
cors_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
if not cors_origins:
    # 未配置白名单时默认放行全部来源（开发环境），但不允许携带凭证
    cors_origins = ["*"]
    allow_credentials = False
else:
    allow_credentials = True

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 所有 API 统一挂在 /api/v1 下
app.include_router(health_router, prefix="/api/v1", tags=["health"])
app.include_router(users_router, prefix="/api/v1", tags=["users"])
app.include_router(kb_router, prefix="/api/v1", tags=["knowledge-bases"])
app.include_router(docs_router, prefix="/api/v1", tags=["documents"])
app.include_router(chat_router, prefix="/api/v1", tags=["chat"])
app.include_router(eval_router, prefix="/api/v1", tags=["evaluation"])

# 前端静态文件
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/")
def root():
    """返回前端 SPA 入口"""
    index_path = os.path.join(os.path.dirname(__file__), "static", "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return RedirectResponse(url="/docs")


@app.get("/diag")
def diag():
    """诊断页面"""
    diag_path = os.path.join(os.path.dirname(__file__), "static", "diag.html")
    if os.path.exists(diag_path):
        return FileResponse(diag_path)
    return {"error": "diag.html not found"}
