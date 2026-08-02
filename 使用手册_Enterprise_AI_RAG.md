# Enterprise AI RAG 使用手册

> 适用版本：v1.0（2026-08-03 更新）
> 配套文档：项目文档_Enterprise_AI_RAG.md（架构与现状）、修改完善方案_Enterprise_AI_RAG.md（修复与增强记录）

---

## 1. 项目简介

Enterprise AI RAG 是一个基于 FastAPI 的企业级检索增强生成（RAG）知识库系统。用户可以上传企业文档（PDF / Word / Markdown / TXT），系统自动完成"解析 → 中文分块 → 向量化 → 入库"，然后基于检索到的内容进行流式问答，并支持对问答质量进行自动评测。

核心能力：

| 能力 | 说明 |
| --- | --- |
| 文档管理 | 上传、解析、分块、向量化入库，状态全程可见（uploaded → processing → completed / failed） |
| 智能检索 | 混合检索（向量 + BM25 关键词），检索参数可配置 |
| RAG 问答 | SSE 流式输出，多会话多轮历史，回答附带引用来源 |
| 质量评测 | LLM-as-Judge 自动评估 5 项指标，支持 AI 生成数据集与报告导出 |
| 安全基础 | JWT 认证、bcrypt 密码哈希、用户级数据隔离、CORS 白名单 |

当前状态：Phase 0~6 及增强项已完成，测试套件 72 通过 + 2 跳过；剩余工程化事项（Docker 部署、CI、README/Git 整理）见第 11 节。

---

## 2. 快速开始

### 2.1 环境要求

- Python 3.12+
- 网络（首次启动需下载嵌入模型 BAAI/bge-small-zh-v1.5，约 130MB）
- DeepSeek（或 OpenAI 兼容）API Key

### 2.2 安装依赖

```bash
cd enterprise-ai-rag
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

### 2.3 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，至少填写：
#   SECRET_KEY=<至少32位的随机字符串>
#   LLM_API_KEY=<你的 DeepSeek API Key>
```

### 2.4 初始化数据库

```bash
alembic upgrade head
```

命令会依次执行全部迁移，创建 8 张业务表（users、knowledge_bases、documents、chat_sessions、chat_messages、evaluation_datasets、evaluation_tasks、evaluation_results）。

### 2.5 启动服务

```bash
uvicorn main:app --reload
```

- 前端界面：http://127.0.0.1:8000
- API 文档（Swagger UI）：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/api/v1/（返回 `{"status":"ok","embedding_model_ready":true}`）

> 首次启动会自动加载嵌入模型（约 10~15 秒）；健康检查中的 `embedding_model_ready` 用于确认模型是否就绪。

### 2.6 五分钟上手

1. 打开前端，注册账号并登录；
2. 在"知识库管理"页创建知识库；
3. 上传一份 TXT/MD 文档，等待状态变为"已完成"；
4. 切到"聊天"页选择该知识库，提问并查看流式回答与来源标签；
5. 到"评测"页创建数据集（手动或 AI 生成），运行评测并查看/导出报告。

---

## 3. 配置说明（.env）

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| APP_NAME | Enterprise AI RAG | 应用名称 |
| DEBUG | True | 调试模式；生产环境设为 False（会强制校验密钥强度） |
| CORS_ORIGINS | （空） | CORS 白名单（逗号分隔）；为空时允许所有来源且不允许携带凭证 |
| DATABASE_URL | sqlite:///./enterprise_ai.db | 数据库连接串（可切换 MySQL/PostgreSQL） |
| SECRET_KEY | change-me-... | JWT 签名密钥；生产环境必须为 ≥32 位随机值 |
| ALGORITHM | HS256 | JWT 算法 |
| ACCESS_TOKEN_EXPIRE_MINUTES | 60 | Token 过期时间（分钟） |
| LLM_API_KEY | （空） | DeepSeek / OpenAI 兼容 API Key |
| LLM_BASE_URL | https://api.deepseek.com/v1 | LLM 服务地址 |
| LLM_MODEL_NAME | deepseek-chat | LLM 模型名 |
| EMBEDDING_MODEL | BAAI/bge-small-zh-v1.5 | 嵌入模型 |
| CHROMA_PERSIST_DIR | ./data/chroma_db | 向量数据库持久化目录 |
| RAG_TOP_K | 5 | 单次检索返回的最大片段数 |
| RAG_BM25_WEIGHT | 0.3 | BM25 关键词检索权重（0 = 纯向量检索） |
| CHUNK_SIZE | 500 | 文档分块大小（字符数） |
| CHUNK_OVERLAP | 80 | 相邻分块重叠字符数 |
| UPLOAD_DIR | ./data/uploads | 文档上传目录 |
| MAX_FILE_SIZE | 52428800 | 单文件上传上限（50MB） |

---

## 4. 前端使用指南

前端为原生 HTML/CSS/JS 单页应用，共 4 个页面：登录/注册、聊天、知识库管理、评测。

### 4.1 登录 / 注册

- 注册：用户名（≥3 位）、邮箱、密码（≥6 位）；
- 登录后 Token 保存在浏览器 localStorage，刷新页面保持登录。

### 4.2 聊天页

- 左侧选择知识库（Tab）与历史会话；右上角可进入管理/评测页、切换明暗主题、退出登录；
- 输入问题后按回车发送，回答逐字流式显示（Markdown 渲染 + 代码高亮）；
- 回答下方会显示"📎 来源"标签（引用到的文档文件名）；
- 生成过程中可点击"■"停止，已生成内容会保留；
- 支持对回答复制、重新生成、点赞/点踩；会话可重命名、删除；
- 快捷键：`Ctrl+K` 搜索会话、`Ctrl+N` 新建会话、`Esc` 停止生成。

### 4.3 知识库管理页

- 创建/重命名/删除知识库（删除会级联删除其下文档与向量数据）；
- 上传文档：支持 PDF / DOCX / MD / TXT，可拖拽、显示上传进度；上传后自动轮询处理状态（最长 90 秒）；
- 文档表格：按状态筛选、排序、多选；
- 批量删除：勾选后点"批量删除"（后端一次接口完成）；
- 失败文档：状态显示失败原因，可点击"重试"重新入库。

### 4.4 评测页

- 选择知识库后查看统计卡片（任务数、最新分数等）与最近趋势；
- 创建数据集：手动录入题目（question / ground_truth 可选）或选择"AI 生成"并指定数量（1~50 条）；
- 运行评测：选择数据集后启动任务，页面每 2 秒轮询状态；
- 报告：任务完成后展示 5 项指标、逐题明细与自动解读（优势/不足/建议），可导出 JSON / CSV。

---

## 5. API 参考（curl 示例）

所有接口位于 `/api/v1` 下。除注册、登录、健康检查外，其余接口均需 `Authorization: Bearer <token>`。

### 5.1 认证

```bash
# 注册
curl -X POST http://127.0.0.1:8000/api/v1/users \
  -H "Content-Type: application/json" \
  -d '{"username":"demo","email":"demo@example.com","password":"secret123"}'

# 登录（返回 access_token）
curl -X POST http://127.0.0.1:8000/api/v1/users/login \
  -H "Content-Type: application/json" \
  -d '{"username":"demo","password":"secret123"}'

# 当前用户信息
curl http://127.0.0.1:8000/api/v1/users/me -H "Authorization: Bearer TOKEN"
```

> 说明：登录接口同时兼容 Swagger UI 的表单格式（`application/x-www-form-urlencoded`）。

### 5.2 知识库

```bash
export TOKEN=<你的token>

# 创建
curl -X POST http://127.0.0.1:8000/api/v1/knowledge-bases \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"技术文档库","description":"产品与技术文档"}'

# 列表 / 详情 / 更新 / 删除
curl http://127.0.0.1:8000/api/v1/knowledge-bases -H "Authorization: Bearer $TOKEN"
curl http://127.0.0.1:8000/api/v1/knowledge-bases/1 -H "Authorization: Bearer $TOKEN"
curl -X PUT http://127.0.0.1:8000/api/v1/knowledge-bases/1 -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"name":"新名称"}'
curl -X DELETE http://127.0.0.1:8000/api/v1/knowledge-bases/1 -H "Authorization: Bearer $TOKEN"
```

### 5.3 文档

```bash
# 上传（支持 pdf / docx / md / txt，≤50MB）
curl -X POST http://127.0.0.1:8000/api/v1/knowledge-bases/1/documents/upload \
  -H "Authorization: Bearer $TOKEN" -F "file=@policy.txt"

# 列表 / 详情
curl http://127.0.0.1:8000/api/v1/knowledge-bases/1/documents -H "Authorization: Bearer $TOKEN"
curl http://127.0.0.1:8000/api/v1/knowledge-bases/1/documents/2 -H "Authorization: Bearer $TOKEN"

# 批量删除
curl -X POST http://127.0.0.1:8000/api/v1/knowledge-bases/1/documents/batch-delete \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"ids":[1,2,3]}'
# 响应：{"deleted":3,"failed":0,"failed_ids":[]}

# 重试失败入库任务（仅 status=failed 可重试）
curl -X POST http://127.0.0.1:8000/api/v1/knowledge-bases/1/documents/2/retry \
  -H "Authorization: Bearer $TOKEN"
```

文档状态：`uploaded`（已上传，待处理）→ `processing`（处理中）→ `completed`（入库完成，含 chunk_count）或 `failed`（失败，error_message 为原因）。

### 5.4 RAG 问答（SSE 流式）

```bash
curl -N -X POST http://127.0.0.1:8000/api/v1/chat/1 \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"question":"远程办公政策是什么？","session_id":null}'
```

不传 `session_id` 会自动创建新会话。SSE 事件格式：

```text
data: {"token": "根"}                       # 逐字内容
data: {"token": "据"}                       # ...
data: {"sources": [{"doc_id":1,"filename":"policy.txt","chunk_index":7}], "session_id":1}  # 引用来源（可选）
data: {"done": true, "session_id": 1}       # 完成
data: {"error": "错误信息", "session_id": 1} # 出错（仅失败时）
```

会话管理接口：`POST/GET /chat/{kb_id}/sessions`、`GET/PUT/DELETE /chat/{kb_id}/sessions/{session_id}`。

### 5.5 评测

```bash
# 创建数据集（手动）
curl -X POST http://127.0.0.1:8000/api/v1/eval/kb/1/datasets \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"政策问答集","source":"manual","items":[{"question":"远程办公每周几天？","ground_truth":"最多两天"}]}'

# 创建数据集（AI 生成，从知识库文档自动生成）
curl -X POST http://127.0.0.1:8000/api/v1/eval/kb/1/datasets \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name":"AI生成集","source":"ai_generated","items":[],"ai_generate_count":10}'

# 启动评测任务（需已配置 LLM_API_KEY）
curl -X POST http://127.0.0.1:8000/api/v1/eval/kb/1/run \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"dataset_id":1}'

# 任务状态 / 历史任务 / 报告 / 导出
curl http://127.0.0.1:8000/api/v1/eval/tasks/1 -H "Authorization: Bearer $TOKEN"
curl http://127.0.0.1:8000/api/v1/eval/kb/1/tasks -H "Authorization: Bearer $TOKEN"
curl http://127.0.0.1:8000/api/v1/eval/tasks/1/report -H "Authorization: Bearer $TOKEN"
curl -o report.json "http://127.0.0.1:8000/api/v1/eval/tasks/1/report/export?fmt=json" -H "Authorization: Bearer $TOKEN"
curl -o report.csv  "http://127.0.0.1:8000/api/v1/eval/tasks/1/report/export?fmt=csv"  -H "Authorization: Bearer $TOKEN"

# 评测仪表盘
curl http://127.0.0.1:8000/api/v1/eval/kb/1/dashboard -H "Authorization: Bearer $TOKEN"
```

评测任务状态：`pending` → `running` → `completed` / `failed`。

---

## 6. RAG 管道与检索说明

### 6.1 文档入库流程

```
上传文件 → 校验类型/大小 → 保存到 data/uploads（UUID 文件名）
  → DB 记录 status=uploaded → 后台任务：
    解析文本（PDF/DOCX/MD/TXT）→ 中文分块（chunk_size=500, overlap=80，可配置）
    → BGE 向量化（512 维）→ 存入 ChromaDB（每个知识库独立 Collection kb_{id}）
  → status=completed（记录 chunk_count）或 failed（记录原因）
```

- 并发控制：同一时刻最多 2 个文档同时入库；
- 失败重试：`failed` 状态的文档可通过接口或前端"重试"按钮重新处理。

### 6.2 问答检索

```
用户问题 → BGE 向量化 + BM25 关键词打分 → 加权融合（RAG_BM25_WEIGHT）
  → 取 top_k（RAG_TOP_K）个片段 → 构建系统提示（检索上下文 + 引用规则）
  → DeepSeek 流式生成 → SSE 逐字返回 → 附带引用来源 → 保存完整回复
```

- 引用来源：每条回答附带命中的文档文件名与片段序号（前端"📎 来源"标签）；
- 检索参数：`RAG_TOP_K`、`RAG_BM25_WEIGHT` 可在 .env 中调整；
- 混合检索在 rank_bm25 未安装或权重为 0 时自动退化为纯向量检索。

---

## 7. 评测系统说明

### 7.1 指标

| 指标 | 含义 | 是否需要参考答案（ground_truth） |
| --- | --- | --- |
| Faithfulness 忠实度 | 回答是否基于检索上下文（检测幻觉） | 否 |
| Answer Relevancy 相关性 | 回答是否切题 | 否 |
| Context Precision 上下文精度 | 检索到的片段有多少相关 | 否 |
| Context Recall 上下文召回率 | 关键信息是否被检索到 | 是 |
| Answer Correctness 正确性 | 回答事实是否准确 | 是 |

### 7.2 综合评分

- 有参考答案：忠实度 0.30 + 相关性 0.25 + 精度 0.25 + 召回 0.10 + 正确性 0.10；
- 无参考答案：前三项等比放大为 0.40 / 0.30 / 0.30。

### 7.3 报告与导出

报告包含：聚合指标、逐题明细（问题/答案/检索上下文/参考答案/5 项分数）、自动解读（优势/不足/建议）。可导出 JSON 或 CSV。

---

## 8. 数据库迁移与维护

### 8.1 迁移命令

```bash
alembic upgrade head     # 升级到最新
alembic downgrade -1     # 回退一个版本
alembic history          # 查看历史
```

当前最新版本：`c3d9a1f2e4b7`（chat / evaluation 表已纳入迁移管理）。

### 8.2 备份建议

```bash
# 复制业务数据库与向量库（建议停机或低峰执行）
cp enterprise_ai.db data/backups/backup_$(date +%Y%m%d)/
cp -r data/chroma_db data/backups/backup_$(date +%Y%m%d)/
```

### 8.3 清理孤儿数据

如果出现过文件丢失或入库失败，可检查 `documents` 表中 `status=failed` 且磁盘文件不存在的记录，并清理 `data/chroma_db` 中无对应 collection 的孤儿索引目录（操作前先备份）。

---

## 9. 运行测试

```bash
python -m pytest tests/ -q
```

当前测试套件：**72 passed + 2 skipped**（跳过的 2 个用例为无 `LLM_API_KEY` 环境变量时的评测执行用例）。

说明：测试已全部隔离，使用独立测试数据库与临时向量库/上传目录，不会污染 `enterprise_ai.db`、`data/chroma_db` 与 `data/uploads`。

---

## 10. 常见问题（FAQ）

### Q1：嵌入模型加载失败，报 `Expecting value: line 1 column 1 (char 0)`

通常是 HuggingFace 模型缓存损坏/下载中断。解决办法：

```powershell
# 删除损坏缓存后重新下载（约 130MB，需网络）
Remove-Item -Recurse -Force "$env:USERPROFILE\.cache\huggingface\hub\models--BAAI--bge-small-zh-v1.5"
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-zh-v1.5')"
```

重启服务后健康检查应返回 `"embedding_model_ready": true`。

### Q2：文档状态一直是 failed

1. 查看文档详情中的 `error_message` 定位原因；
2. 常见原因：模型未就绪（见 Q1）、文件被删除/路径不存在、文件无可提取文本；
3. 修复后点击"重试"或调用重试接口重新入库。

### Q3：生产环境启动报错"禁止使用弱 SECRET_KEY"

这是安全校验生效。请在 .env 中设置 `SECRET_KEY` 为至少 32 位的随机字符串，并确认 `DEBUG=False`。

### Q4：评测任务一直 pending / 报"请先配置 LLM_API_KEY"

评测依赖 LLM 调用：确认 .env 中已配置 `LLM_API_KEY` 并重启服务；无 Key 时评测执行用例也会被跳过。

### Q5：前端跨域请求失败

设置 `CORS_ORIGINS` 为前端域名白名单（逗号分隔），如 `CORS_ORIGINS=https://rag.example.com`。

### Q6：上传文件报"不支持的文件类型"

当前支持 `pdf`、`docx`、`md`、`txt`；单个文件 ≤ 50MB。

### Q7：批量删除按钮无反应 / 提示失败

确认后端版本包含批量删除接口（`POST /documents/batch-delete`）；旧版本前端会自动回退为逐条删除。

### Q8：登录提示"登录失败次数过多，请稍后再试"

系统内置登录防爆破：同一账号 + IP 在 60 秒内连续失败 5 次会返回 429。等待窗口结束或确认密码正确后即可恢复；成功登录会清零计数。

---

## 11. 已知限制与后续计划

当前版本已知限制：

- 用户管理接口仅允许查看/修改本人信息（已修复全量用户列表泄露；后续可引入角色权限支持管理端）；
- 登录已内置失败限流（同一账号+IP 5 次/分钟，内存实现；多实例部署建议换用 Redis）；
- 混合检索的 BM25 索引按调用构建，超大知识库建议引入增量索引；
- 分块参数为全局配置，暂不支持按知识库单独设置；
- 尚未包含 Docker 部署与 CI。

规划中的后续工作（批次 D）：

- Docker / docker-compose 部署（应用 + 向量库卷 + 模型缓存卷）；
- GitHub Actions CI（自动跑测试）；
- README 重写与 Git 提交历史整理；
- 结构化日志与监控、角色权限。
