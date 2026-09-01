#!/usr/bin/env bash
set -euo pipefail

PORT="${PORT:-8000}"

echo "=== revin — starting app + cloudflare tunnel ==="

# Check cloudflared is installed
if ! command -v cloudflared &>/dev/null; then
  echo "cloudflared not found. Install it:"
  echo "  macOS: brew install cloudflare/cloudflare/cloudflared"
  echo "  Linux: curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o /usr/local/bin/cloudflared && chmod +x /usr/local/bin/cloudflared"
  exit 1
fi

# Check storage_state.json exists
if [ ! -f storage_state.json ]; then
  echo "storage_state.json not found. Running login first..."
  python server.py login
fi

# Start the FastAPI server in background
echo "[1/2] Starting FastAPI server on port $PORT..."
python -m uvicorn web:app --host 127.0.0.1 --port "$PORT" &
APP_PID=$!
sleep 2

# Start cloudflare named tunnel
echo "[2/2] Starting Cloudflare tunnel (revin.deepammali.xyz)..."
echo ""
echo "=== Your API is live at: https://revin.deepammali.xyz ==="
echo ""
cloudflared tunnel run revin &
TUNNEL_PID=$!

# Cleanup on exit
cleanup() {
  echo ""
  echo "Shutting down..."
  kill "$APP_PID" 2>/dev/null || true
  kill "$TUNNEL_PID" 2>/dev/null || true
  wait "$APP_PID" 2>/dev/null || true
  wait "$TUNNEL_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

wait
