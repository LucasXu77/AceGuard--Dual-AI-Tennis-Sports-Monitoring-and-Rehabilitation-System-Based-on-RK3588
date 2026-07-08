#!/usr/bin/env bash
# ============================================================
#  ELF Tennis Fusion â€?One-Click Launcher for RK3588
#  Usage:  bash start.sh              (desktop UI mode)
#          bash start.sh --web         (web-only, no PyQt5)
#          bash start.sh --kiosk       (fullscreen desktop)
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"
# --- Kill any old instances first ---
pkill -f "flask_server.py" 2>/dev/null || true
pkill -f "app.py" 2>/dev/null || true
sleep 1
fuser -k 5001/tcp 2>/dev/null || true
fuser -k 8080/tcp 2>/dev/null || true
sleep 1

# --- Color helpers ---
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
ok()  { echo -e "${GREEN}[OK]${NC} $1"; }
warn(){ echo -e "${YELLOW}[WARN]${NC} $1"; }
fail(){ echo -e "${RED}[FAIL]${NC} $1"; }
info(){ echo -e "${CYAN}[INFO]${NC} $1"; }

# --- Trap cleanup ---
cleanup() {
    echo ""
    info "Shutting down..."
    [ -n "$RKLLM_PID" ] && kill $RKLLM_PID 2>/dev/null
    [ -n "$FLASK_PID" ]  && kill $FLASK_PID 2>/dev/null
    exit 0
}
trap cleanup SIGINT SIGTERM EXIT

echo "============================================"
echo "  ELF Tennis Fusion â€?IMU + Vision + AI Coach"
echo "============================================"
echo ""

# ===== 1. Pre-flight checks =====
info "Pre-flight checks..."

# Camera
if [ -e "/dev/video11" ]; then
    ok "Camera: /dev/video11"
elif [ -e "/dev/video0" ]; then
    ok "Camera: /dev/video0 (fallback)"
else
    warn "No camera device found â€?recording will fail"
fi

# Bluetooth
if hciconfig hci0 up 2>/dev/null; then
    ok "Bluetooth: hci0 ready"
else
    warn "Bluetooth hci0 not available â€?BLE IMU will fail"
fi

# Check bleak / key deps
python3 -c "import flask, bleak, cv2, numpy" 2>/dev/null && ok "Python deps: OK" || {
    warn "Missing Python deps â€?run: pip3 install -r requirements.txt"
}

echo ""

# ===== 2. Start RKLLM Server (Qwen2-VL NPU) =====
info "Starting LLM engine..."

# Auto-find RKLLM model
RKLLM_CANDIDATES=(
    "/home/elf/models/Qwen2-VL-2B-Instruct_W8A8_RK3588.rkllm"
    "/home/elf/models/Qwen2-VL-2B-Instruct.rkllm"
    "/home/elf/rkllm_server/models/Qwen2-VL-2B-Instruct_W8A8_RK3588.rkllm"
)

RKLLM_MODEL=""
for candidate in "${RKLLM_CANDIDATES[@]}"; do
    if [ -f "$candidate" ]; then
        RKLLM_MODEL="$candidate"
        break
    fi
done

# Auto-find RKLLM server script
RKLLM_SERVER=""
for candidate in \
    "/home/elf/rkllm_server/flask_server.py" \
    "/home/elf/qwen2_vl/rknn-llm-main/examples/rkllm_server_demo/rkllm_server/flask_server.py" \
    "/home/elf/rkllm_server_demo/flask_server.py"; do
    if [ -f "$candidate" ]; then
        RKLLM_SERVER="$candidate"
        break
    fi
done

if [ -n "$RKLLM_MODEL" ] && [ -n "$RKLLM_SERVER" ]; then
    RKLLM_DIR="$(dirname "$(dirname "$RKLLM_SERVER")")"
    info "Launching RKLLM in: $RKLLM_DIR"
    
    # Use bash -c to ensure cd + LD_LIBRARY_PATH take effect inside the child
    bash -c "
        cd '$RKLLM_DIR'
        export LD_LIBRARY_PATH='./lib:/usr/lib:$LD_LIBRARY_PATH'
        exec python3 '$RKLLM_SERVER' \
            --rkllm_model_path '$RKLLM_MODEL' \
            --target_platform rk3588
    " < /dev/null > /tmp/rkllm.log 2>&1 &
    RKLLM_PID=$!
    
    ok "RKLLM Server starting (PID: $RKLLM_PID)"
    echo "       Model: $(basename "$RKLLM_MODEL")"
    echo "       Wait for model to load on NPU..."
    
    # Health-check loop: wait until RKLLM responds (max 60s)
    RKLLM_READY=0
    for i in $(seq 1 30); do
        sleep 2
        if curl -s -o /dev/null -w '%{http_code}' --connect-timeout 2 \
            http://127.0.0.1:8080/rkllm_chat 2>/dev/null | grep -q '200\|405\|404'; then
            ok "RKLLM Server ready (took ~$((i*2))s)"
            RKLLM_READY=1
            break
        fi
        if ! kill -0 $RKLLM_PID 2>/dev/null; then
            fail "RKLLM process died ¡ª check /tmp/rkllm.log"
            echo ""
            echo "=== Last 20 lines of /tmp/rkllm.log ==="
            tail -20 /tmp/rkllm.log 2>/dev/null
            echo "=== End log ==="
            break
        fi
        printf "."
    done
    echo ""
    
    if [ "$RKLLM_READY" = "0" ]; then
        warn "RKLLM may still be loading ¡ª AI chat will work once ready"
    fi
else
    if [ -z "$RKLLM_MODEL" ]; then
        warn "RKLLM model not found â€?AI Coach disabled"
        echo "       Place model at: /home/elf/models/Qwen2-VL-2B-Instruct_W8A8_RK3588.rkllm"
    fi
    if [ -z "$RKLLM_SERVER" ]; then
        warn "RKLLM server script not found â€?AI Coach disabled"
    fi
fi

sleep 3
echo ""

# ===== 3. Start Flask Fusion Backend =====
info "Starting Fusion backend (port 5001)..."
export LLM_BACKEND="${LLM_BACKEND:-auto}"
export LOCAL_LLM_URL="${LOCAL_LLM_URL:-http://127.0.0.1:8080/rkllm_chat}"

python3 "$SCRIPT_DIR/app.py" &
FLASK_PID=$!
sleep 12

# Verify Flask is alive
if kill -0 $FLASK_PID 2>/dev/null; then
    ok "Fusion server: http://localhost:5001"
else
    fail "Fusion server failed to start â€?check logs above"
    exit 1
fi

echo ""

# ===== 4. Launch Desktop UI =====
MODE="${1:-desktop}"
if [ "$MODE" = "--mcp" ]; then
    info "MCP mode: Flask + RKLLM + LLM Proxy (no UI)"

    # Start LLM proxy for PicoClaw (OpenAI-compatible -> RKLLM)
    info "Starting LLM proxy (port 8081)..."
    cd "$SCRIPT_DIR"
    nohup python3 llm_proxy.py > /tmp/llm_proxy.log 2>&1 &
    PROXY_PID=$!
    sleep 1
    if kill -0 $PROXY_PID 2>/dev/null; then
        ok "LLM Proxy: http://localhost:8081/v1"
    else
        warn "LLM Proxy failed to start"
    fi
    info "PicoClaw will spawn mcp_server.py via stdio"
    echo ""
    echo "============================================"
    info "Services running, ready for MCP connections"
    echo "  Flask:       http://localhost:5001"
    echo "  RKLLM:       http://localhost:8080"
    echo "  LLM Proxy:   http://localhost:8081/v1"
    echo "  MCP Server:  spawn via: python3 elf_tennis_fusion/mcp_server.py"
    echo "============================================"
    echo ""
    echo "Add this to PicoClaw config (~/.picoclaw/config.yml):"
    echo ""
    echo "mcp_servers:"
    echo "  tennis-coach:"
    echo "    command: python3"
    echo "    args: [/home/elf/elf_tennis_fusion/mcp_server.py]"
    echo "    cwd: /home/elf/elf_tennis_fusion"
    echo ""
    wait $FLASK_PID
fi
if [ "$MODE" = "--web" ]; then
    echo "============================================"
    info "Web-only mode â€?open: http://localhost:5001"
    echo "============================================"
    # Keep alive until Ctrl+C
    wait $FLASK_PID
else
    info "Launching desktop UI..."
    sleep 1

    EXTRA_ARGS=""
    [ "$MODE" = "--kiosk" ] && EXTRA_ARGS="--kiosk"

    DISPLAY="${DISPLAY:-:1}" python3 "$SCRIPT_DIR/main_ui.py" $EXTRA_ARGS

    info "UI closed."
fi