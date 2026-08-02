# Enterprise AI RAG

基于 FastAPI 的企业级检索增强生成（RAG）知识库系统：文档自动解析入库、混合检索、流式问答、质量评测一体。

## 功能特性

- 文档管理：上传 PDF / Word / Markdown / TXT，自动解析 → 中文分块 → BGE 向量化 → ChromaDB 入库，状态全程可见，失败可重试
- 智能检索：向量 + BM25 混合检索，检索参数可配置
- RAG 问答：SSE 流式输出、多会话多轮历史、回答附带引用来源、支持停止/重新生成
- 质量评测：LLM-as-Judge 自动评估 5 项指标，支持 AI 生成数据集与 JSON/CSV 报告导出
- 企业基础：JWT 认证、bcrypt 密码哈希、用户级数据隔离、登录失败限流、CORS 白名单、生产密钥校验

## 技术栈

FastAPI · SQLAlchemy 2.x · SQLite · Alembic · ChromaDB · BGE（sentence-transformers）· DeepSeek（OpenAI SDK）· 原生 HTML/CSS/JS SPA

## 快速开始

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env        # 填写 SECRET_KEY 与 LLM_API_KEY
alembic upgrade head        # 初始化数据库（8 张业务表）
uvicorn main:app --reload
```

- 前端界面：http://127.0.0.1:8000
- API 文档：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/api/v1/

> 首次启动会自动下载嵌入模型 BAAI/bge-small-zh-v1.5（约 130MB，需网络）。

## 测试

```bash
python -m pytest tests/ -q
```

测试全部使用独立数据库与临时目录，不会污染运行数据。

## Docker 部署

```bash
docker compose up -d --build
```

- 访问：http://127.0.0.1:8000（前端）与 http://127.0.0.1:8000/docs（API 文档）
- 业务数据（SQLite、上传文档、向量库）持久化在宿主机 `./data/`；容器重建不丢数据
- 嵌入模型（约 130MB）首次启动自动下载到命名卷 `model_cache`，之后不再重复下载
- 启动时自动执行 `alembic upgrade head` 建表/迁移
- 首次用 Docker 时如需保留现有数据：把 `enterprise_ai.db` 复制为 `data/enterprise_ai.db`（容器内数据库路径）
- 停止：`docker compose down`；查看日志：`docker compose logs -f`

## CI

GitHub Actions（`.github/workflows/ci.yml`）：push/PR 到 main 时自动安装依赖、缓存嵌入模型并运行全部测试（无 LLM_API_KEY 时评测执行用例自动跳过）。

## 数据备份

```bash
python scripts/backup_data.py
```

一键备份 SQLite 数据库、上传文档与向量库到 `data/backups/backup_<时间戳>/`，方便迁移到其他机器。

## 文档

- [项目文档](项目文档_Enterprise_AI_RAG.md)：架构、数据模型、API 与已知问题
- [使用手册](使用手册_Enterprise_AI_RAG.md)：安装配置、前端指南、API 示例与 FAQ
- [修改完善方案](修改完善方案_Enterprise_AI_RAG.md)：修复与增强的实施记录

## 目录结构

```
app/
├── api/         # 路由层（users / knowledge-bases / documents / chat / evaluation / health）
├── core/        # 配置、数据库连接、安全认证
├── models/      # SQLAlchemy ORM（8 张业务表）
├── schemas/     # Pydantic 请求/响应模型
├── services/    # 业务逻辑层
└── rag/         # 解析、分块、嵌入、向量存储、入库管道、评测引擎、数据集生成
static/          # 前端 SPA（含本地化 vendor 资源）
tests/           # pytest 测试套件
alembic/         # 数据库迁移
```
