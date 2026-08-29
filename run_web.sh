#!/usr/bin/env bash
set -e

cd "$(dirname "$0")"

echo "Starting LinkedIn Scraper Dashboard..."
echo "API: http://localhost:8000"
echo "Frontend dev: http://localhost:5173 (if running npm dev)"
echo ""

python3 -m uvicorn web.app:app --host 0.0.0.0 --port 8000 --reload
