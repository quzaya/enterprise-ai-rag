# Enterprise AI RAG — 项目详细文档

> 生成时间：2026-08-02
> 说明：本文档基于对 `G:\enterprise-ai-rag` 仓库全部源码、测试、数据库与历史记录的分析整理而成，描述项目当前（截至 2026-08-02）的真实状态。

---

## 1. 项目概览

Enterprise AI RAG 是一个**企业级检索增强生成（RAG）知识库系统**，基于 FastAPI 构建，包含完整的"文档管理 → 向量化入库 → 语义检索 → LLM 流式问答 → 质量评测"闭环。

核心能力：

- **文档管理**：支持上传 PDF / Word / Markdown / TXT，自动解析、中文智能分块、向量化入库（ChromaDB）
- **RAG 问答**：基于检索上下文生成回答，SSE 流式输出，支持多会话、多轮历史
- **质量评测**：内置 LLM-as-Judge 评测引擎，5 项核心指标（忠实度、相关性、上下文精度/召回、答案正确性）自动评估，支持 AI 生成测试数据集
- **企业级基础**：JWT 认证、bcrypt 密码哈希、用户级数据隔离、分层架构、REST API 版本化管理（`/api/v1`）
- **前端**：原生 HTML/CSS/JS 单页应用（SPA），4 个页面（登录/注册、聊天、知识库管理、评测仪表盘），支持暗色主题与移动端适配

## 2. 技术栈

| 类别 | 技术 | 说明 |
| --- | --- | --- |
| Web 框架 | FastAPI + Uvicorn | 异步 API 服务，自动 OpenAPI 文档（`/docs`） |
| 数据校验 | Pydantic v2 + pydantic-settings | 请求/响应模型与配置管理 |
| 数据库 | SQLAlchemy 2.x + SQLite | 默认 SQLite（`enterprise_ai.db`），URL 可切换 MySQL/PostgreSQL |
| 迁移 | Alembic | 已有 2 个迁移版本（users、knowledge_bases/documents） |
| 认证 | bcrypt + python-jose | bcrypt 密码哈希，JWT (HS256)，默认 60 分钟过期 |
| 文档解析 | pypdf、python-docx、markdown | PDF / Word / Markdown / TXT 文本提取 |
| 中文分块 | langchain-text-splitters | `RecursiveCharacterTextSplitter`，中文标点优先，chunk=500、overlap=80 |
| 嵌入模型 | sentence-transformers | `BAAI/bge-small-zh-v1.5`，512 维向量，归一化，CPU 可运行（约 130MB） |
| 向量数据库 | ChromaDB（PersistentClient） | 本地持久化于 `data/chroma_db`，每个知识库独立 Collection |
| LLM | OpenAI SDK + DeepSeek | 默认 `https://api.deepseek.com/v1`，模型 `deepseek-chat`；评测时 temperature=0 |
| 前端 | 原生 HTML/CSS/JS SPA | 自定义路由、主题切换、highlight.js 代码高亮、SSE 逐字渲染 |
| 测试 | pytest + httpx（TestClient） | 三个测试文件共 50+ 用例 |

## 3. 项目阶段与开发历史

项目按 8 个 Phase 分阶段推进，当前完成 Phase 0～6（约 95%），Phase 7（Docker 部署）尚未实施。

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| Phase 0 | FastAPI + SQLAlchemy + Alembic 基础框架 | ✅ 完成（3 个 Git 提交） |
| Phase 1a | 用户认证（bcrypt + JWT + 登录 + /users/me） | ✅ 完成 |
| Phase 1b | 配置管理（pydantic-settings + .env）+ 项目重构（/api/v1 前缀、CORS） | ✅ 完成 |
| Phase 2 | 多知识库模型（KnowledgeBase + Document，12 个 API，数据隔离、级联删除） | ✅ 完成 |
| Phase 3+4 | 文档解析管道 + 向量嵌入 + ChromaDB 入库 | ✅ 完成 |
| Phase 5 | RAG 问答系统（SSE 流式）+ 前端 SPA | ✅ 完成 |
| Phase 5+ | 前端美化（双主题、响应式、组件化重构） | ✅ 完成 |
| Phase 6 | RAG 质量评测系统（5 项指标 + 数据集 + 仪表盘） | ✅ 完成 |
| Phase 7 | Docker 部署上线 | 🔜 待实施 |

Git 现状：`main` 分支仅 3 个提交（初始框架 + 修复 + README），Phase 1b 之后的所有代码均为**未提交的工作区改动**。开发过程中的调研与阶段方案沉淀在项目根目录的 HTML 文档中（详见第 12 节）。

## 4. 系统架构

### 4.1 分层架构

```
┌────────────────────────────────────────────────────────────┐
│ 前端 SPA（static/）— 登录 | 聊天 | 知识库管理 | 评测仪表盘   │
└──────────────────────────────┬─────────────────────────────┘
                               │ HTTP / JSON / SSE
┌──────────────────────────────▼─────────────────────────────┐
│ API 路由层（app/api/）— 端点定义、参数校验、认证依赖注入     │
├────────────────────────────────────────────────────────────┤
│ Schema 校验层（app/schemas/）— Pydantic 请求/响应模型        │
├────────────────────────────────────────────────────────────┤
│ 业务服务层（app/services/）— 业务逻辑编排、DB 操作封装       │
├────────────────────────────────────────────────────────────┤
│ 数据模型层（app/models/）— SQLAlchemy ORM（8 张业务表）      │
├────────────────────────────────────────────────────────────┤
│ 核心层（app/core/）— 配置 / 数据库连接 / 安全认证             │
└──────────────────────────────┬─────────────────────────────┘
                               │
        ┌──────────────────────┼──────────────────────┐
        ▼                      ▼                      ▼
   SQLite（业务数据）    ChromaDB（向量数据）    DeepSeek（LLM）
```

### 4.2 RAG 数据流

```
上传文档（PDF/DOCX/MD/TXT）
  → 保存到 data/uploads（UUID 文件名）
  → DB 记录 status=uploaded
  → 后台任务 process_document：
      parse（解析文本）→ chunk（中文分块 500/80）→ embed（BGE 512 维）
      → ChromaDB 入库（collection = kb_{id}）→ status=completed
  → 用户提问：embed_query → ChromaDB 语义检索（top_k=5）
  → 构建 system prompt（检索上下文 + 规则）
  → DeepSeek 流式生成 → SSE 逐字返回前端
```

### 4.3 目录结构

```
G:\enterprise-ai-rag
├── main.py                      # FastAPI 应用入口（CORS、路由挂载、静态文件）
├── create_db.py                 # 建表脚本（Base.metadata.create_all）
├── requirements.txt             # 依赖清单
├── alembic.ini / alembic/       # 数据库迁移（2 个版本）
├── app/
│   ├── core/                    # config（pydantic-settings）、database（engine/session）、security（bcrypt+JWT）
│   ├── models/                  # base、user、knowledge_base、document、chat、evaluation
│   ├── schemas/                 # user、knowledge_base、document、chat、evaluation
│   ├── services/                # user、knowledge_base、document、chat、evaluation
│   ├── rag/                     # parser、chunker、embeddings、vector_store、ingestion、evaluator、dataset_generator
│   └── api/                     # health、users、knowledge_bases、documents、chat、evaluation、deps
├── static/                      # 前端 SPA（index.html、diag.html、css/、js/）
├── tests/                       # test_phase34.py、test_phase5.py、test_phase6.py
├── data/                        # 运行时数据（uploads、chroma_db，已 gitignore）
├── enterprise_ai.db             # SQLite 业务数据库（已 gitignore）
└── *.html                       # 阶段方案/学习路线/使用文档（历史沉淀）
```

## 5. 数据模型

### 5.1 实体关系

```
User (用户)
 ├── 1:N → KnowledgeBase (知识库, owner_id, 级联删除)
 │           ├── 1:N → Document (文档, knowledge_base_id, 级联删除)
 │           │            └── N:1 → User (uploader_id)
 │           ├── 1:N → ChatSession (会话)
 │           │            └── 1:N → ChatMessage (消息, 级联删除)
 │           ├── 1:N → EvaluationDataset (评测数据集)
 │           │            └── 1:N → EvaluationTask (评测任务)
 │           │                     └── 1:N → EvaluationResult (逐题结果)
 │           └── 1:N → EvaluationTask
 └── N:1 → 所有上述实体的 user_id 归属
```

### 5.2 表结构

**users**：id、username（唯一）、email（唯一）、hashed_password、is_active、created_at、updated_at

**knowledge_bases**：id、name(200)、description(Text)、owner_id→users、is_active、created_at、updated_at

**documents**：id、filename(500, 磁盘保存名)、original_filename(500, 原始名)、file_path(1000)、file_type(20, pdf/docx/md/txt)、file_size、knowledge_base_id、uploader_id、status(`uploaded/processing/completed/failed`)、chunk_count、error_message、created_at、updated_at

**chat_sessions**：id、kb_id、user_id、title(200, 自动取首条消息前 30 字)、created_at、updated_at

**chat_messages**：id、session_id、role(enum: user/assistant)、content(Text)、created_at

**evaluation_datasets**：id、kb_id、user_id、name(200)、source(`manual/ai_generated`)、items(JSON 问答对数组)、item_count、created_at

**evaluation_tasks**：id、kb_id、user_id、dataset_id、status(`pending→running→completed/failed`)、progress、total_items、avg_faithfulness、avg_answer_relevancy、avg_context_precision、avg_context_recall、avg_answer_correctness、overall_score、duration_seconds、error_message、created_at、completed_at

**evaluation_results**：id、task_id、question、answer、contexts(JSON)、ground_truth、faithfulness、answer_relevancy、context_precision、context_recall、answer_correctness

> 注：chat 与 evaluation 相关表由 `create_db.py`（create_all）创建，**未包含在 Alembic 迁移中**（见第 14 节风险提示）。

## 6. API 接口总览（35 个端点，全部位于 /api/v1）

### 6.1 健康检查

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/` | 健康检查，返回 `{"status":"ok"}` |

### 6.2 用户（7 个）

| 方法 | 路径 | 认证 | 说明 |
| --- | --- | --- | --- |
| POST | `/users/login` | 否 | 登录，兼容 JSON 与表单两种格式（Swagger UI Authorize 可用） |
| GET | `/users/me` | 是 | 当前登录用户信息 |
| POST | `/users` | 否 | 注册（username/email/password） |
| GET | `/users` | 否 | 用户列表（未做权限保护） |
| GET | `/users/{id}` | 否 | 单个用户（未做权限保护） |
| PUT | `/users/{id}` | 否 | 部分更新用户（密码自动哈希） |
| DELETE | `/users/{id}` | 否 | 删除用户 |

### 6.3 知识库（5 个，需认证 + 按 owner 隔离）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/knowledge-bases` | 创建知识库 |
| GET | `/knowledge-bases` | 列出当前用户的知识库（含 document_count） |
| GET | `/knowledge-bases/{kb_id}` | 单个知识库（非本人返回 404） |
| PUT | `/knowledge-bases/{kb_id}` | 更新知识库 |
| DELETE | `/knowledge-bases/{kb_id}` | 删除知识库（级联删除文档） |

### 6.4 文档（6 个，需认证 + 校验 KB 所有权）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/knowledge-bases/{kb_id}/documents/upload` | 上传文件（multipart），白名单 pdf/docx/md/txt，≤50MB；保存后触发后台入库任务 |
| POST | `/knowledge-bases/{kb_id}/documents` | 仅创建文档记录（测试/兼容用途） |
| GET | `/knowledge-bases/{kb_id}/documents` | 文档列表 |
| GET | `/knowledge-bases/{kb_id}/documents/{doc_id}` | 文档详情 |
| PUT | `/knowledge-bases/{kb_id}/documents/{doc_id}` | 更新状态/chunk_count/错误信息 |
| DELETE | `/knowledge-bases/{kb_id}/documents/{doc_id}` | 删除（磁盘文件 + 向量数据 + DB 记录） |

### 6.5 聊天 / RAG 问答（6 个，需认证）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/chat/{kb_id}` | RAG 问答，SSE 流式输出；不传 session_id 自动创建会话；事件：`{token}` → `{done, session_id}` |
| POST | `/chat/{kb_id}/sessions` | 创建会话 |
| GET | `/chat/{kb_id}/sessions` | 会话列表（含 message_count，按更新时间倒序） |
| GET | `/chat/{kb_id}/sessions/{session_id}` | 会话详情（含全部消息） |
| PUT | `/chat/{kb_id}/sessions/{session_id}` | 重命名会话 |
| DELETE | `/chat/{kb_id}/sessions/{session_id}` | 删除会话（级联删除消息） |

### 6.6 评测（10 个，需认证）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/eval/kb/{kb_id}/datasets` | 创建数据集（手动 items 或 `ai_generate_count` AI 生成） |
| GET | `/eval/kb/{kb_id}/datasets` | 数据集列表 |
| GET | `/eval/datasets/{dataset_id}` | 数据集详情（含全部题目） |
| DELETE | `/eval/datasets/{dataset_id}` | 删除数据集（级联删除任务与结果） |
| POST | `/eval/kb/{kb_id}/run` | 启动评测任务（后台异步执行，需配置 LLM_API_KEY） |
| GET | `/eval/tasks/{task_id}` | 任务状态 |
| GET | `/eval/kb/{kb_id}/tasks` | 知识库历史任务 |
| DELETE | `/eval/tasks/{task_id}` | 删除任务 |
| GET | `/eval/tasks/{task_id}/report` | 评测报告（仅 completed 可用：聚合指标 + 逐题明细 + 自动解读） |
| GET | `/eval/kb/{kb_id}/dashboard` | 评测仪表盘数据（最新任务/指标、任务数、最近 2 次趋势） |

## 7. RAG 管道详解

### 7.1 文档入库（app/rag/ingestion.py，后台异步）

上传接口校验文件扩展名与大小后，用 `日期_UUID12.扩展名` 命名保存到 `data/uploads`，写入 DB（status=uploaded），并通过 `BackgroundTasks` 异步执行 `process_document(doc_id)`：

1. status → `processing`
2. **解析**（parser.py）：PDF 逐页提取（pypdf）、Word 段落+表格（python-docx）、Markdown 取原文、TXT 先 UTF-8 后 GBK 兜底
3. **分块**（chunker.py）：`RecursiveCharacterTextSplitter`，分隔符优先级：段落 → 换行 → `。！？；，、` → 空格 → 字符极限；chunk_size=500、overlap=80
4. **嵌入**（embeddings.py）：BGE-small-zh-v1.5 单例懒加载，批量编码并归一化（512 维）
5. **入库**（vector_store.py）：ChromaDB PersistentClient，Collection 命名 `kb_{kb_id}`；chunk ID 为 `doc_{doc_id}_chunk_{i}`，metadata 记录 doc_id/chunk_index
6. status → `completed` + 记录 chunk_count；失败则 status → `failed` + error_message（截断 1000 字符）

### 7.2 检索与问答（app/api/chat.py）

- 提问向量化：query 前加 BGE 检索指令前缀"为这个句子生成表示以用于检索相关文章："
- ChromaDB 检索 `top_k=5`，结果按 `[1] 文本` 拼接为上下文
- 构造消息：system prompt（"严格根据参考资料回答、绝不编造、未找到要诚实说明" + 检索上下文）+ 最近 20 条历史消息 + 当前问题
- 调用 DeepSeek（AsyncOpenAI，stream=True，temperature=0.7，max_tokens=2000）
- SSE 逐 token 推送，结束后保存完整 assistant 回复并发送 `done` 事件
- 出错时发送 `error` 事件（若已生成部分内容则保留）
- 响应头含 `Cache-Control: no-cache`、`X-Accel-Buffering: no`（兼容 nginx 反代）

## 8. 评测系统详解

### 8.1 数据与流程

```
创建数据集（手动 / AI 生成）
  → 逐题执行：向量检索（top_k=5）→ DeepSeek 生成答案（temp=0.3）
  → LLM-as-Judge 逐项打分（temp=0，JSON 输出，0~1 截断）
  → 聚合均值 + 综合加权分 + 自动解读 → 生成报告
```

### 8.2 5 项核心指标

| 指标 | 含义 | 是否需要 ground_truth | 目标 |
| --- | --- | --- | --- |
| Faithfulness 忠实度 | 答案是否完全基于检索上下文（检测幻觉） | 否 | ≥ 0.80 |
| Answer Relevancy 答案相关性 | 回答是否切题 | 否 | ≥ 0.80 |
| Context Precision 上下文精度 | 检索到的文档有多少真正相关 | 否 | ≥ 0.70 |
| Context Recall 上下文召回率 | 关键信息是否被检索到（防漏检） | 是 | ≥ 0.60 |
| Answer Correctness 答案正确性 | 事实准确度 + 语义一致 | 是 | ≥ 0.60 |

### 8.3 综合加权评分

- 有 ground_truth：Faithfulness 0.30 + Relevancy 0.25 + Precision 0.25 + Recall 0.10 + Correctness 0.10
- 无 ground_truth：前三项等比放大为 0.40 / 0.30 / 0.30

### 8.4 AI 数据集生成（dataset_generator.py）

从知识库向量库中取最多 10 篇文档（截断 8000 字符），调用 DeepSeek 生成问答对，难度分布：简单事实查询约 40% / 综合理解约 35% / 推理判断约 25%，每条附 ground_truth，数量 1～50。

### 8.5 报告与仪表盘

- 报告：聚合指标 + 逐题结果（question/answer/contexts/ground_truth/5 项分数）+ 自动解读（strength/weakness/suggestion，按阈值 0.80/0.70/0.60 生成建议）
- 仪表盘：最新任务与指标、任务总数、最近 2 次评测的 overall_score 与 faithfulness 变化趋势
- 前端评测页每 2 秒轮询任务状态

## 9. 前端说明（static/）

SPA 共 4 个页面，由 `router.js`（history.pushState + 路由守卫 + 生命周期钩子）驱动：

| 页面 | 主要文件 | 功能 |
| --- | --- | --- |
| 登录/注册 | index.html + auth.css | 左右分屏品牌区 + 登录/注册 Tab 切换 |
| 聊天 | chat.js + chat.css | 知识库 Tab + 会话侧栏 + SSE 逐字渲染、停止生成、重新生成、复制、点赞、会话重命名、Ctrl+K 搜索、Ctrl+N 新会话 |
| 知识库管理 | manage.js + layout.css | KB CRUD、文档表格（排序/状态筛选/多选/批量删除）、拖拽上传 + 进度条、统计卡片 |
| 评测仪表盘 | evaluation.js + evaluation.css | 统计卡片、数据集管理、任务列表（轮询）、报告渲染 |

其他：

- `api.js`：fetch 封装（Token 管理）、SSE 流解析（`chatStream` / `createAbortableStream`）、XHR 上传进度
- `theme.js`：亮/暗双主题切换，localStorage 持久化，跟随系统偏好
- `variables.css`：CSS 令牌设计系统（40+ 变量）
- 响应式：平板 ≤1024px、手机 ≤768px（侧栏全屏 Overlay）、小屏 ≤480px
- highlight.js 代码高亮（CDN 引入，依赖外网）
- `diag.html`：注册接口诊断小工具（调试用）

## 10. 配置说明（.env / .env.example）

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| APP_NAME | Enterprise AI RAG | 应用名 |
| DEBUG | True | 调试开关 |
| DATABASE_URL | sqlite:///./enterprise_ai.db | 数据库连接串 |
| SECRET_KEY | change-me-... | JWT 签名密钥（生产必须更换） |
| ALGORITHM | HS256 | JWT 算法 |
| ACCESS_TOKEN_EXPIRE_MINUTES | 60 | Token 过期时间（分钟） |
| LLM_API_KEY | （空） | DeepSeek/OpenAI 兼容 API Key |
| LLM_BASE_URL | https://api.deepseek.com/v1 | LLM 服务地址 |
| LLM_MODEL_NAME | deepseek-chat | 模型名 |
| EMBEDDING_MODEL | BAAI/bge-small-zh-v1.5 | 嵌入模型（首次运行自动下载约 100MB） |
| CHROMA_PERSIST_DIR | ./data/chroma_db | ChromaDB 持久化目录 |
| UPLOAD_DIR | ./data/uploads | 文档上传目录 |
| MAX_FILE_SIZE | 52428800 (50MB) | 上传大小上限 |

启动方式：`uvicorn main:app --reload`，访问 http://127.0.0.1:8000（前端），API 文档 http://127.0.0.1:8000/docs。

## 11. 测试情况

| 文件 | 覆盖范围 | 用例数 |
| --- | --- | --- |
| tests/test_phase34.py | 解析器（4）、分块器（4）、向量存储（5）、文档上传 API（7） | 20 |
| tests/test_phase5.py | 会话 CRUD（9）、RAG 问答（5）、前端加载（4） | 18 |
| tests/test_phase6.py | 评测引擎（4）、数据集 API（8）、任务 API（4）、前端（3） | 19（无 LLM Key 时 2 个跳过） |

测试特点：独立测试数据库（test_phase5.db / test_phase6.db）、注册登录辅助函数、跨用户隔离验证、无 LLM Key 时 SSE 仍返回 200（错误在流内）。

## 12. 项目沉淀文档（根目录 HTML）

| 文件 | 内容 |
| --- | --- |
| 学习路线图.html | 8 个 Phase 的学习路线（早期生成） |
| 完善方案_基于GitHub最佳实践.html | 基于 6 个开源项目的 7 阶段完善方案 |
| Phase3_4_完善方案.html | 文档解析 + 向量嵌入实施计划 |
| Phase5_RAG问答方案.html | RAG 问答 + 前端界面方案 |
| Phase5_前端美化方案.html | 前端重构美化方案 |
| Phase6_评测系统方案.html | 评测系统方案（7 个参考项目调研 + 5 指标） |
| 使用文档_Enterprise_AI_RAG.html | 早前生成的使用文档（与本文档互补） |

## 13. 数据库当前状态（2026-08-02 实查）

| 表 | 行数 | 说明 |
| --- | --- | --- |
| users | 22 | 含测试用户；id=1 用户 `hashed_password` 为明文（历史遗留） |
| knowledge_bases | 5 | 含"技术规范"与多个测试知识库 |
| documents | 3 | 全部 status=failed，错误均为 `Expecting value: line 1 column 1 (char 0)` |
| chat_sessions | 1 | 标题 "nihao" |
| chat_messages | 1 | 1 条 user 消息 |
| evaluation_datasets/tasks/results | 0 | 尚无评测数据 |
| alembic_version | 1 | 处于最新迁移 68f81b8fafde |

## 14. 已知问题与风险

> 更新（2026-08-03）：本章多数问题已修复（模型缓存、依赖、迁移、批量删除、安全加固、测试隔离、CDN 本地化等），修复详情见《修改完善方案_Enterprise_AI_RAG.md》第 13 节。以下保留原始排查记录供参考。

### 14.1 文档入库失败（需要优先排查）

数据库中 3 条文档全部 `status=failed`，错误信息为 JSON 解析异常 `Expecting value: line 1 column 1 (char 0)`（约上传后 2~20 秒内失败）。该错误是 `json.loads` 收到空/非 JSON 内容时的典型报错，疑似出现在嵌入模型加载或 ChromaDB 交互环节。建议：

1. 复现一次上传，抓取后台任务完整堆栈（`logger.error(..., exc_info=True)` 已记录）；
2. 分别单独调用 `parse_document` / `split_document` / `embed_texts` / `add_chunks` 定位失败环节；
3. 检查 sentence-transformers 模型下载与 ChromaDB 版本兼容性。

### 14.2 依赖清单不完整

- `requirements.txt` 缺少 `python-multipart`：文件上传（UploadFile）和表单登录（OAuth2 form）依赖它，新环境直接安装依赖后启动可能报错；
- 测试依赖 `pytest`、`httpx` 未声明（仅开发机已装）。

### 14.3 数据库迁移不完整

- Alembic 只有 2 个迁移，覆盖 users / knowledge_bases / documents；
- `chat_*` 与 `evaluation_*` 表依赖 `create_db.py`（create_all）创建，全新环境仅执行 `alembic upgrade head` 会缺表。建议为 chat 与 evaluation 补迁移。

### 14.4 前后端不一致

- `api.js` 定义了 `docs.batchDelete`（POST `/documents/batch-delete`），但后端没有该端点；`manage.js` 的批量删除已用"逐条删除"兜底，功能可用但效率低。

### 14.5 安全与生产化问题

- CORS 配置 `allow_origins=["*"]` 且 `allow_credentials=True`，生产环境应改为白名单；
- `/users` 的列表/更新/删除端点未做认证与越权校验（代码注释已标注"后续可加认证保护"）；
- SECRET_KEY 默认值在代码中存在，生产必须通过 .env 覆盖；
- 前端 highlight.js 走 CDN，内网部署会失效；
- `.gitignore` 虽忽略 `__pycache__/`，但 `__pycache__/main.cpython-312.pyc` 仍被 Git 跟踪（历史提交带入），当前有改动未提交。

### 14.6 代码小问题

- `parser.py` 导入了 `markdown` 库但 `parse_markdown` 只返回原文，未实际使用（死代码）；
- `README.md` 内容停留在 Phase 0 且过于简单，建议重写（本文档可直接引用/迁移）；
- 根目录存在测试残留脚本 `test_create.py`、开发期数据（22 个测试用户等），上线前建议清理。

## 15. 后续建议（Roadmap）

1. **修复文档入库失败**（第 14.1 节），打通"上传 → 问答"主链路；
2. 补齐依赖声明（python-multipart、pytest、httpx）与 chat/evaluation 的 Alembic 迁移；
3. 补实现批量删除端点（或删除前端死代码）；
4. 收紧安全项：CORS 白名单、用户管理接口加认证、SECRET_KEY 强制覆盖；
5. Phase 7：Docker / docker-compose 部署（应用 + ChromaDB + 模型缓存卷）；
6. 沉淀 CI：GitHub Actions 跑 pytest（无 LLM_API_KEY 时跳过评测执行用例）；
7. 清理开发期数据与未提交的工作区改动，整理提交历史。
