#!/usr/bin/env bash
# Serve the built site locally (static files only - no Python/WASM on the server side).
# Usage: bash scripts/run_local.sh [port]      default port: 8000
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${1:-8000}"
SITE="$ROOT/site"

if [ ! -f "$SITE/index.html" ]; then
    echo "site/index.html not found. Run 'bash scripts/build_web.sh' first." >&2
    exit 1
fi

echo "Happy Bird web build: http://localhost:${PORT}/"
echo "Press Ctrl+C to stop."
echo "(Serving $SITE with Python's static http.server. Any static web server works too.)"
cd "$SITE"
exec python3 -m http.server "$PORT" --bind 0.0.0.0
