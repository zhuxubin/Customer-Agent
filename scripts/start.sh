#!/usr/bin/env bash
# =============================================================================
# 小禾宠物店 · 一键启动本地开发环境
#   PostgreSQL(pgvector) / Redis → MCP 工具服务 → 后端 → 客户侧 web → 坐席工作台
# 用法：./scripts/start.sh
#   Ctrl+C 会同时停止所有由本脚本启动的服务（已复用的外部进程不受影响）
# =============================================================================
set -uo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

LOG_DIR="$ROOT_DIR/.logs"
mkdir -p "$LOG_DIR"

MCP_PORT="${MCP_SERVER_PORT:-8001}"
BACKEND_PORT="${BACKEND_PORT:-8000}"
WEB_PORT=5173
WB_PORT=5174

PIDS=()

cyan() { printf "\033[36m[start]\033[0m %s\n" "$*"; }
green() { printf "\033[32m[ok]\033[0m %s\n" "$*"; }
red() { printf "\033[31m[error]\033[0m %s\n" "$*" >&2; }

port_up() { lsof -iTCP:"$1" -sTCP:LISTEN -n -P >/dev/null 2>&1; }

wait_port() {
  local port="$1" name="$2" limit="${3:-60}" i=0
  while [ "$i" -lt "$limit" ]; do
    if port_up "$port"; then return 0; fi
    sleep 1
    i=$((i + 1))
  done
  red "$name 未能在 ${limit}s 内监听端口 $port"
  return 1
}

wait_http() {
  local url="$1" name="$2" limit="${3:-60}" i=0
  while [ "$i" -lt "$limit" ]; do
    if curl -fsS --max-time 2 "$url" >/dev/null 2>&1; then return 0; fi
    sleep 1
    i=$((i + 1))
  done
  red "$name 健康检查失败：$url"
  return 1
}

cleanup() {
  trap - EXIT INT TERM
  if [ "${#PIDS[@]}" -gt 0 ]; then
    cyan "正在停止由本脚本启动的服务…"
    for pid in ${PIDS[@]+"${PIDS[@]}"}; do
      if kill -0 "$pid" >/dev/null 2>&1; then
        kill "$pid" >/dev/null 2>&1 || true
      fi
    done
    wait >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT INT TERM

# ---------------------------------------------------------------------------
# 1. .env 与基础设施
# ---------------------------------------------------------------------------
if [ ! -f .env ]; then
  cp .env.example .env
  cyan "已从 .env.example 生成 .env（如需真实模型，请填写 ARK_API_KEY 并将 AI_FAKE 设为 0）"
fi

if command -v docker >/dev/null 2>&1; then
  if ! port_up 5432 || ! port_up 6379; then
    cyan "启动 PostgreSQL(pgvector) 与 Redis 容器（docker compose up -d db redis）…"
    docker compose up -d db redis || { red "docker compose 启动失败"; exit 1; }
  fi
else
  cyan "未检测到 docker，跳过容器启动（假设本机 PostgreSQL/Redis 已运行）"
fi
wait_port 5432 "PostgreSQL" 60 || exit 1
wait_port 6379 "Redis" 60 || exit 1
green "PostgreSQL 与 Redis 已就绪"

# 可选：Langfuse 可观测性（复用本机 jxc-langfuse 容器；不可用时只告警，不影响启动）
start_langfuse() {
  local enabled host port i
  enabled="$(grep -E '^LANGFUSE_ENABLED=' .env 2>/dev/null | tail -n1 | cut -d= -f2- | tr -d '[:space:]')"
  host="$(grep -E '^LANGFUSE_HOST=' .env 2>/dev/null | tail -n1 | cut -d= -f2- | tr -d '[:space:]')"
  if [ "${enabled:-false}" != "true" ]; then
    return
  fi
  port=3000
  if [[ "$host" =~ :([0-9]+) ]]; then port="${BASH_REMATCH[1]}"; fi
  if port_up "$port"; then
    green "Langfuse 已在 :$port 运行，复用"
    return
  fi
  if command -v docker >/dev/null 2>&1 && docker inspect jxc-langfuse-web-1 >/dev/null 2>&1; then
    cyan "启动本机 Langfuse 容器（jxc-langfuse-*，:$port）…"
    docker start jxc-langfuse-postgres-1 jxc-langfuse-redis-1 jxc-langfuse-minio-1 \
      jxc-langfuse-clickhouse-1 jxc-langfuse-web-1 jxc-langfuse-worker-1 >/dev/null 2>&1 || true
    i=0
    while [ "$i" -lt 60 ]; do
      if curl -fsS --max-time 2 "${host%/}/api/public/health" >/dev/null 2>&1; then
        green "Langfuse 已就绪（${host}）"
        return
      fi
      sleep 1
      i=$((i + 1))
    done
    cyan "警告：Langfuse 未在预期时间内就绪，对话不受影响（追踪自动降级）"
  else
    cyan "未找到本机 Langfuse 容器，跳过启动（追踪自动降级；如需使用请配置 LANGFUSE_HOST 或关闭 LANGFUSE_ENABLED）"
  fi
}
start_langfuse

# ---------------------------------------------------------------------------
# 2. 依赖检查（首次运行时自动安装）
# ---------------------------------------------------------------------------
ensure_pyenv() {
  local dir="$1" req="$2"
  if [ ! -x "$dir/.venv/bin/python" ]; then
    cyan "首次运行：安装 $dir 依赖…"
    if command -v uv >/dev/null 2>&1; then
      (cd "$dir" && uv venv --python 3.12 .venv >/dev/null && uv pip install --python .venv/bin/python --index-url https://mirrors.aliyun.com/pypi/simple/ -r "$req" >/dev/null) || { red "$dir 依赖安装失败"; exit 1; }
    else
      (cd "$dir" && python3 -m venv .venv && .venv/bin/pip install -q -i https://mirrors.aliyun.com/pypi/simple/ -r "$req") || { red "$dir 依赖安装失败"; exit 1; }
    fi
  fi
}

ensure_node_modules() {
  local dir="$1"
  if [ ! -d "$dir/node_modules" ]; then
    cyan "首次运行：安装 $dir 前端依赖…"
    (cd "$dir" && npm config set registry https://registry.npmmirror.com >/dev/null 2>&1; npm install --no-audit --no-fund >/dev/null) || { red "$dir 前端依赖安装失败"; exit 1; }
  fi
}

ensure_pyenv "$ROOT_DIR/mcp-server" requirements.txt
ensure_pyenv "$ROOT_DIR/backend" requirements.txt
ensure_node_modules "$ROOT_DIR/web"
ensure_node_modules "$ROOT_DIR/workbench"

# ---------------------------------------------------------------------------
# 3. 数据库结构与种子数据（幂等）
# ---------------------------------------------------------------------------
cyan "检查数据库迁移与种子数据…"
(cd "$ROOT_DIR/backend" && .venv/bin/alembic upgrade head >/dev/null && .venv/bin/python -m scripts.seed >/dev/null) || { red "数据库迁移或种子数据失败，请检查 .env 中的 DATABASE_URL"; exit 1; }
green "数据库已就绪"

# ---------------------------------------------------------------------------
# 4. 启动各服务
# ---------------------------------------------------------------------------
start_mcp() {
  if port_up "$MCP_PORT"; then
    green "MCP 工具服务已在 :$MCP_PORT 运行，复用"
    return
  fi
  cyan "启动 MCP 工具服务 (:$MCP_PORT)…"
  (cd "$ROOT_DIR/mcp-server" && exec .venv/bin/python server.py) >"$LOG_DIR/mcp.log" 2>&1 &
  PIDS+=($!)
  wait_port "$MCP_PORT" "MCP 工具服务" 30 || { tail -n 20 "$LOG_DIR/mcp.log"; exit 1; }
  green "MCP 工具服务已就绪"
}

start_backend() {
  if port_up "$BACKEND_PORT"; then
    green "后端已在 :$BACKEND_PORT 运行，复用"
    return
  fi
  cyan "启动后端 (:$BACKEND_PORT)…"
  (cd "$ROOT_DIR/backend" && exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port "$BACKEND_PORT") >"$LOG_DIR/backend.log" 2>&1 &
  PIDS+=($!)
  wait_http "http://127.0.0.1:${BACKEND_PORT}/api/health" "后端" 45 || { tail -n 25 "$LOG_DIR/backend.log"; exit 1; }
  green "后端已就绪"
}

start_vite() {
  local dir="$1" port="$2" name="$3" log="$4"
  if port_up "$port"; then
    green "$name 已在 :$port 运行，复用"
    return
  fi
  cyan "启动 $name (:$port)…"
  (cd "$ROOT_DIR/$dir" && exec ./node_modules/.bin/vite --port "$port" --host) >"$log" 2>&1 &
  PIDS+=($!)
  wait_port "$port" "$name" 40 || { tail -n 20 "$log"; exit 1; }
  green "$name 已就绪"
}

start_mcp
start_backend
start_vite web "$WEB_PORT" "客户侧 web" "$LOG_DIR/web.log"
start_vite workbench "$WB_PORT" "坐席工作台" "$LOG_DIR/workbench.log"

echo
green "全部服务已启动（按 Ctrl+C 同时停止由本脚本启动的服务）"
cat <<EOF

  客户侧（PC / H5）   http://localhost:${WEB_PORT}       演示账号  lin / demo1234
  坐席工作台           http://localhost:${WB_PORT}       演示账号  xiaolin / demo1234
  后端 API             http://localhost:${BACKEND_PORT}  （健康检查 /api/health）
  MCP 工具服务         http://localhost:${MCP_PORT}/mcp
  Langfuse 控制台      http://localhost:3000 （可选，LANGFUSE_ENABLED=true 时启用）
  运行日志             ${LOG_DIR}/{mcp,backend,web,workbench}.log

  AI 模式由 .env 决定：未配置 ARK_API_KEY 时自动使用内置规则假模型。
EOF

if [ "${#PIDS[@]}" -gt 0 ]; then
  wait
fi
