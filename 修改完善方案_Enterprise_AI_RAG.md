# Enterprise AI RAG — 修改与完善方案

> 生成时间：2026-08-02
> 依据：全量代码审查（项目文档_Enterprise_AI_RAG.md）+ 运行时复现诊断（本方案第 2 节含已确认根因）
> 适用范围：本方案为"修改 + 完善"两部分的实施计划，可按批次独立执行

---

## 1. 方案摘要

### 1.1 目标

1. **修复已确认的阻断性问题**：文档入库主链路当前不可用（根因已定位，见第 2.1 节）；
2. **补齐工程基础**：依赖声明、数据库迁移、权限安全，保证新环境可一键运行；
3. **完善核心体验**：检索质量、文档处理、对话、评测四项能力的增强；
4. **沉淀工程化能力**：CI、容器化部署、日志监控与代码清理。

### 1.2 优先级总览

| 优先级 | 编号 | 事项 | 性质 | 预估工作量 |
| --- | --- | --- | --- | --- |
| P0 | P0-1 | 修复嵌入模型加载（文档入库失败根因） | 缺陷修复 | 0.5~1h |
| P0 | P0-2 | 补齐依赖声明（python-multipart 等） | 缺陷修复 | 0.1h |
| P0 | P0-3 | 修复数据一致性问题（孤儿记录/残留索引） | 缺陷修复 | 0.5h |
| P1 | P1-1 | Alembic 迁移补齐 chat / evaluation 表 | 架构修复 | 1~2h |
| P1 | P1-2 | 实现文档批量删除端点 | 功能补齐 | 0.5h |
| P1 | P1-3 | 安全加固（用户接口认证、CORS、密钥校验） | 安全修复 | 1h |
| P1 | P1-4 | 错误处理与状态一致性（重试、状态轮询、友好报错） | 体验修复 | 1h |
| P2 | P2-1 | 检索质量增强（混合检索 / rerank / 引用溯源） | 功能增强 | 2~3天 |
| P2 | P2-2 | 文档处理增强（分块参数可配置、队列控制） | 功能增强 | 1~2天 |
| P2 | P2-3 | 对话体验增强（中断保存、来源展示） | 功能增强 | 1天 |
| P2 | P2-4 | 评测系统增强（性能指标、Recall@k、报告导出） | 功能增强 | 2天 |
| P3 | P3-1 | CI（GitHub Actions 跑测试） | 工程化 | 0.5天 |
| P3 | P3-2 | Docker / docker-compose 部署（Phase 7） | 工程化 | 1~2天 |
| P3 | P3-3 | 日志与监控增强 | 工程化 | 1天 |
| P3 | P3-4 | 代码与数据清理（死代码、README、残留数据） | 工程化 | 0.5天 |

---

## 2. 诊断结论（已确认根因）

### 2.1 文档入库失败 — 根因：BGE 模型缓存损坏

**现象**：数据库中 3 条文档全部 `status=failed`，错误均为 `Expecting value: line 1 column 1 (char 0)`。

**复现**（临时目录完整跑通 解析→分块→嵌入→入库 四步）：

```
PARSER OK, chars = 1800
CHUNKER OK, chunks = 5
EMBEDDING FAILED:
  File "app/rag/embeddings.py", line 35, in get_embedding_model
    _embedding_model = SentenceTransformer(model_name)
  File ".../sentence_transformers/base/model.py", line 1319, in _get_model_type
    config = json.load(fIn)
  json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)
```

**根因证据**（检查 `C:\Users\x\.cache\huggingface\hub\models--BAAI--bge-small-zh-v1.5`）：

| 文件 | 大小 | 状态 |
| --- | --- | --- |
| snapshots/.../config_sentence_transformers.json | 0 字节 | 损坏 |
| snapshots/.../modules.json | 0 字节 | 损坏 |
| blobs/tmp_99225143-... / tmp_d57b6fa9-... | 0 字节 | 中断下载残留 |
| 权重文件（model.safetensors / pytorch_model.bin） | 不存在 | 从未完整下载 |

**结论**：模型首次下载时中断，HF 缓存损坏且不完整，`SentenceTransformer` 读取空 `modules.json` 时抛出 JSON 解析异常。所有真实文档上传都会在此环节失败。

**为什么此前测试未发现**：

- 向量存储测试使用随机向量（刻意跳过 BGE 加载）；
- 上传 API 测试只断言"上传成功 + status=uploaded"，后台入库任务的失败被吞进 `status=failed`，未纳入断言。

**修复与验证**见 P0-1。

### 2.2 其他已确认问题

完整问题清单详见《项目文档_Enterprise_AI_RAG.md》第 14 节，本方案只重申与实施相关的事实：

| 问题 | 证据 |
| --- | --- |
| requirements.txt 缺少 python-multipart（文件上传/表单登录依赖）、pytest、httpx | 当前环境已装但未声明，全新环境会缺失 |
| Alembic 仅有 2 个迁移，chat/evaluation 表依赖 create_all | alembic/versions 下只有 2 个版本 |
| 前端定义了批量删除接口但后端无此端点 | api.js 的 docs.batchDelete；manage.js 用逐条删除兜底 |
| 用户管理接口（列表/更新/删除）无认证与越权校验 | app/api/users.py CRUD 未加 Depends(get_current_user) |
| CORS `allow_origins=["*"]` + `allow_credentials=True` | main.py |
| 磁盘上传目录为空但 DB 有 3 条文档记录（孤儿记录） | data/uploads 为空；documents 表 3 行 |
| ChromaDB 目录有 2 个孤儿 HNSW 索引目录（无对应 collection） | data/chroma_db/13efacb3...、201ac024... |
| 代码小问题：parser 导入 markdown 未使用、README 过时、__pycache__ 被 Git 跟踪 | 代码审查 |

---

## 3. P0 — 阻断性问题修复

### 3.1 P0-1 修复嵌入模型加载（主链路）

**现状**：`app/rag/embeddings.py` 在首次调用时懒加载 BGE 模型，遇到损坏/缺失缓存时直接抛底层 JSON 异常，用户侧无任何提示。

**实施步骤**：

1. **清理损坏缓存**（Windows）：

   ```powershell
   Remove-Item -LiteralPath "C:\Users\x\.cache\huggingface\hub\models--BAAI--bge-small-zh-v1.5" -Recurse -Force
   ```

2. **重新下载模型**（需要外网，约 130MB）：

   ```powershell
   python -c "from huggingface_hub import snapshot_download; print(snapshot_download('BAAI/bge-small-zh-v1.5'))"
   ```

   或在首次调用 `SentenceTransformer('BAAI/bge-small-zh-v1.5')` 时自动下载（保持网络畅通即可）。

3. **验证**：

   ```powershell
   python -c "from app.rag.embeddings import embed_texts; print(len(embed_texts(['测试']))[0])"
   ```

   预期输出 `512`，不再抛 JSON 异常。

4. **代码加固**（建议一并实施，防止复发）：

   - 在 `app/rag/embeddings.py` 的 `get_embedding_model()` 中捕获下载/加载异常，抛出带中文说明的 `RuntimeError("嵌入模型加载失败，请检查网络或重新下载 BAAI/bge-small-zh-v1.5")`；
   - 增加启动预加载：在 `main.py` 用 FastAPI lifespan 事件加载模型，避免首个请求长时间阻塞（模型加载约 10~15s）；
   - 健康检查增强：`GET /api/v1/` 返回 `embedding_model_ready: true/false`（只读探测 `_embedding_model is not None`，不主动触发加载）。

**验收标准**：

- 全新上传一个 TXT 文件，文档状态最终变为 `completed` 且 `chunk_count > 0`；
- 未联网环境启动时，健康检查能明确返回模型未就绪，而不是请求时崩溃。

### 3.2 P0-2 补齐依赖声明（requirements.txt）

**变更文件**：`requirements.txt`

```text
# 文件上传 / 表单解析（必需）
python-multipart

# 测试依赖
pytest
httpx
```

建议同时为关键依赖固定主版本（如 `chromadb>=1.0,<2.0`），避免未来大版本升级再次引入兼容问题。

**验收标准**：全新虚拟环境 `pip install -r requirements.txt` 后，`uvicorn main:app` 可正常启动，`/docs` 可访问，文件上传与表单登录可用。

### 3.3 P0-3 数据一致性修复

**现状**：

- `data/uploads` 为空，但 `documents` 表有 3 条 `failed` 记录（文件已丢失，属孤儿记录）；
- `data/chroma_db` 有 2 个孤立 HNSW 索引目录（无对应 collection）。

**实施步骤**：

1. 编写一次性维护脚本（如 `scripts/cleanup_orphans.py`，不提交运行数据）：
   - 删除 `status=failed` 且磁盘文件不存在的文档记录（先备份数据库）；
   - 清理 ChromaDB 中无 collection 对应的孤儿索引目录；
   - 可选：清空测试遗留用户（如 id=1 明文密码用户、`test_*` 前缀用户）。
2. 执行前备份 `enterprise_ai.db` 与 `data/chroma_db`。

> 注意：删除数据为破坏性操作，执行前必须备份，并确认清理范围仅限测试遗留数据。

**验收标准**：孤儿记录清零；`GET /api/v1/knowledge-bases` 返回的 document_count 与磁盘/向量库一致。

---

## 4. P1 — 架构与安全修复

### 4.1 P1-1 Alembic 迁移补齐 chat / evaluation 表

**现状**：`alembic/versions` 只有 2 个迁移（users、knowledge_bases/documents）；`chat_sessions`、`chat_messages`、`evaluation_*` 由 `create_db.py` 的 `create_all` 创建。全新环境仅 `alembic upgrade head` 会缺表。

**推荐做法（基线迁移）**：

1. 在 `alembic/env.py` 的 `target_metadata` 已含全部模型的前提下，用 `alembic revision --autogenerate -m "add chat and evaluation tables"` 生成迁移；
2. 对**已有开发库**：先检查目标表是否已存在，将生成的 `create_table` 迁移改写为"存在则跳过"（用 `op.get_bind().inspector().has_table()` 判断），或直接 `alembic stamp head` 后手动对齐；
3. 对**全新环境**：`alembic upgrade head` 后 8 张表齐全，不再需要 `create_db.py`。

**备选**：保留 `create_db.py` 并在启动时执行 `create_all`（幂等），但会弱化迁移管理，不推荐长期使用。

**验收标准**：

- 新库：`alembic upgrade head` → 8 张业务表全部存在；
- 旧库：迁移后不报"表已存在"错误，数据不丢失；
- `create_db.py` 可保留为兼容入口，但文档中明确推荐走 Alembic。

### 4.2 P1-2 实现文档批量删除端点

**现状**：前端 `api.js` 已封装 `docs.batchDelete`（POST `/knowledge-bases/{kb_id}/documents/batch-delete`），后端缺失；`manage.js` 目前逐条删除兜底。

**后端变更**（`app/api/documents.py`）：

```text
POST /api/v1/knowledge-bases/{kb_id}/documents/batch-delete
Body: {"ids": [1, 2, 3]}
Response: {"deleted": 3, "failed": 0, "failed_ids": []}
```

- 复用现有单条删除逻辑（删磁盘文件 → 删向量 → 删 DB 记录）；
- 单事务内逐条处理，失败的 ID 收集返回，不回滚已成功项（与前端逐条删除行为一致）；
- 需要新增 `DocumentBatchDelete` schema（`app/schemas/document.py`）。

**前端变更**（`static/js/manage.js`）：`_batchDelete()` 改为优先调用 `docs.batchDelete`，失败回退逐条删除。

**验收标准**：pytest 新增用例覆盖：正常批量删除、空列表 422、含不存在 ID 的部分成功、越权知识库 404。

### 4.3 P1-3 安全加固

**4.3.1 用户管理接口权限保护**（`app/api/users.py`）

- `GET /users`、`GET /users/{id}`、`PUT /users/{id}`、`DELETE /users/{id}` 改为需要登录；
- 更新/删除仅允许本人（`current_user.id == id`），或引入 admin 角色字段（本阶段建议先做本人校验）；
- 保留 `POST /users`（注册）与 `POST /users/login` 公开。

**4.3.2 CORS 收紧**（`main.py`）

- 新增配置项 `CORS_ORIGINS`（逗号分隔，默认空 = 同源）；
- 生产环境 `allow_origins` 使用白名单；`allow_credentials=True` 时禁止 `*`。

**4.3.3 SECRET_KEY 启动校验**（`app/core/config.py`）

- 当 `DEBUG=False` 且 `SECRET_KEY` 为默认值/长度 < 32 时，启动直接抛错，防止误用弱密钥。

**4.3.4 登录防爆破（可选）**

- 对 `/users/login` 增加简单限流（如按 IP+用户名 5 次/分钟），或引入 slowapi；本阶段可先记录日志。

**验收标准**：未登录访问用户管理接口返回 401；用户 B 不能修改用户 A；生产模式弱密钥启动失败。

### 4.4 P1-4 错误处理与状态一致性

**4.4.1 入库失败原因友好化**（`app/rag/ingestion.py` / `embeddings.py`）

- 对已知错误（模型未就绪、文件缺失）给出可读的中文错误信息存入 `error_message`，而不是底层 JSON 异常；
- 上传响应与前端文档表格展示 `failed` 原因时直接可见。

**4.4.2 失败重试机制**

- `documents` 表增加重试入口：`POST /knowledge-bases/{kb_id}/documents/{doc_id}/retry`（校验失败状态后重新触发 `process_document`）；
- 或前端在文档表格"失败"状态行提供"重试"按钮。

**4.4.3 上传后状态轮询**（`static/js/manage.js`）

- 上传成功后，前端按 2s 间隔轮询文档状态（uploaded → processing → completed/failed），表格实时更新；
- 与评测页任务轮询复用同一模式。

**4.4.4 文件缺失兜底**

- `process_document` 已检查文件存在并写失败状态，保持；补充 P0-3 的孤儿清理避免死记录。

**验收标准**：上传→入库→失败/成功全流程状态在 UI 可见；失败文档可一键重试；错误信息为可读中文。

---

## 5. P2 — 功能完善（增强）

### 5.1 P2-1 检索质量增强

参考项目调研结论（Phase 3+4 / Phase 6 方案文档）中的共性最佳实践，建议按以下优先级实施：

| 子项 | 内容 | 说明 |
| --- | --- | --- |
| 1 | 混合检索（BM25 + 向量） | 向量检索（ChromaDB）+ 关键词检索（SQLite FTS5 或 rank_bm25），加权融合；可缓解向量召回漏检 |
| 2 | 引用溯源 | 在回答中标注来源（原文件名 + chunk_index），前端展示"📎 来源"；需在向量检索结果中带回 doc_id，并关联查询文档表 |
| 3 | 检索参数配置化 | `top_k`、相似度阈值、融合权重放入 `app/core/config.py` 或按知识库字段配置 |
| 4 | Reranker（可选） | 引入 `BAAI/bge-reranker-base` 对 top_k=20 初筛结果重排到 5；注意模型体积与部署成本 |
| 5 | 查询改写（可选） | HyDE / 问题扩展，属于高阶项，可放到二期 |

**涉及文件**：`app/rag/vector_store.py`（检索接口扩展）、`app/api/chat.py`（上下文构建）、`app/services/evaluation_service.py`（评测检索同步复用）。

### 5.2 P2-2 文档处理增强

| 子项 | 内容 | 说明 |
| --- | --- | --- |
| 1 | 分块参数可配置 | `KnowledgeBase` 增加 chunk_size / chunk_overlap / top_k 字段，入库时从知识库读取；默认沿用 500/80 |
| 2 | 入库队列控制 | 多文件并发上传时避免重复加载模型/打满 CPU；可用简单信号量或后台队列（当前 BackgroundTasks 无并发限制） |
| 3 | 重复文件检测 | 按文件哈希（sha256）判断重复上传，提示"已存在"或允许覆盖 |
| 4 | 格式扩展（可选） | 支持 xlsx / csv / HTML / 图片 OCR（PaddleOCR，参考 ModelX RAG），属二期 |
| 5 | 解析质量 | DOCX 表格、PDF 扫描件（无文本层）场景提示"无法提取文本"并给出友好失败信息 |

### 5.3 P2-3 对话体验增强

- **中断保留**：前端点击"停止"（AbortController）后，后端 `_stream_chat` 收到断开时应把已生成内容保存为 assistant 消息（当前仅在正常完成时保存）；同时前端已展示的部分保留。
- **来源展示**：回答流结束后，附上检索到的来源（文件名 + 片段），与 P2-1 引用溯源联动。
- **会话体验**：会话自动命名已有（前 30 字）；建议增加"清空会话"与"导出会话"。
- **历史裁剪**：当前固定取最近 20 条消息，可改为按 token 估算动态裁剪。

### 5.4 P2-4 评测系统增强

在现有 5 项 RAGAS 指标基础上补充：

| 子项 | 内容 | 说明 |
| --- | --- | --- |
| 1 | 性能指标 | 首 token 延迟、每问耗时、LLM 调用次数；`duration_seconds` 已有，细化到题目级 |
| 2 | 检索指标 | Recall@k、MRR、Hit@k（无需 LLM，纯离线可算） |
| 3 | 报告导出 | `GET /eval/tasks/{task_id}/report/export` 返回 JSON / CSV 下载 |
| 4 | 并发控制 | 评测任务串行化或限量并发，避免与聊天抢 LLM 配额 |
| 5 | 数据去重 | AI 生成数据集去重（按问题哈希） |

---

## 6. P3 — 工程化

### 6.1 P3-1 CI（GitHub Actions）

```yaml
# .github/workflows/ci.yml 要点
# - 触发：push / pull_request（main）
# - 步骤：checkout → setup-python 3.12 → pip install -r requirements.txt
#   → pip install pytest httpx → pytest -q
# - 环境变量：不注入 LLM_API_KEY，评测相关用例自动 skip（现有逻辑已支持）
# - 缓存：HF 模型缓存（actions/cache，key: bge-small-zh-v1.5），避免每次下载
```

### 6.2 P3-2 Docker 部署（Phase 7）

建议 `docker-compose` 编排：

```text
services:
  app:      构建 Dockerfile（python:3.12-slim + requirements + uvicorn main:app）
            volumes: ./data:/app/data（含 chroma_db、uploads）
            env_file: .env
            healthcheck: curl /api/v1/ → 200
```

要点：

- 嵌入模型缓存目录作为卷挂载，首次启动自动下载（构建阶段预下载更好，需网络）；
- `data/`（SQLite + ChromaDB）持久化到卷，容器重建不丢数据；
- 生产环境 `DEBUG=False`、`CORS_ORIGINS` 白名单、`SECRET_KEY` 由环境注入。

### 6.3 P3-3 日志与监控

- 结构化日志：为请求增加 request_id，统一输出 JSON 日志（可选 `structlog`/`logging` 配置）；
- 关键指标：入库成功率/耗时、问答首 token 延迟、评测分数随时间趋势（已有 dashboard trend）；
- 可选：接入 Opik / 自建 trace，记录"问题 → 检索上下文 → 答案 → 分数"链路（参考 Phase 6 调研）。

### 6.4 P3-4 代码与数据清理

| 项 | 操作 |
| --- | --- |
| parser.py 死代码 | 移除未使用的 `import markdown`（或真正实现 MD → HTML 提取） |
| README.md | 重写为最新项目说明（可直接引用两份新文档） |
| test_create.py | 删除或移入 tests/ 并改写为可断言的用例 |
| 根目录测试残留 | 清理 test_phase5.db / test_phase6.db（已被 .gitignore 忽略，确认未跟踪） |
| Git 跟踪的 __pycache__ | `git rm -r --cached __pycache__` 后提交（.gitignore 已覆盖） |
| 孤儿 Chroma 索引目录 | 随 P0-3 清理脚本一并处理 |
| 提交历史 | 将 Phase 1b~6 的工作整理为若干有意义的提交（建议至少拆分为：配置与认证、多知识库、文档管道、RAG 问答、前端、评测） |

---

## 7. 分阶段实施计划

### 批次 A：P0（当天完成，1~2 小时）— 打通主链路

1. P0-1：清理并重下载 BGE 模型，验证嵌入可用；
2. P0-2：补齐 requirements.txt；
3. P0-3：备份后清理孤儿数据；
4. 端到端验证：注册 → 建库 → 上传 TXT → 等待 completed → 提问 → SSE 收到回答。

**退出条件**：全链路可用，3 条失败文档问题不再复现。

### 批次 B：P1（1~2 天）— 架构与安全

1. P1-1：Alembic 基线迁移 + 新库/旧库双验证；
2. P1-2：批量删除端点 + 测试；
3. P1-3：用户接口权限、CORS、密钥校验；
4. P1-4：错误友好化、重试接口、前端状态轮询。

**退出条件**：`pytest` 全部通过（含新增用例）；安全加固项逐一验证。

### 批次 C：P2（1 周，按价值排序）— 核心体验增强

顺序建议：P2-1（引用溯源 → 检索参数配置 → 混合检索）→ P2-2（分块参数、队列）→ P2-3（中断保存）→ P2-4（性能/检索指标、导出）。

**退出条件**：每个子项有独立验收用例；评测报告可导出；问答回答附带来源。

### 批次 D：P3（持续）— 工程化

CI 先行（改动频繁期收益最大），Docker 在功能稳定后实施，日志/监控随部署上线。

---

## 8. 风险与依赖

| 风险/依赖 | 说明 | 应对 |
| --- | --- | --- |
| 模型下载需要外网 | 当前沙箱环境网络受限；用户环境需保持网络或预置模型卷 | 下载动作需确认网络可用；Docker 构建期预下载并缓存 |
| ChromaDB 1.5.9 与旧索引目录兼容 | 已确认孤儿目录无对应 collection | P0-3 清理；升级/降级版本前先备份 chroma_db |
| sentence-transformers 5.x 行为变化 | 高版本对缓存/下载流程更严格 | 固定版本号；加载异常统一捕获并给出中文提示 |
| 数据清理不可逆 | 删除孤儿记录/索引 | 先备份（复制 enterprise_ai.db 与 data/chroma_db） |
| 安全改动影响现有前端 | 用户接口加认证后，前端若直接调用需同步 | 先改后端 + 跑前端联调用例（tests 覆盖前端加载） |
| 生产密钥与配置 | 弱 SECRET_KEY、CORS 白名单 | P1-3 启动校验 + .env 强制覆盖 |

---

## 9. 附：方案落地后的验证清单

```text
□ 全新环境：pip install -r requirements.txt → alembic upgrade head → uvicorn 启动成功
□ 注册/登录（JSON 与 Swagger 表单两种方式）均可用
□ 上传 PDF / DOCX / MD / TXT 各 1 个，状态最终 completed，chunk_count > 0
□ 知识库问答：SSE 流式输出，回答基于检索内容，历史会话可续聊
□ 评测：手动数据集 + AI 数据集各跑 1 次，报告含 5 项指标与解读
□ 安全：未登录访问管理接口 401；跨用户访问 404；生产模式弱密钥启动失败
□ pytest 全绿（无 LLM_API_KEY 时评测执行用例跳过）
□ Git：工作区清理完毕，提交历史按阶段拆分
```

---

## 10. 批次 A 执行记录（2026-08-02）

### ✅ P0-1 嵌入模型修复（完成）

- 删除损坏的 HF 缓存（models--BAAI--bge-small-zh-v1.5，0 字节 config/modules 文件）；
- 重新下载并验证：embed_texts / embed_query 均返回 512 维向量；
- 代码加固：app/rag/embeddings.py 增加加载异常容错（中文友好报错）、is_embedding_model_ready()、preload_embedding_model()；main.py 增加 lifespan 启动预加载；app/api/health.py 返回 embedding_model_ready 字段。

### ✅ P0-2 依赖声明（完成）

requirements.txt 补充 python-multipart（必需）、pytest、httpx（测试）。

### ✅ P0-3 数据一致性（完成）

- 备份：data/backups/20260802_before_cleanup/（含 enterprise_ai.db 与 chroma_db 完整副本）；
- 清理：删除 3 条文件已丢失的失败文档记录（id 1/2/3）；移除 2 个孤儿 Chroma 索引目录；
- 清理后 documents 表与 ChromaDB 均为空，与磁盘一致。

### ✅ 端到端验证（完成）

隔离环境完整跑通：注册 → 登录 → 建库 → 上传中文 TXT → 后台入库 completed（8 个分块）→ 向量检索命中 3 条 → DeepSeek SSE 流式回答（根据参考资料给出企业远程办公政策），无 error 事件。

### ✅ 回归测试

- tests/test_phase5.py 单独运行：18 passed（修复过时断言：app.js 前端重构后不再包含 sendMessage，改为断言 initAuth）；
- tests/test_phase6.py 单独运行：17 passed + 2 skipped（跳过项为无 LLM_API_KEY 环境变量时的评测执行用例）；
- 发现预先存在的测试隔离问题：test_phase5.py 与 test_phase6.py 在同一 pytest 进程中会互相覆盖 app.dependency_overrides[get_db]（后导入者生效），导致先运行的文件出现 no such table: users；单独运行均正常。建议 P1 阶段通过 conftest/fixture 统一管理 override 修复。

### ⚠️ 执行备注

- 执行期间 Windows 沙箱故障（apply deny-read ACLs），命令以非沙箱模式运行；apply_patch 不可用期间，两处代码修改（test_phase5.py 断言、embeddings.py 弃用方法）使用 PowerShell 精确替换完成（UTF-8 无 BOM）并已核对；
- 遗留待办：测试文件合并运行的 get_db override 冲突、README 更新、Git 提交整理（属批次 B/C）。

---

## 11. 批次 B 执行记录（2026-08-03）

### ✅ P1-1 Alembic 迁移补齐 chat / evaluation 表（完成）

- 新增迁移 `alembic/versions/c3d9a1f2e4b7_add_chat_and_evaluation_tables.py`；
- 迁移内使用 `has_table` 判断，兼容"旧库已由 create_all 建表"（跳过）与"新库全新建表"两种场景；
- 验证：现有 `enterprise_ai.db` 执行 `alembic upgrade head` 成功（版本 → c3d9a1f2e4b7，8 张业务表齐全、无重复建表报错）；全新库三步迁移全部执行，8 张表创建成功。

### ✅ P1-2 文档批量删除端点（完成）

- 新增 `POST /api/v1/knowledge-bases/{kb_id}/documents/batch-delete`（body: `{"ids": [...]}`），返回 `{"deleted", "failed", "failed_ids"}`；
- 抽取 `_delete_document` 辅助函数，单删/批删复用同一套逻辑（磁盘文件 + 向量数据 + DB 记录）；
- 前端 `manage.js` 批量删除改为优先调用 `docs.batchDelete`，失败回退逐条删除；
- 新增 `tests/test_batch_delete.py`（5 个批量删除用例 + 3 个重试用例）。

### ✅ P1-3 安全加固（完成）

- 用户管理接口（列表/详情/更新/删除）全部要求登录；更新/删除仅限本人（越权返回 403）；
- 新增配置项 `CORS_ORIGINS`（逗号分隔白名单）；未配置时默认放行全部来源但不允许携带凭证；
- 生产模式（`DEBUG=False`）下弱 `SECRET_KEY`（默认值或长度 < 32）启动直接报错；
- 验证：未登录访问 `/users` 返回 401；修改/删除他人返回 403；修改自己返回 200；弱密钥启动被拦截。

### ✅ P1-4 错误处理与状态一致性（完成）

- 新增 `POST /knowledge-bases/{kb_id}/documents/{doc_id}/retry` 重试失败入库任务（仅 `failed` 状态可重试，重置为 `uploaded` 并重新触发后台处理）；
- `chat.py` 的 `_stream_chat` 改为复用请求级 db 会话（不再直接 `SessionLocal()`），修复测试隔离问题与真实库污染（测试后真实库 chat_messages 保持 1 条）；
- 前端上传后自动轮询文档处理状态（最长 90 秒、2 秒间隔），表格实时更新；
- 嵌入模型加载失败已输出中文友好错误（批次 A 完成，随重试接口可直接看到原因）。

### ✅ 测试隔离修复

- 新增 `tests/conftest.py`：每个用例执行前把 `get_db` override 重新绑定到当前测试模块自己的 override；
- 验证：`test_phase5.py` + `test_phase6.py` + `test_batch_delete.py` 三文件同一 pytest 进程运行 **43 passed + 2 skipped**（此前 phase5 与 phase6 同跑必现 `no such table: users`）。

### ⚠️ 遗留事项

- `GET /users` 列表接口仍允许任意登录用户查看全部用户（本期仅要求登录，更严格隔离建议后续引入角色/管理端）；
- 登录限流（可选增强）未实施；
- `test_phase34.py` 仍使用真实 `enterprise_ai.db` 产生测试数据（预先存在，建议后续改为独立测试库）；
- README 重写与 Git 提交整理（批次 C/D 范围）。

---

## 12. 批次 C 执行记录（2026-08-03）

### ✅ P2-1 检索质量增强（部分完成）

- **混合检索**：`app/rag/vector_store.py` 新增 `hybrid_search`（向量 + BM25 加权融合，中文场景使用汉字二元组 + 英文单词分词），权重由 `RAG_BM25_WEIGHT` 配置（0 = 纯向量）；`rank_bm25` 未安装时自动回退纯向量检索；
- **引用溯源**：聊天 SSE 新增 `sources` 事件（doc_id / filename / chunk_index），前端聊天界面在回答下方渲染"📎 来源"标签（chat.js + chat.css）；
- **检索参数配置化**：新增 `RAG_TOP_K`、`CHUNK_SIZE`、`CHUNK_OVERLAP`、`RAG_BM25_WEIGHT` 配置项，已接入聊天、评测检索与入库管道（.env.example 同步更新）；
- 二期未实施：reranker 重排、HyDE 查询改写。

### ✅ P2-2 文档处理增强（部分完成）

- **入库并发控制**：`process_document` 增加信号量（最多 2 个并发），避免多文件同时加载模型/打满 CPU；
- **分块参数可配置**（配置级）：`CHUNK_SIZE` / `CHUNK_OVERLAP` 接入入库管道；
- 二期未实施：按知识库维度配置分块参数、重复文件哈希检测、格式扩展（xlsx/csv/OCR）。

### ✅ P2-3 对话体验增强（部分完成）

- **中断保留**：客户端停止生成时（GeneratorExit/CancelledError），已生成内容保存为 assistant 消息；
- **来源展示**：随 SSE 流返回并渲染（端到端验证：8 分块入库 → 问答流返回 5 个来源 → done 事件）；
- 二期未实施：清空/导出会话、按 token 动态裁剪历史。

### ✅ P2-4 评测系统增强（部分完成）

- **报告导出**：`GET /eval/tasks/{task_id}/report/export?fmt=json|csv`（含聚合指标 + 逐题明细）；
- **AI 数据集去重**：`dedupe_items` 按问题文本去重（忽略大小写/空白）并截断；
- 二期未实施：首 token 延迟等性能指标、Recall@k/MRR、任务并发控制。

### ✅ 测试隔离加固（重要）

- 发现并修复 `test_phase34.py` 使用真实数据库/向量库/上传目录的问题：改为显式独立测试库（override）+ 将 `settings` 的 UPLOAD_DIR / CHROMA_PERSIST_DIR 指向临时目录 + 重置全局 Chroma 客户端；`conftest.py` 改为延迟导入 main，避免 settings 过早绑定真实路径；
- 全套测试 **72 passed + 2 skipped**；运行后真实库（22 用户 / 5 库 / 0 文档）、真实向量库（0 集合）、上传目录（空）均无新增数据。

### ⚠️ 遗留事项

- 混合检索 BM25 索引按调用构建（小知识库适用，大库建议引入增量索引）；
- `test_p2` / `test_batch_delete` 的 Chroma 临时路径依赖"首个导入 main 的测试模块"设置的环境变量（当前均指向临时目录，安全但共享）；
- 按知识库配置分块参数、reranker、HyDE、性能指标等二期项；
- README 重写与 Git 提交整理（批次 D 范围）。

---

## 13. 已知问题与风险修复记录（2026-08-03）

针对第 14 节（项目文档）与各批次"遗留事项"中列出的已知问题，本轮集中修复如下：

| 原问题 | 修复内容 | 验证 |
| --- | --- | --- |
| 任意登录用户可查看全部用户（GET /users 泄露） | `GET /users` 仅返回本人；`GET /users/{id}`、`PUT`、`DELETE` 仅限本人（越权 403） | test_security 5 个用例 |
| 登录无防爆破 | 登录失败限流：同一 IP+用户名 5 次/分钟（内存实现），成功后清零；超过返回 429 | test_security 2 个用例 |
| 前端依赖外网 CDN（highlight.js / marked） | 静态资源本地化到 `static/vendor/`，index.html 改为本地引用 | 页面无 CDN 引用（正则校验） |
| parser.py 死代码（markdown / io / Path 未使用） | 移除未使用的 import | 全套测试通过 |
| 测试残留脚本 test_create.py | 删除 | 已移除 |
| README 过时（停留在 Phase 0） | 重写：项目简介、快速开始、测试、三份文档链接、目录结构 | 已更新 |
| `__pycache__` 被 Git 跟踪 | `git rm -r --cached __pycache__` 取消跟踪（.gitignore 已覆盖） | git status 显示 D |
| 测试的 Chroma 临时路径依赖"首个导入 main 的模块" | conftest 顶部 `setdefault` 临时 CHROMA/UPLOAD 目录兜底 | 全套测试无真实数据污染 |

**测试结果**：全套 **79 passed + 2 skipped**（新增 test_security.py 7 个用例）；运行后真实数据库（22 用户 / 5 库 / 0 文档）、真实向量库（0 集合）、上传目录（空）均无新增数据。

### 仍保留的风险（需用户确认或属二期）

- 开发期测试账号（22 个用户）保留未清理——删除用户数据不可逆，需用户确认后处理；
- 按知识库配置分块参数、reranker、HyDE、性能指标等二期项；
- Docker 部署与 CI 属于批次 D。

---

## 14. 批次 D 执行记录（2026-08-03）

### ✅ Docker 部署

- 新增 `Dockerfile`：python:3.12-slim，先装依赖（利用缓存层）再拷代码；启动命令自动执行 `alembic upgrade head` 后启动 uvicorn；
- 新增 `docker-compose.yml`：端口 8000 映射、`./data` 绑定卷（SQLite/上传文档/向量库持久化）、`model_cache` 命名卷（嵌入模型只下载一次）、健康检查（探测 `/api/v1/`）、`restart: unless-stopped`；
- 新增 `.dockerignore`（排除 .env、data、*.db、.venv、tests 等）；
- `docker compose config` 校验通过；
- ✅ 镜像构建与运行验证完成（2026-08-03）：修复 Windows 虚拟化相关环境问题（启用虚拟机平台 + 安装 WSL2 内核）后，`enterprise-ai-rag:latest` 构建成功；一次性容器在 8001 端口验证通过——健康检查 `embedding_model_ready=true`（容器内自动完成模型下载）、SPA 与 API 文档均 200、容器内注册接口 200（自动迁移与 SQLite 正常）。验证容器已清理，本机 8000 端口服务不受影响。

### ✅ CI

- 新增 `.github/workflows/ci.yml`：push/PR 到 main 时自动安装依赖（含 pytest/httpx）、缓存嵌入模型、运行全部测试；无 LLM_API_KEY 时评测执行用例自动跳过。

### ✅ 数据备份

- 新增 `scripts/backup_data.py`：一键备份 `enterprise_ai.db` + `data/uploads` + `data/chroma_db` 到时间戳目录（实测通过），用于迁移机器/容灾。

### ✅ README 与文档

- README 新增 Docker 部署、CI、数据备份章节；三份项目文档同步更新。

### ✅ Git 提交历史整理

将此前堆积的工作区改动整理为 6 个逻辑提交（工作区已干净）：

1. `feat: 项目基础框架（配置/数据库/JWT认证/用户API）`
2. `feat: 多知识库与文档管理（上传/列表/批量删除/重试）`
3. `feat: RAG 管道（文档解析/中文分块/BGE嵌入/ChromaDB/混合检索/入库）`
4. `feat: RAG 问答（SSE 流式/会话管理/引用来源）与前端 SPA`
5. `feat: RAG 质量评测系统（5项指标/AI数据集/报告导出）与测试隔离`
6. `docs: 工程化（Docker/CI/备份脚本）与项目文档`

### ⚠️ 遗留

- 推送远程仓库（当前仅本地提交，`git push` 待用户确认）；
- 正式部署：在目标机器执行 `docker compose up -d --build`（首次启动自动下载模型）。
