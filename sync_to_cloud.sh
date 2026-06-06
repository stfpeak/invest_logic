#!/bin/bash
#
# 增量同步到云服务器 — 涨停热点推演系统
#
# 用法:
#   ./sync_to_cloud.sh           # 同步文件并重启服务
#   ./sync_to_cloud.sh --dry-run  # 预览变更
#   ./sync_to_cloud.sh --sync-only # 仅同步文件，不重启服务
#
set -euo pipefail

REMOTE_USER="ubuntu"
REMOTE_HOST="106.53.189.86"
REMOTE_PORT="8080"
REMOTE_BASE="/home/ubuntu/invest/invest_logic"
REMOTE_DIR="${REMOTE_BASE}/invest_logic"
SSH_PASS="Dafeng@1010"

# 服务单元文件（部署时上传到此路径）
SERVICE_SRC="invest.service"
SERVICE_DST="/etc/systemd/system/invest.service"
SERVICE_NAME="invest"

# 使用 sshpass 进行免交互登录
export SSHPASS="${SSH_PASS}"
RSYNC_RSH="sshpass -e ssh"
SSH_CMD="sshpass -e ssh"
SCP_CMD="sshpass -e scp"

# 解析参数
DRY_RUN=false
SYNC_ONLY=false
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=true ;;
    --sync-only) SYNC_ONLY=true ;;
  esac
done

RSYNC_OPTS="-avz --delete"
RSYNC_EXCLUDES=(
  --exclude="__pycache__/"
  --exclude=".claude/"
  --exclude=".DS_Store"
)
if $DRY_RUN; then
  RSYNC_OPTS="${RSYNC_OPTS} --dry-run"
fi

echo "========================================"
echo "  涨停热点推演系统 - 云同步"
echo "  目标: ${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}"
echo "  端口: ${REMOTE_PORT}"
echo "  Dry-Run: ${DRY_RUN}"
echo "  Sync-Only: ${SYNC_ONLY}"
echo "========================================"
echo ""

# ── 第1步: 同步文件 ──
echo ">>> [1/3] 同步 Python 文件和数据..."
rsync ${RSYNC_OPTS} \
  --rsh="sshpass -e ssh" \
  "${RSYNC_EXCLUDES[@]}" \
  --include="*.py" \
  --include="concept/" \
  --include="limit_data/" \
  --include="ztfp/" \
  --include="trade_calendar_2026.json" \
  --exclude="*" \
  ./ \
  "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}/"

echo ""
echo ">>> [2/3] 同步完整目录结构 (concept, limit_data, ztfp)..."
rsync ${RSYNC_OPTS} \
  --rsh="sshpass -e ssh" \
  "${RSYNC_EXCLUDES[@]}" \
  ./concept/ \
  "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}/concept/"

rsync ${RSYNC_OPTS} \
  --rsh="sshpass -e ssh" \
  "${RSYNC_EXCLUDES[@]}" \
  ./limit_data/ \
  "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}/limit_data/"

rsync ${RSYNC_OPTS} \
  --rsh="sshpass -e ssh" \
  "${RSYNC_EXCLUDES[@]}" \
  ./ztfp/ \
  "${REMOTE_USER}@${REMOTE_HOST}:${REMOTE_DIR}/ztfp/"

if $DRY_RUN; then
  echo ""
  echo "[预览模式] 未执行实际变更。"
  echo "若确认无误，去掉 --dry-run 重新执行。"
  exit 0
fi

# ── 第2步: 上传 systemd 服务单元（首次部署） ──
echo ""
echo ">>> [3/3] 部署 systemd 服务..."

# 检查服务是否已存在
if ${SSH_CMD} "${REMOTE_USER}@${REMOTE_HOST}" "systemctl is-enabled ${SERVICE_NAME} &>/dev/null"; then
  echo "  服务 ${SERVICE_NAME} 已存在，跳过服务单元安装。"
else
  echo "  首次部署 — 安装服务单元..."
  # 确保远程基础目录存在
  ${SSH_CMD} "${REMOTE_USER}@${REMOTE_HOST}" "mkdir -p ${REMOTE_BASE}"
  # scp 上传服务单元
  ${SCP_CMD} "${SERVICE_SRC}" "${REMOTE_USER}@${REMOTE_HOST}:/tmp/${SERVICE_NAME}.service"
  ${SSH_CMD} "${REMOTE_USER}@${REMOTE_HOST}" "sudo mv /tmp/${SERVICE_NAME}.service ${SERVICE_DST} && sudo systemctl daemon-reload && sudo systemctl enable ${SERVICE_NAME}"
  echo "  服务单元已安装并启用。"
fi

# ── 第3步: 重启服务 ──
if $SYNC_ONLY; then
  echo ""
  echo "[sync-only] 文件已同步，跳过服务重启。"
  echo "如需重启服务: ${SSH_CMD} ${REMOTE_USER}@${REMOTE_HOST} 'sudo systemctl restart ${SERVICE_NAME}'"
  exit 0
fi

echo "  重启服务 ${SERVICE_NAME}..."
${SSH_CMD} "${REMOTE_USER}@${REMOTE_HOST}" "sudo systemctl restart ${SERVICE_NAME}"
echo "  服务已重启。"

# ── 验证 ──
echo ""
echo "========================================"
echo "  ✓ 同步完成!"
echo "  服务状态:"
${SSH_CMD} "${REMOTE_USER}@${REMOTE_HOST}" "systemctl status ${SERVICE_NAME} --no-pager | head -20"
echo ""
echo "  查看日志: ${SSH_CMD} ${REMOTE_USER}@${REMOTE_HOST} 'journalctl -u ${SERVICE_NAME} -f'"
echo "  浏览器打开: http://${REMOTE_HOST}:${REMOTE_PORT}/"
echo "========================================"
