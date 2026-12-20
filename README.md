# 小禾宠物店 · 电商客服系统

面向电商店铺「小禾宠物店」的客服系统：客户通过 PC / H5 咨询，AI 客服「小禾」与人工坐席协同处理订单、物流、售后和商品咨询。

- 客户侧（PC 三栏 / H5 单栏）：`web/`（React + TypeScript + Vite）
- 坐席工作台：`workbench/`（React + TypeScript + Vite）
- 后端服务：`backend/`（FastAPI + SQLAlchemy + LangGraph + Redis + WebSocket）
- MCP 工具集：`mcp-server/`（Python MCP SDK + Streamable HTTP，封装商品/订单/物流/优惠券/售后/知识检索）
- 数据库：PostgreSQL 16 + pgvector；缓存/队列/广播：Redis

设计决议记录见 `CONTEXT.md` 与 `docs/adr/`。

## 快速启动

### 方式一：docker-compose 一键启动全栈

```bash
cp .env.example .env
# 可选：填入火山方舟密钥；不填则自动启用内置规则假模型，离线也能跑通全部演示流程
# ARK_API_KEY=...

docker compose up -d --build
```

| 服务 | 地址 |
| --- | --- |
| 客户侧（PC / H5） | http://localhost:8080 |
| 坐席工作台 | http://localhost:8081 |
| 后端 API | http://localhost:8000 （健康检查 `/api/health`） |
| MCP 工具服务 | http://localhost:8001/mcp |
| PostgreSQL(pgvector) | localhost:5432 |
| Redis | localhost:6379 |

首次启动会自动执行 Alembic 迁移与种子脚本（登录页也会显示演示账号提示）。

### 方式二：本地开发

一键启动（推荐）：

```bash
./scripts/start.sh
```

脚本会依次完成：启动 db/redis 容器（若未运行）→ 首次自动安装 Python/Node 依赖 → 迁移与种子 → 启动 MCP(8001)、后端(8000)、客户侧(5173)、坐席工作台(5174)，并等待健康检查通过。按 `Ctrl+C` 会同时停止由脚本启动的进程；相关日志输出在 `.logs/`。

也可以按下面步骤手动分别启动：

1. 只启动基础设施：

```bash
docker compose up -d db redis
```

2. 后端（端口 8000）：

```bash
cd backend
uv venv --python 3.12 .venv && source .venv/bin/activate   # 或复用已有 Python 3.11+
pip install -r requirements-dev.txt
cp ../.env.example ../.env   # 按需修改
alembic upgrade head
python -m scripts.seed
uvicorn app.main:app --reload --port 8000
```

3. MCP 服务（端口 8001，需先于后端启动）：

```bash
cd mcp-server
uv venv --python 3.12 .venv && source .venv/bin/activate
pip install -r requirements.txt
python server.py
```

4. 前端（端口 5173 / 5174，已配置代理到 8000）：

```bash
cd web && npm install && npm run dev
cd workbench && npm install && npm run dev
```

## 演示账号

| 角色 | 账号 | 密码 | 入口 |
| --- | --- | --- | --- |
| 客户「林同学」 | `lin` | `demo1234` | 客户侧（5173 / 8080） |
| 坐席「小林」 | `xiaolin` | `demo1234` | 坐席工作台（5174 / 8081） |
| 坐席「周周」 | `xiaozhou` | `demo1234` | 坐席工作台 |
| 坐席「陈晨」 | `xiaochen` | `demo1234` | 坐席工作台 |

种子数据：**100 个 SPU / 200 个 SKU**，覆盖主粮、零食、日用、玩具、宠物出行、清洁护理、窝垫家具、食具饮水 8 个品类（含核心演示商品：轻行犬用胸背带、鲜鸡全价成猫粮、深海鱼全价幼猫粮、冻干鸡肉粒零食、豆腐猫砂 · 原味除臭、逗猫棒玩具套装、轻行反光牵引绳）；订单尾号 7603（已签收）、3892（运输中，顺丰物流 4 条轨迹）；知识库包含各商品说明、尺码指南、退换货规则、活动规则、FAQ。

## 演示路径（验收清单）

1. 客户 `lin` 登录 → H5 单栏 / PC 三栏首页（服务入口、最近订单、大家都在问、快捷问题）。
2. 商品咨询：「狗狗胸围 45 cm，胸背带选什么码？有优惠吗？」→ 商品卡片（M 码、券后价 ¥109）；点「领券」→ 按钮变为已领取；尺码表 / 活动规则 / 商品详情弹窗。
3. 物流查询：「我的猫粮到哪儿了？」→ 物流卡片 + 完整物流弹窗。
4. 换货：「胸背带偏小，想换 M 码」→ 换货确认卡片 → 「修改信息」可改尺码/原因 → 「确认提交申请」→ 生成售后单（SH 编号）、订单变「售后中」，可查看售后进度。
5. 转人工：点击右上角「转人工」或输入“转人工” → 排队位次实时更新，可继续留言 / 取消排队；坐席在 5174/8081 登录、切换「在线」→ 队列点击「接入」→ 双方收到系统提示，坐席右侧可见 AI 交接摘要与订单/售后上下文 → 互发消息 → 「结束会话」回落 AI 接待。
6. RAG：猫粮保存、换货规则、活动规则等问题由知识库检索支撑。
7. 历史会话切换、PC/H5 响应式布局；`docker compose up` 一键启动；后端 `pytest` 通过。

## AI 配置

`.env` 关键项：

```bash
ARK_API_KEY=                  # 火山方舟密钥；为空时自动退化为内置规则假模型
ARK_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
ARK_CHAT_MODEL=doubao-seed-2-1-lite-260915   # 需为方舟账号已开通的模型 ID（或 ep- 接入点 ID）
ARK_EMBEDDING_MODEL=doubao-embedding-large-text-250515   # 未开通时会自动回退本地哈希向量
EMBEDDING_DIM=2048            # 需与 embedding 模型实际维度一致；更改后需重建库并重新 seed
AI_FAKE=0                     # 置 1 强制使用规则假模型
```

> 切换 `EMBEDDING_DIM` 或更换 embedding 模型后，请重建数据库（`docker compose down -v` 或清库）再启动，种子脚本会按新维度重新写入向量。

### Langfuse 可观测性（可选）

接入本机已有的 Langfuse 栈（默认 `http://localhost:3000`），在栈内使用本项目专用项目 `xiaoke-cs` 追踪真实模型对话链：

```bash
LANGFUSE_ENABLED=true
LANGFUSE_HOST=http://localhost:3000
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
```

- 在 Langfuse 控制台为 `xiaoke-cs` 项目单独创建 API Key 填入 `.env`，不要复用同栈中其他项目的密钥。
- 每轮客户消息（以及确认卡片的恢复执行）生成一条 Trace：`session_id` = 会话 ID，`user_id` = 客户 ID，带 `env:local`、`model:<模型ID>` 标签和 `customer_id`、`turn_kind`、`user_text` 元数据；Trace 下记录 LLM 输入输出、延迟、token 用量与工具调用（经 LangChain `CallbackHandler`）。
- 只在 `LANGFUSE_ENABLED=true`、密钥齐全且使用真实模型时启用；假模型、`pytest` 与种子脚本不依赖 Langfuse。未配置、服务不可用或鉴权失败时启动日志告警并静默降级，不影响对话。
- `scripts/start.sh` 会在检测到本机 `jxc-langfuse-*` 容器且 `:3000` 未运行时自动拉起它们；没有该容器则跳过启动。
- docker-compose 部署时容器内访问宿主机 Langfuse 可将 `LANGFUSE_HOST` 设为 `http://host.docker.internal:3000`。
- 开发演示环境保留完整对话内容（不脱敏），仅做追踪，不使用 Prompt Management、评测或反馈打分。

## 测试

```bash
cd backend
source .venv/bin/activate
pytest
```

测试默认使用独立测试库 `xiaoke_cs_test`（自动创建）与 Redis DB 1，通过 `AI_FAKE=1` 使用规则假模型与哈希向量，不依赖外部网络；测试会自动在 8011 端口拉起一个指向测试库的临时 MCP 服务。需本地 PostgreSQL（含 pgvector 扩展，`docker compose up -d db redis` 即可）与 Redis 可用。

## 目录结构

```
backend/        FastAPI 服务：认证、会话、订单/券接口、WS、转人工队列、LangGraph 编排、种子与迁移
mcp-server/     MCP 工具服务：search_products / list_orders / get_logistics / create_aftersale / claim_coupon / search_knowledge ...
web/            客户侧 React 应用（响应式适配 PC 三栏与 H5）
workbench/      坐席工作台 React 应用（队列、接入、聊天、交接摘要与订单上下文）
docker/         本地 Postgres+pgvector 构建镜像
CONTEXT.md      领域术语表
docs/adr/       架构决策记录
```
