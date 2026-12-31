#!/usr/bin/env bash
# ==============================================================================
# Network Manager v3.2 — Quick Deploy & Safe Upgrade Script (Ubuntu 22.04/24.04)
# Usage:
#   sudo bash deploy/install.sh [--dir /opt/network-manager] [--port 8091]
# ==============================================================================
set -euo pipefail

INSTALL_DIR="/opt/network-manager"
LISTEN_PORT="8091"
SERVICE_NAME="network-manager"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir)  INSTALL_DIR="$2"; shift 2 ;;
    --port) LISTEN_PORT="$2"; shift 2 ;;
    -h|--help)
      echo "Usage: sudo bash deploy/install.sh [--dir /opt/network-manager] [--port 8091]"
      exit 0 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

if [[ "${EUID}" -ne 0 ]]; then
  echo "[ERROR] Vui long chay bang quyen root: sudo bash deploy/install.sh"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [[ ! -f "${SRC_DIR}/app.py" || ! -d "${SRC_DIR}/static" || ! -d "${SRC_DIR}/pollers" ]]; then
  echo "[ERROR] Khong tim thay ma nguon Network Manager v3.2 tai: ${SRC_DIR}"
  exit 1
fi

echo "================================================================"
echo "  Network Manager v3.2 — Trien khai / Nang cap nhanh"
echo "  Source      : ${SRC_DIR}"
echo "  Install Dir : ${INSTALL_DIR}"
echo "  Listen Port : ${LISTEN_PORT}"
echo "================================================================"

echo "[1/6] Kiem tra & cai dat goi he thong (python3, snmp, curl)..."
MISSING_PKGS=()
command -v python3 >/dev/null 2>&1 || MISSING_PKGS+=("python3")
command -v snmpwalk >/dev/null 2>&1 || MISSING_PKGS+=("snmp")
command -v curl >/dev/null 2>&1 || MISSING_PKGS+=("curl")
if [[ ${#MISSING_PKGS[@]} -gt 0 ]]; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${MISSING_PKGS[@]}"
else
  echo "      Tat ca goi can thiet da san sang."
fi

echo "[2/6] Dung service cu (neu dang chay) & sao luu du lieu..."
if systemctl is-active --quiet "${SERVICE_NAME}.service" 2>/dev/null; then
  systemctl stop "${SERVICE_NAME}.service"
  echo "      Da dung ${SERVICE_NAME}.service"
fi

mkdir -p "${INSTALL_DIR}"
TS="$(date +%Y%m%d_%H%M%S)"
BACKUP_DIR="${INSTALL_DIR}/backups/pre_v32_${TS}"
NEED_BK=0
for f in switch_manager.db metrics.db app.py index.html; do
  [[ -f "${INSTALL_DIR}/${f}" ]] && NEED_BK=1
done

if [[ "${NEED_BK}" -eq 1 ]]; then
  mkdir -p "${BACKUP_DIR}"
  for f in switch_manager.db switch_manager.db-wal switch_manager.db-shm metrics.db metrics.db-wal metrics.db-shm app.py index.html; do
    [[ -f "${INSTALL_DIR}/${f}" ]] && cp -a "${INSTALL_DIR}/${f}" "${BACKUP_DIR}/"
  done
  echo "      Da sao luu DB & file cu vao: ${BACKUP_DIR}"
fi

echo "[3/6] Copy ma nguon modular v3.2 vao ${INSTALL_DIR}..."
rm -rf "${INSTALL_DIR}/pollers" "${INSTALL_DIR}/features" "${INSTALL_DIR}/static" "${INSTALL_DIR}/__pycache__"
cp -f "${SRC_DIR}/app.py" "${SRC_DIR}/db.py" "${SRC_DIR}/snmp_core.py" "${SRC_DIR}/metrics.py" "${INSTALL_DIR}/"
cp -a "${SRC_DIR}/pollers" "${SRC_DIR}/features" "${SRC_DIR}/static" "${INSTALL_DIR}/"
mkdir -p "${INSTALL_DIR}/deploy"
cp -a "${SRC_DIR}/deploy/install.sh" "${SRC_DIR}/deploy/network-manager.service" "${INSTALL_DIR}/deploy/"
[[ -f "${SRC_DIR}/README.md" ]] && cp -f "${SRC_DIR}/README.md" "${INSTALL_DIR}/"
[[ -f "${SRC_DIR}/CHANGELOG.md" ]] && cp -f "${SRC_DIR}/CHANGELOG.md" "${INSTALL_DIR}/"
chmod +x "${INSTALL_DIR}/app.py" "${INSTALL_DIR}/deploy/install.sh"
[[ -f "${INSTALL_DIR}/index.html" ]] && rm -f "${INSTALL_DIR}/index.html"

echo "[4/6] Kiem tra cu phap Python & khoi tao / danh Index CSDL..."
python3 -m py_compile \
  "${INSTALL_DIR}/app.py" \
  "${INSTALL_DIR}/db.py" \
  "${INSTALL_DIR}/snmp_core.py" \
  "${INSTALL_DIR}/metrics.py" \
  "${INSTALL_DIR}"/pollers/*.py \
  "${INSTALL_DIR}"/features/*.py

python3 -c "import sys; sys.path.insert(0,'${INSTALL_DIR}'); import db; db.init_db(); db.init_metrics_db(); print('      DB schema & v3.2 indexes OK!')"

echo "[5/6] Cau hinh systemd service (${SERVICE_NAME}.service)..."
cat > "/etc/systemd/system/${SERVICE_NAME}.service" <<EOF
[Unit]
Description=Network Manager v3.2 - Network Infrastructure Monitor (SNMP)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=${INSTALL_DIR}
Environment=SWM_HOST=0.0.0.0
Environment=SWM_PORT=${LISTEN_PORT}
Environment=PYTHONUNBUFFERED=1
ExecStart=/usr/bin/python3 ${INSTALL_DIR}/app.py
Restart=always
RestartSec=3
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable "${SERVICE_NAME}.service" >/dev/null 2>&1
systemctl restart "${SERVICE_NAME}.service"

echo "[6/6] Kiem tra trang thai & do toc do phan hoi..."
READY=0
for _ in $(seq 1 20); do
  if curl -fsS "http://127.0.0.1:${LISTEN_PORT}/api/overview" >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 0.5
done

if [[ "${READY}" -ne 1 ]]; then
  echo "[ERROR] Service chua phan hoi tren cong ${LISTEN_PORT}. Kiem tra log:"
  journalctl -u "${SERVICE_NAME}.service" -n 30 --no-pager
  exit 1
fi

echo ""
echo "================================================================"
echo "  TRIEN KHAI THANH CONG NETWORK MANAGER v3.2!"
echo "================================================================"
SERVER_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo "  URL truy cap : http://${SERVER_IP:-127.0.0.1}:${LISTEN_PORT}/"
echo "  Trang thai   : $(systemctl is-active ${SERVICE_NAME}.service)"
echo ""
echo "  Benchmark nhanh (Gzip):"
for ep in "/api/overview" "/api/dashboard/data?range=24h" "/api/metrics/top?kind=port_gb&range=24h&limit=10" "/api/settings" "/api/topology"; do
  printf "    %-48s " "${ep}"
  curl -s --compressed -o /dev/null -w "code=%{http_code} time=%{time_total}s size=%{size_download}B\n" "http://127.0.0.1:${LISTEN_PORT}${ep}"
done
echo ""
echo "  Luu y: Nhan Ctrl+F5 tren trinh duyet de tai giao dien v3.2 moi."
