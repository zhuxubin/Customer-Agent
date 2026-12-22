#!/usr/bin/env bash
# =============================================================================
# 小禾宠物店 · 一键填充测试数据
#   幂等：库中已有数据时跳过；加 --reset 清空重建
# 用法：
#   ./scripts/seed-data.sh            # 填充测试数据
#   ./scripts/seed-data.sh --reset    # 清空现有数据后重新填充
# =============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

COMPOSE_FILE="docker-compose.prod.yml"

cyan() { printf "\033[36m[seed]\033[0m %s\n" "$*"; }
green() { printf "\033[32m[ok]\033[0m %s\n" "$*"; }
red() { printf "\033[31m[error]\033[0m %s\n" "$*" >&2; }

FORCE_RESEED=0
for arg in "$@"; do
  case "$arg" in
    --reset|-f) FORCE_RESEED=1 ;;
    -h|--help)
      echo "用法: $0 [--reset]"
      echo "  --reset  清空现有数据后重新填充测试数据（FORCE_RESEED=1）"
      exit 0
      ;;
    *)
      red "未知参数：$arg（可用 --reset）"
      exit 1
      ;;
  esac
done

# 优先在已运行的线上 backend 容器内执行（数据库/依赖已就绪）
if command -v docker >/dev/null 2>&1 \
  && docker compose -f "$COMPOSE_FILE" ps --status running --services 2>/dev/null | grep -qx backend; then
  cyan "在线上 backend 容器内执行种子脚本（FORCE_RESEED=${FORCE_RESEED}）…"
  docker compose -f "$COMPOSE_FILE" exec -T -e FORCE_RESEED="$FORCE_RESEED" backend python -m scripts.seed
  green "测试数据填充完成"
  exit 0
fi

# 回退到本地 Python 环境
if [ -x backend/.venv/bin/python ]; then
  PY=backend/.venv/bin/python
elif command -v python3 >/dev/null 2>&1; then
  PY=python3
else
  red "未找到可用的 Python，且线上容器未运行；请先执行 ./scripts/deploy.sh"
  exit 1
fi

cyan "在本地环境执行种子脚本（FORCE_RESEED=${FORCE_RESEED}）…"
(cd backend && FORCE_RESEED="$FORCE_RESEED" "$ROOT_DIR/$PY" -m scripts.seed)
green "测试数据填充完成"
