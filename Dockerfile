# Enterprise AI RAG — 应用镜像
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/model_cache \
    DATABASE_URL=sqlite:////app/data/enterprise_ai.db \
    UPLOAD_DIR=/app/data/uploads \
    CHROMA_PERSIST_DIR=/app/data/chroma_db

WORKDIR /app

# 先拷贝依赖清单，充分利用镜像缓存层
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 项目代码
COPY app ./app
COPY alembic.ini .
COPY alembic ./alembic
COPY static ./static
COPY main.py create_db.py ./

# 数据与模型缓存目录（运行时通过卷挂载）
RUN mkdir -p /app/data/uploads /app/data/chroma_db /app/model_cache

EXPOSE 8000

# 启动前自动执行数据库迁移，然后启动服务
# 首次启动会向 HF_HOME 卷下载嵌入模型（约 130MB，需网络）
CMD ["sh", "-c", "alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port 8000"]
