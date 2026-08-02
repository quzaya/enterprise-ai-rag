from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """统一配置管理，从 .env 文件读取环境变量"""

    # ===== 应用配置 =====
    APP_NAME: str = "Enterprise AI RAG"
    DEBUG: bool = True
    # CORS 白名单（逗号分隔），为空时默认放行所有来源且不允许携带凭证
    CORS_ORIGINS: str = ""

    # ===== 数据库 =====
    DATABASE_URL: str = "sqlite:///./enterprise_ai.db"

    # ===== JWT 认证 =====
    SECRET_KEY: str = "change-me-to-a-real-secret-key-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # ===== LLM 配置（Phase 5 用） =====
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.deepseek.com/v1"
    LLM_MODEL_NAME: str = "deepseek-chat"

    # ===== Embedding 配置（Phase 4 用） =====
    EMBEDDING_MODEL: str = "BAAI/bge-small-zh-v1.5"
    CHROMA_PERSIST_DIR: str = "./data/chroma_db"

    # ===== RAG 检索配置（Phase 5+ 用） =====
    RAG_TOP_K: int = 5            # 检索返回的最大片段数
    RAG_BM25_WEIGHT: float = 0.3  # BM25 关键词检索权重（0 表示纯向量检索）
    CHUNK_SIZE: int = 500         # 文档分块大小（字符数）
    CHUNK_OVERLAP: int = 80       # 相邻分块重叠字符数

    # ===== 文档上传 =====
    UPLOAD_DIR: str = "./data/uploads"
    MAX_FILE_SIZE: int = 50 * 1024 * 1024  # 50MB

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
