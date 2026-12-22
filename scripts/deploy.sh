#!/usr/bin/env bash
# =============================================================================
# 小禾宠物店 · 线上环境一键部署
#   客户侧 web       :8083
#   坐席工作台 workbench :8084
# 用法：./scripts/deploy.sh
# =============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

COMPOSE_FILE="docker-compose.prod.yml"

cyan() { printf "\033[36m[deploy]\033[0m %s\n" "$*"; }
green() { printf "\033[32m[ok]\033[0m %s\n" "$*"; }
red() { printf "\033[31m[error]\033[0m %s\n" "$*" >&2; }

if ! command -v docker >/dev/null 2>&1; then
  red "未检测到 docker，请先安装 Docker"
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  red "未检测到 docker compose（需要 Docker Compose v2）"
  exit 1
fi

if [ ! -f .env ]; then
  cp .env.example .env
  red "未找到 .env，已从 .env.example 生成，请先填写 ARK_API_KEY、JWT_SECRET、POSTGRES_PASSWORD 后重新执行"
  exit 1
fi

env_val() {
  local value
  value="$(grep -E "^$1=" .env 2>/dev/null | tail -n1 | cut -d= -f2- | tr -d '[:space:]' || true)"
  printf '%s' "$value"
}
WEB_PORT="$(env_val WEB_PORT)"; WEB_PORT="${WEB_PORT:-8083}"
WORKBENCH_PORT="$(env_val WORKBENCH_PORT)"; WORKBENCH_PORT="${WORKBENCH_PORT:-8084}"

if [ "$(env_val JWT_SECRET)" = "xiaoke-cs-dev-secret-change-me" ] || [ -z "$(env_val JWT_SECRET)" ]; then
  cyan "提示：.env 中的 JWT_SECRET 仍为开发默认值，线上建议修改为随机字符串"
fi
if [ "$(env_val POSTGRES_PASSWORD)" = "xiaoke" ] || [ -z "$(env_val POSTGRES_PASSWORD)" ]; then
  cyan "提示：.env 中的 POSTGRES_PASSWORD 仍为默认值，线上建议修改"
fi

cyan "构建并启动线上服务（docker compose -f ${COMPOSE_FILE} up -d --build）…"
docker compose -f "$COMPOSE_FILE" up -d --build

cyan "等待服务就绪…"
i=0
while [ "$i" -lt 90 ]; do
  if curl -fsS --max-time 2 "http://127.0.0.1:${WEB_PORT}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 2
  i=$((i + 1))
done
if ! curl -fsS --max-time 2 "http://127.0.0.1:${WEB_PORT}/api/health" >/dev/null 2>&1; then
  red "服务未在预期时间内就绪，请查看日志：docker compose -f ${COMPOSE_FILE} logs --tail=100"
  exit 1
fi

green "线上环境部署完成"
cat <<EOF

  客户端       http://<服务器IP>:${WEB_PORT}
  管理端       http://<服务器IP>:${WORKBENCH_PORT}
  健康检查     http://<服务器IP>:${WEB_PORT}/api/health

  首次部署如需填充演示/测试数据，请执行：./scripts/seed-data.sh
  查看日志：docker compose -f ${COMPOSE_FILE} logs -f
EOF
