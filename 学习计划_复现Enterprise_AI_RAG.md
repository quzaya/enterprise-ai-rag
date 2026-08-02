# 学习计划：从零复现 Enterprise AI RAG

> 目标：学完本计划后，不依赖本项目代码，独立从零搭建一个同等能力的企业级 RAG 知识库系统（FastAPI + 向量检索 + 流式问答 + 评测 + Docker）。
> 方式：每个阶段"学概念 → 做练习 → 对照本项目代码 → 独立实现"，逐层通关。
> 时间：业余每天 1.5~2 小时约 10~12 周；全职约 3~4 周。

---

## 1. 知识地图

下表是项目用到的全部技术与其在项目中的位置，学习时按图索骥。

| 技术 | 在项目中的用途 | 对应文件 | 核心要学 |
| --- | --- | --- | --- |
| Python 3.12 | 全部后端代码 | 全部 `.py` | 语法、类型注解、虚拟环境、pip |
| FastAPI / Uvicorn | Web 框架与服务器 | `main.py`、`app/api/*` | 路由、依赖注入、响应模型、中间件、lifespan、静态文件 |
| Pydantic v2 | 请求/响应校验、配置管理 | `app/schemas/*`、`app/core/config.py` | 模型定义、校验、`from_attributes`、Settings |
| SQLAlchemy 2.x | ORM | `app/core/database.py`、`app/models/*` | Engine/Session、声明式模型、关系、级联、查询 |
| SQLite | 业务数据库 | `data/enterprise_ai.db` | SQL 基础、外键、事务 |
| Alembic | 数据库迁移 | `alembic/` | 迁移文件、upgrade/downgrade、has_table 兼容 |
| bcrypt | 密码哈希 | `app/core/security.py` | 哈希与校验 |
| python-jose (JWT) | 登录令牌 | `app/core/security.py`、`app/api/deps.py` | Token 签发/解析、OAuth2PasswordBearer、当前用户依赖 |
| pypdf / python-docx | PDF/Word 文本提取 | `app/rag/parser.py` | 解析、异常兜底 |
| langchain-text-splitters | 中文分块 | `app/rag/chunker.py` | RecursiveCharacterTextSplitter、分隔符、chunk/overlap |
| sentence-transformers | 文本向量化 | `app/rag/embeddings.py` | 嵌入原理、BGE 中文模型、归一化、单例懒加载 |
| ChromaDB | 向量数据库 | `app/rag/vector_store.py` | Collection、持久化、增删查、metadata、距离 |
| rank_bm25 | 关键词检索 | `app/rag/vector_store.py` | BM25 打分、中文分词、加权融合 |
| OpenAI SDK | 调用 LLM（DeepSeek） | `app/api/chat.py`、`app/rag/evaluator.py` | 兼容接口、流式（stream）、JSON 输出 |
| SSE | 流式问答 | `app/api/chat.py`、`static/js/chat.js` | 事件流格式、前端 fetch 流解析 |
| 原生 JS SPA | 前端界面 | `static/js/*`、`static/index.html` | DOM、fetch、路由（pushState）、事件、主题、响应式 |
| pytest / TestClient | 自动化测试 | `tests/*` | 测试用例、依赖覆盖、测试隔离 |
| Docker / Compose | 容器化部署 | `Dockerfile`、`docker-compose.yml` | 镜像、卷、compose、健康检查 |
| GitHub Actions | CI | `.github/workflows/ci.yml` | 工作流、缓存、测试 |
| Git | 版本管理 | `.git` | 提交、分支、push |

---

## 2. 前置要求（建议 1 周）

- 会写基础 Python（变量、函数、类、字典/列表、文件读写）；
- 理解 HTTP 基本概念（URL、方法、状态码、JSON）；
- 会基本 HTML/CSS（前端阶段需要）；
- 会用 Git 提交代码、推送到 GitHub。

**自测**：能独立写出"读一个 JSON 文件 → 过滤 → 输出到新文件"的脚本并提交到 GitHub，即可开始阶段 1。

---

## 3. 阶段 1：FastAPI 与 Web 基础（1~2 周）

### 学习目标

- 掌握 FastAPI 的路由、路径/查询参数、请求体、响应模型；
- 掌握依赖注入（Depends）与中间件（CORS）；
- 掌握 Pydantic 模型校验与 Settings 配置；
- 理解应用生命周期（lifespan）与静态文件挂载。

### 动手练习

1. 按官方教程做一遍 Todo API（增删改查 + 校验）；
2. 用 `pydantic-settings` 从 `.env` 读配置；
3. 给应用加 CORS 中间件和健康检查接口；
4. 挂载一个静态目录并返回 `index.html`。

### 对照本项目

阅读 `main.py`、`app/api/health.py`、`app/api/users.py`、`app/schemas/user.py`、`app/core/config.py`，理解每个装饰器与依赖的作用。

### 验收标准

**不看本项目代码**，能实现一个带配置、CORS、静态页和 CRUD 接口的 FastAPI 应用，`/docs` 自动生成文档。

### 资源

- FastAPI 官方教程：https://fastapi.tiangolo.com/tutorial/
- Pydantic：https://docs.pydantic.dev/latest/

---

## 4. 阶段 2：数据库与 ORM（1~2 周）

### 学习目标

- SQL 基础与 SQLite；
- SQLAlchemy 2.x：Engine、Session、声明式模型、类型、索引、唯一约束；
- 关系：一对多、`back_populates`、`cascade="all, delete-orphan"`（本项目删除知识库必须级联清理会话/评测数据，这是踩过坑的地方）；
- Alembic：初始化、生成迁移、`upgrade/downgrade`、`has_table` 兼容旧库。

### 动手练习

1. 设计 User / KnowledgeBase / Document 三张表并写模型；
2. 配置 Engine 与 Session（`check_same_thread=False` 兼容 SQLite）；
3. 用 Alembic 生成迁移并在新库/旧库上验证；
4. 实现级联删除并验证关联数据被清理。

### 对照本项目

阅读 `app/core/database.py`、`app/models/*`（注意 KnowledgeBase 上对 documents / chat_sessions / datasets / eval_tasks 的级联配置）、`alembic/` 三个迁移。

### 验收标准

能独立完成"三张表的 CRUD + 级联删除 + 两版迁移"，且新旧数据库都能平滑升级。

### 资源

- SQLAlchemy 2.0 快速入门：https://docs.sqlalchemy.org/en/20/orm/quickstart.html
- Alembic 教程：https://alembic.sqlalchemy.org/en/latest/tutorial.html

---

## 5. 阶段 3：认证与安全（3~5 天）

### 学习目标

- bcrypt 密码哈希原理与用法；
- JWT 结构（header/payload/signature）、签发与校验、过期时间；
- OAuth2PasswordBearer 与"当前用户"依赖注入；
- 登录接口同时兼容 JSON 与表单（Swagger UI 可用）；
- 安全实践：接口越权防护、CORS 白名单、弱密钥拦截、登录失败限流。

### 动手练习

1. 实现注册（密码哈希入库）与登录（签发 JWT）；
2. 实现 `get_current_user` 依赖保护接口；
3. 实现"更新/删除仅限本人"；
4. 给登录加失败限流（同一账号+IP 5 次/分钟）。

### 对照本项目

阅读 `app/core/security.py`、`app/api/deps.py`、`app/api/users.py`、`tests/test_security.py`。

### 验收标准

能独立实现一套"注册→登录→鉴权→越权拦截→限流"的完整认证体系，并用测试验证。

### 资源

- JWT 介绍：https://jwt.io/introduction
- FastAPI 安全教程：https://fastapi.tiangolo.com/tutorial/security/

---

## 6. 阶段 4：文档处理与中文分块（3~5 天）

### 学习目标

- 文件上传：`UploadFile` + `python-multipart`、类型/大小校验、UUID 文件名；
- 文本解析：PDF（pypdf）、Word（python-docx，含表格）、Markdown/TXT（编码兜底）；
- 中文分块：`RecursiveCharacterTextSplitter`，分隔符优先级（段落→换行→。！？；，、→空格），chunk_size=500、overlap=80；
- 后台任务：`BackgroundTasks` 异步处理，状态机 uploaded → processing → completed / failed，失败可重试。

### 动手练习

1. 实现上传接口并把文件保存到磁盘；
2. 实现四种格式的解析器；
3. 实现中文分块器并观察分块效果；
4. 用后台任务跑"解析→分块"流水线并更新状态。

### 对照本项目

阅读 `app/api/documents.py`（上传/批量删除/重试）、`app/rag/parser.py`、`app/rag/chunker.py`、`app/rag/ingestion.py`。

### 验收标准

上传 PDF/DOCX/MD/TXT 都能正确解析分块，失败时能记录原因并重试。

### 资源

- pypdf：https://pypi.org/project/pypdf/
- python-docx：https://python-docx.readthedocs.io/
- LangChain Text Splitters：https://python.langchain.com/docs/how_to/recursive_text_splitter/

---

## 7. 阶段 5：向量化与向量数据库（1 周）

### 学习目标

- 词嵌入 → 句向量：理解"语义相似度"如何用向量表示；
- sentence-transformers：加载模型、批量编码、归一化、单例懒加载；
- BGE 中文模型（BAAI/bge-small-zh-v1.5）：查询指令前缀、模型缓存与损坏处理；
- ChromaDB：持久化客户端、Collection（按知识库隔离）、add/query/delete、metadata 过滤；
- 混合检索：BM25 关键词打分 + 向量相似度加权融合（中文二元组分词）。

### 动手练习

1. 用 sentence-transformers 把若干中文句子向量化，比较相似度；
2. 用 ChromaDB 建集合、存片段、检索 top-k；
3. 用 rank_bm25 实现中文关键词检索；
4. 实现 `hybrid_search`（向量 top-N ∪ BM25 top-N → 加权排序）。

### 对照本项目

阅读 `app/rag/embeddings.py`、`app/rag/vector_store.py`（重点 `hybrid_search` 与 `_tokenize_zh`）、`tests/test_p2_enhancements.py`。

### 验收标准

能独立完成"上传文档 → 分块 → 向量化 → 入库 → 混合检索出相关片段"的完整 demo。

### 资源

- sentence-transformers：https://www.sbert.net/
- ChromaDB：https://docs.trychroma.com/
- rank_bm25：https://pypi.org/project/rank-bm25/

---

## 8. 阶段 6：RAG 问答系统与前端（1~2 周）

### 学习目标

- RAG 原理：检索（Retrieval）→ 增强（Augmented）→ 生成（Generation）；
- 系统提示词设计（基于检索上下文、禁止编造、注明来源）；
- OpenAI SDK 兼容接口调用 DeepSeek：`AsyncOpenAI`、`stream=True`；
- SSE 流式输出：后端逐 token 生成事件，前端 `fetch` 读取流并逐字渲染；
- 会话管理：自动创建会话、历史消息注入（最近 N 条）、自动标题；
- 引用来源：检索结果携带 doc_id/filename，回答后附"📎 来源"；
- 前端 SPA：原生 JS 的 DOM 操作、fetch 封装、SSE 解析、路由（history.pushState）、暗色主题、响应式布局、Markdown 渲染与代码高亮；
- 前端健壮性：事件只绑定一次、防重复监听、加载失败可见提示。

### 动手练习

1. 用 OpenAI SDK 完成一次 DeepSeek 流式对话；
2. 实现 SSE 聊天接口与会话 CRUD；
3. 实现前端聊天页：输入→流式显示→停止→重生成；
4. 实现检索来源回传并展示。

### 对照本项目

阅读 `app/api/chat.py`（SSE 生成器、中断保留、来源事件）、`static/js/chat.js`、`static/js/api.js`（SSE 解析与上传进度）、`static/js/router.js`。

### 验收标准

**不看本项目代码**，能实现"选知识库 → 提问 → 流式回答（带来源）→ 多轮会话"的完整前后端。

### 资源

- OpenAI Python SDK：https://platform.openai.com/docs/libraries/python
- MDN Fetch API：https://developer.mozilla.org/zh-CN/docs/Web/API/Fetch_API
- MDN History API：https://developer.mozilla.org/zh-CN/docs/Web/API/History_API

---

## 9. 阶段 7：评测系统（1 周）

### 学习目标

- RAG 质量指标：Faithfulness、Answer Relevancy、Context Precision、Context Recall、Answer Correctness 的含义与适用条件（哪些需要 ground_truth）；
- LLM-as-Judge：用 LLM 按评分标准打分（temperature=0、JSON 输出、分数截断）；
- 综合加权评分（有/无 ground_truth 两套权重）；
- 评测流水线：检索 → 生成答案 → 逐项打分 → 聚合 → 报告；
- AI 数据集生成：从文档生成问答对（难度分层、去重）；
- 报告导出（JSON/CSV）。

### 动手练习

1. 实现 5 个指标的评分 prompt 与解析；
2. 实现评测任务状态机与后台执行；
3. 实现数据集生成与去重；
4. 实现报告聚合与导出。

### 对照本项目

阅读 `app/rag/evaluator.py`、`app/rag/dataset_generator.py`、`app/services/evaluation_service.py`、`app/api/evaluation.py`、`tests/test_phase6.py`。

### 验收标准

能给自己的 RAG 系统跑一次完整评测，读懂报告并据此调整检索/提示词。

### 资源

- RAGAS（指标参考）：https://docs.ragas.io/

---

## 10. 阶段 8：测试、Docker、CI 与工程化（1 周）

### 学习目标

- pytest 与 FastAPI TestClient：接口测试、依赖覆盖（`app.dependency_overrides`）、测试隔离（独立数据库/临时目录）；
- 常见测试陷阱：多文件互相覆盖 override、后台任务写真实库、缓存残留；
- Docker：镜像分层、`COPY`/`RUN`/`CMD`、卷持久化（数据卷 + 模型缓存卷）、健康检查、docker-compose 编排；
- GitHub Actions：workflow 语法、依赖缓存、自动跑测试；
- 工程习惯：备份脚本、README、代码整理、有意义的 Git 提交。

### 动手练习

1. 为你的 API 写接口测试并保证隔离；
2. 编写 Dockerfile 与 docker-compose（数据/模型卷、迁移自动执行）；
3. 配置 CI 在 push 时自动跑测试；
4. 写一个一键备份脚本。

### 对照本项目

阅读 `tests/conftest.py`、`tests/test_batch_delete.py`、`Dockerfile`、`docker-compose.yml`、`.github/workflows/ci.yml`、`scripts/backup_data.py`。

### 验收标准

一条命令 `docker compose up -d` 部署成功、数据不丢、CI 全绿。

### 资源

- pytest：https://docs.pytest.org/
- Docker 入门：https://docs.docker.com/get-started/
- GitHub Actions：https://docs.github.com/actions

---

## 11. 复现路线：从零重建的里程碑

学完各阶段后，按下面顺序**从零新建一个仓库**重建项目（不复制本项目代码，只参照概念）。每完成一个里程碑打一个勾。

```text
□ M1 初始化：git init + 虚拟环境 + requirements + FastAPI hello world + /docs
□ M2 配置：.env + pydantic-settings + CORS + 健康检查 + 静态页
□ M3 数据层：User / KnowledgeBase / Document 模型 + 数据库连接 + Alembic 两版迁移
□ M4 认证：bcrypt 哈希 + JWT 登录 + get_current_user + 用户 CRUD（仅本人）
□ M5 多知识库：知识库与文档 CRUD + 数据隔离（按 owner）+ 级联删除
□ M6 文档管道：上传（类型/大小校验）→ 解析（PDF/DOCX/MD/TXT）→ 中文分块 → 状态机
□ M7 向量化：BGE 嵌入（单例懒加载 + 缓存容错）+ ChromaDB 按知识库建 Collection
□ M8 检索：向量检索 top-k + BM25 混合检索（加权融合、中文分词）
□ M9 问答：DeepSeek 流式（SSE）+ 会话管理 + 引用来源 + 前端聊天页
□ M10 评测：5 项指标 LLM-as-Judge + 数据集（手动/AI 生成/去重）+ 报告导出
□ M11 前端完善：登录/管理/聊天/评测四页 SPA（路由、主题、上传进度、状态轮询）
□ M12 工程化：pytest 全绿 + Docker/Compose（数据卷+模型卷）+ CI + 备份脚本
```

里程碑顺序对应阶段 1~8；卡住时先回看对应阶段，再对照本项目 `app/` 对应文件找思路（理解后自己写）。

---

## 12. 实战避坑清单（本项目真实踩过）

这些坑大概率在你复现时也会遇到，提前知道能省很多时间：

1. **模型缓存损坏**：BGE 模型下载中断会导致 `Expecting value: line 1 column 1` 报错——清理 `~/.cache/huggingface` 对应目录后重新下载；
2. **依赖缺失**：`python-multipart` 是文件上传/表单登录的必需依赖，`pytest`/`httpx` 只在测试用但也要声明；
3. **chat/evaluation 表未纳入迁移**：只靠 `create_all` 会导致新环境缺表——全部表都应纳入 Alembic；
4. **删除知识库报 NOT NULL**：ORM 默认会把子表外键置空而不是删除——必须给关系配 `cascade="all, delete-orphan"`；
5. **测试互相覆盖 override**：多个测试文件在同一进程会互相覆盖 `app.dependency_overrides[get_db]`——用 conftest 每用例前重新绑定当前模块的 override；
6. **后台任务绕过测试库**：流式生成/入库若直接用全局 `SessionLocal()` 会写进真实库——应复用请求级会话或让数据库连接也走环境变量隔离；
7. **浏览器缓存旧 JS**：前端改版后用户还跑旧脚本会导致"点了没反应"——静态资源加版本号（`?v=...`）或提示强制刷新；
8. **事件重复绑定**：页面每次进入都重新 `addEventListener` 会叠加监听器，点一次执行多次（如创建出多个知识库）——初始化加 `_bound` 标记只绑一次；
9. **未定义函数调用**：`Toast.show` 与 `toast` 大小写不一致会静默失败——写完前端先 `node --check`；
10. **路由方法缺失**：调用 `Router.guard` 但没定义该方法会让整个初始化中断——核对所用 API 是否都存在；
11. **Docker 缺虚拟化**：Windows 上 Docker Desktop 报"未检测到虚拟化"通常是"虚拟机平台"功能未启用 + WSL2 内核未装，而不是 BIOS 问题；
12. **容器路径分隔符**：Windows 生成的 `file_path`（反斜杠）在 Linux 容器里无法定位文件——跨平台部署要规范化路径。

---

## 13. 时间规划（建议）

| 阶段 | 内容 | 业余（1.5~2h/天） | 全职 |
| --- | --- | --- | --- |
| 前置 | Python/HTTP/前端/Git 基础 | 1 周 | 2 天 |
| 1 | FastAPI 与 Web 基础 | 1~2 周 | 2~3 天 |
| 2 | 数据库与 ORM | 1~2 周 | 2~3 天 |
| 3 | 认证与安全 | 3~5 天 | 1~2 天 |
| 4 | 文档处理与中文分块 | 3~5 天 | 1~2 天 |
| 5 | 向量化与向量数据库 | 1 周 | 2 天 |
| 6 | RAG 问答与前端 | 1~2 周 | 3~4 天 |
| 7 | 评测系统 | 1 周 | 2 天 |
| 8 | 测试/Docker/CI | 1 周 | 2~3 天 |
| 复现 | 从零重建里程碑 M1~M12 | 2~3 周 | 1 周 |

合计：业余约 **10~14 周**，全职约 **3~5 周**。

---

## 14. 最终验收：完整复现清单

完成复现后逐项自检，全部通过即达成"能自己复现这个项目"：

```text
□ 全新环境一条命令启动（pip install → alembic upgrade → uvicorn，或 docker compose up）
□ 注册/登录（JSON 与 Swagger 表单均可），密码非明文存储
□ 创建知识库，上传 PDF/DOCX/MD/TXT，状态流转到 completed，失败可重试
□ 问答：SSE 流式、多轮会话、回答附引用来源
□ 混合检索：向量 + BM25 加权，检索参数可配置
□ 评测：手动/AI 数据集都能跑，报告含 5 项指标与解读，可导出 JSON/CSV
□ 安全：越权 403、登录限流 429、生产模式弱密钥被拦截
□ 测试：pytest 全绿且不污染真实数据
□ 数据：容器重建后知识库/向量/模型不丢失
□ 代码：有 README、迁移、测试、Docker、CI，提交历史有意义
```

---

## 15. 学习资源汇总

### 官方文档（按阶段）

- Python：https://docs.python.org/3/tutorial/
- FastAPI：https://fastapi.tiangolo.com/tutorial/
- Pydantic：https://docs.pydantic.dev/latest/
- SQLAlchemy：https://docs.sqlalchemy.org/en/20/orm/quickstart.html
- Alembic：https://alembic.sqlalchemy.org/en/latest/tutorial.html
- sentence-transformers：https://www.sbert.net/
- ChromaDB：https://docs.trychroma.com/
- pytest：https://docs.pytest.org/
- Docker：https://docs.docker.com/get-started/
- GitHub Actions：https://docs.github.com/actions
- MDN Web 文档（前端）：https://developer.mozilla.org/zh-CN/

### 本项目配套文档

- `项目文档_Enterprise_AI_RAG.md`：架构、数据模型、API 全貌（学习时的"参考答案"）；
- `使用手册_Enterprise_AI_RAG.md`：安装、接口示例、FAQ；
- `修改完善方案_Enterprise_AI_RAG.md`：各阶段修复与增强记录（含踩坑详情）；
- 本计划各阶段"对照本项目"列出的源码文件。

### 学习方法建议

- 每个阶段先写自己的实现，卡住再看本项目代码——"先自己写，再对照"；
- 用 Git 记录每个里程碑，回头能看自己的成长轨迹；
- 多做小实验（如调 chunk_size、改 BM25 权重、改系统提示词），观察对问答效果的影响；
- 把本项目测试当成"考题"：先跑通，再尝试删掉重写。
