#!/usr/bin/env bash
# Run the browser regression tests against the prebuilt site/ folder.
#
# Requirements:
#   - a Python with selenium installed (PYTHON_SELENIUM, default python3)
#   - Firefox + geckodriver (override with HB_FIREFOX / HB_GECKODRIVER)
#   - a Python with pygame-ce for the display-sizing unit test
#     (PYTHON_PYGAME; skipped if unset and the default python lacks pygame)
#
# Usage:
#   bash tests/run_all.sh
#   PYTHON_SELENIUM=/path/to/venv/bin/python PYTHON_PYGAME=/path/to/venv/bin/python \
#     bash tests/run_all.sh
#
# The script serves site/ on an ephemeral local port and a deliberately broken
# copy (top-level main.py raises) on a second port for the error-overlay test.
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON_SELENIUM:-python3}"
PYGAME_PY="${PYTHON_PYGAME:-$PY}"
PORT="${HB_TEST_PORT:-8866}"
BROKEN_PORT="${HB_TEST_BROKEN_PORT:-8867}"
SHOTS="${HB_SHOTS:-/tmp/hb_web_shots}"
export HB_SHOTS="$SHOTS"

if [ ! -f "$ROOT/site/index.html" ] || [ ! -f "$ROOT/site/game.tar.gz" ]; then
  echo "site/ is not built; run: bash scripts/build_web.sh" >&2
  exit 2
fi

TMP="$(mktemp -d)"
HEALTHY_PID=""
BROKEN_PID=""
cleanup() {
  [ -n "$HEALTHY_PID" ] && kill "$HEALTHY_PID" 2>/dev/null
  [ -n "$BROKEN_PID" ] && kill "$BROKEN_PID" 2>/dev/null
  rm -rf "$TMP"
}
trap cleanup EXIT

echo "== serving $ROOT/site on :$PORT =="
( cd "$ROOT/site" && exec python3 -m http.server "$PORT" --bind 127.0.0.1 ) >"$TMP/healthy.log" 2>&1 &
HEALTHY_PID=$!

echo "== building broken fixture on :$BROKEN_PORT =="
cp -a "$ROOT/site" "$TMP/broken_site"
mkdir -p "$TMP/broken_app"
tar xzf "$ROOT/site/game.tar.gz" -C "$TMP/broken_app"
cat > "$TMP/broken_app/assets/main.py" <<'PY'
# Temporary failure fixture used by tests/test_error.py (never shipped).
print('broken test game starting')
raise RuntimeError('simulated startup failure for error-overlay test')
PY
tar czf "$TMP/broken_site/game.tar.gz" -C "$TMP/broken_app" .
rm -f "$TMP/broken_site/game.apk"
( cd "$TMP/broken_site" && exec python3 -m http.server "$BROKEN_PORT" --bind 127.0.0.1 ) >"$TMP/broken.log" 2>&1 &
BROKEN_PID=$!

for _ in $(seq 1 50); do
  if curl -sf "http://127.0.0.1:$PORT/" >/dev/null && curl -sf "http://127.0.0.1:$BROKEN_PORT/" >/dev/null; then
    break
  fi
  sleep 0.1
done

export HB_URL="http://127.0.0.1:$PORT/"
export HB_BROKEN_URL="http://127.0.0.1:$BROKEN_PORT/"

RC=0
run() {
  local name="$1"; shift
  echo
  echo "===== $name ====="
  timeout 300 "$@" >"$SHOTS/$name.log" 2>&1
  local rc=$?
  echo "$name: exit $rc"
  tail -3 "$SHOTS/$name.log"
  if [ "$rc" -ne 0 ]; then
    echo "--- full log ($SHOTS/$name.log) ---"
    tail -30 "$SHOTS/$name.log"
    RC=1
  fi
}

mkdir -p "$SHOTS"
run unit_logical_size "$PYGAME_PY" "$ROOT/tests/unit_logical_size.py"
run test_smoke2 "$PY" "$ROOT/tests/test_smoke2.py"
run test_resize "$PY" "$ROOT/tests/test_resize.py"
run test_ui "$PY" "$ROOT/tests/test_ui.py"
run test_autopilot "$PY" "$ROOT/tests/test_autopilot.py"
run test_scaled "$PY" "$ROOT/tests/test_scaled.py"
run test_error "$PY" "$ROOT/tests/test_error.py"

echo
if [ "$RC" -eq 0 ]; then
  echo "ALL TESTS PASSED (logs and screenshots in $SHOTS)"
else
  echo "SOME TESTS FAILED (logs and screenshots in $SHOTS)"
fi
exit "$RC"
