#!/usr/bin/env bash
# Build Happy Bird v2.10.0 as a static browser game (Pygbag + Python/Pygame WASM).
#
# Inputs (all inside output/web):
#   game/                      web source copy (main.py + systems/ + data/ + assets/)
#   templates/happybird.tmpl   custom Pygbag page template (loading/start/error, full-viewport responsive canvas, fullscreen)
#   templates/logo.png         title logo rendered from the game's own pixel font
#   vendor/pygbag-0.9.3/       self-hosted Pygbag/CPython/Pygame WASM runtime
#
# Output:
#   game/build/web/            raw Pygbag output
#   site/                      complete static site, ready to upload / serve
#   HappyBird_Web_v2.10.0.zip   zip of site/ (index.html at the zip root)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYGBAG_VERSION="0.9.3"

find_pygbag() {
    if [ -n "${PYGBAG:-}" ] && [ -x "${PYGBAG}" ]; then echo "${PYGBAG}"; return 0; fi
    if [ -x "$ROOT/.venv-pygbag/bin/pygbag" ]; then echo "$ROOT/.venv-pygbag/bin/pygbag"; return 0; fi
    if command -v pygbag >/dev/null 2>&1; then command -v pygbag; return 0; fi
    return 1
}

PYGBAG_BIN="$(find_pygbag || true)"
if [ -z "${PYGBAG_BIN}" ]; then
    echo "[build] pygbag not found - creating $ROOT/.venv-pygbag and installing pygbag==${PYGBAG_VERSION}"
    python3 -m venv "$ROOT/.venv-pygbag"
    "$ROOT/.venv-pygbag/bin/python" -m pip install --quiet --upgrade pip
    "$ROOT/.venv-pygbag/bin/python" -m pip install --quiet "pygbag==${PYGBAG_VERSION}"
    PYGBAG_BIN="$ROOT/.venv-pygbag/bin/pygbag"
fi
echo "[build] using pygbag: $PYGBAG_BIN"

if [ ! -f "$ROOT/game/main.py" ]; then
    echo "[build] game/main.py is missing. Copy v2.10.0.py here as main.py first." >&2
    exit 1
fi
if [ ! -f "$ROOT/vendor/pygbag-0.9.3/pythons.js" ] || [ ! -f "$ROOT/vendor/pygbag-0.9.3/cpython312/main.wasm" ]; then
    echo "[build] vendor/pygbag-0.9.3 runtime is incomplete." >&2
    exit 1
fi

# Never ship caches or leftover desktop saves inside the APK/archive.
find "$ROOT/game" -type d -name '__pycache__' -prune -exec rm -rf {} +
find "$ROOT/game" -type f \( -name '*.pyc' -o -name 'happybird_save.json*' -o -name 'happybird_ghost.json*' -o -name '*.wav' \) -delete
rm -rf "$ROOT/game/build"

echo "[build] running pygbag ${PYGBAG_VERSION} ..."
"$PYGBAG_BIN" --build \
    --app_name happybird \
    --title "Happy Bird" \
    --width 400 --height 600 \
    --package org.happybird.web.v2100 \
    --icon "$ROOT/game/favicon.png" \
    --template "$ROOT/templates/happybird.tmpl" \
    --cdn "./pygbag/" \
    "$ROOT/game" > "$ROOT/build.log" 2>&1 || {
        echo "[build] pygbag failed; see $ROOT/build.log" >&2
        tail -n 30 "$ROOT/build.log" >&2
        exit 1
    }

for f in index.html game.apk game.tar.gz favicon.png; do
    if [ ! -f "$ROOT/game/build/web/$f" ]; then
        echo "[build] expected $f in game/build/web but it is missing" >&2
        exit 1
    fi
done
echo "[build] assembling site/ ..."
rm -rf "$ROOT/site"
mkdir -p "$ROOT/site"
cp -a "$ROOT/game/build/web/." "$ROOT/site/"
cp "$ROOT/templates/logo.png" "$ROOT/site/logo.png"
cp -a "$ROOT/vendor/pygbag-0.9.3" "$ROOT/site/pygbag"
mkdir -p "$ROOT/site/third_party"
cp -a "$ROOT/site/pygbag/licenses/." "$ROOT/site/third_party/"
rm -rf "$ROOT/site/pygbag/licenses"
cp "$ROOT/site_templates/_headers" "$ROOT/site/_headers"
cp "$ROOT/site_templates/robots.txt" "$ROOT/site/robots.txt"
cp "$ROOT/site_templates/THIRD_PARTY_NOTICES.md" "$ROOT/site/THIRD_PARTY_NOTICES.md"

# Sanity checks on the assembled site.
test -s "$ROOT/site/index.html"
test -s "$ROOT/site/game.tar.gz"
test -s "$ROOT/site/pygbag/pythons.js"
test -s "$ROOT/site/pygbag/empty.ogg"
test -s "$ROOT/site/pygbag/cpythonrc.py"
test -s "$ROOT/site/pygbag/cpython312/main.js"
test -s "$ROOT/site/pygbag/cpython312/main.wasm"
test -s "$ROOT/site/pygbag/cpython312/main.data"
if grep -q '{{cookiecutter\.' "$ROOT/site/index.html"; then
    echo "[build] unrendered template placeholders remain in index.html" >&2
    exit 1
fi
if grep -qE 'src="https?://' "$ROOT/site/index.html"; then
    echo "[build] index.html still references an external script; the build is meant to be self-contained" >&2
    exit 1
fi

echo "[build] packaging HappyBird_Web_v2.10.0.zip ..."
rm -f "$ROOT/HappyBird_Web_v2.10.0.zip"
( cd "$ROOT/site" && zip -q -r -9 "$ROOT/HappyBird_Web_v2.10.0.zip" . -x '*.DS_Store' )

echo "[build] done:"
echo "  site/                     $(du -sh "$ROOT/site" | cut -f1)"
echo "  HappyBird_Web_v2.10.0.zip  $(du -h "$ROOT/HappyBird_Web_v2.10.0.zip" | cut -f1)"
echo "  local preview: bash scripts/run_local.sh"
