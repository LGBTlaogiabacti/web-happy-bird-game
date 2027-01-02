# Build Instructions — Happy Bird v2.10.0 Web Edition

Everything needed to rebuild and deploy the v2.10.0 site lives in `output/web/v2.10.0/`.
> This file is inside `output/web/v2.10.0/`; all commands below assume that directory is the project root.
The build is a single shell script; no Node.js or bundler is required.

## 1. Requirements

- Linux or macOS shell with `bash`, `python3`, `venv`, `zip` and `tar`.
- Network access the first time Pygbag is installed (to `pip install
  pygbag==0.9.3` into `.venv-pygbag/`), **or** an existing Pygbag 0.9.3
  executable passed via the `PYGBAG` environment variable:
  ```bash
  PYGBAG=/path/to/venv/bin/pygbag bash scripts/build_web.sh
  ```
- The vendored runtime must be present at `vendor/pygbag-0.9.3/`:
  `pythons.js`, `empty.ogg`, `cpythonrc.py`, `cpython312/main.{js,wasm,data}`
  and `licenses/`. It is committed in this repository; the build does not
  download it.
- For the optional browser tests: Python with `selenium`, Firefox and
  geckodriver.

## 2. Build the static site and release zip

```bash
cd output/web/v2.10.0
bash scripts/build_web.sh
```

What the script does:

1. Finds Pygbag (`$PYGBAG`, `.venv-pygbag/bin/pygbag`, or `pygbag` on
   `PATH`); if none is found it creates `.venv-pygbag` and installs
   `pygbag==0.9.3`.
2. Cleans caches, desktop saves and duplicate WAV files from `game/`, and
   removes the previous `game/build/` directory.
3. Runs Pygbag with:
   - `--build --app_name happybird --title "Happy Bird"`
   - `--width 400 --height 600 --package org.happybird.web.v2100`
   - `--icon game/favicon.png`
   - `--template templates/happybird.tmpl`
   - `--cdn ./pygbag/` (self-hosted runtime, no external CDN)
   - logs to `build.log`
4. Verifies `index.html`, `game.apk`, `game.tar.gz`, `favicon.png` were
   produced, then assembles `site/`:
   - copies `game/build/web/` (Pygbag output)
   - adds `logo.png` from `templates/`
   - copies `vendor/pygbag-0.9.3/` to `site/pygbag/`
   - copies runtime licenses to `site/third_party/`
   - copies `site_templates/_headers`, `robots.txt` and
     `THIRD_PARTY_NOTICES.md`
5. Runs sanity checks: required files are non-empty, no unrendered
   `{{cookiecutter.*}}` placeholders remain, and `index.html` has no external
   `<script src="http...">` references.
6. Zips the **contents** of `site/` into `HappyBird_Web_v2.10.0.zip` (so
   `index.html` is at the zip root).

Outputs:

| Path | Size (approx.) | Purpose |
| --- | --- | --- |
| `game/build/web/` | 7–8 MB | Raw Pygbag output (intermediate) |
| `site/` | 28 MB | Complete static site; deploy this folder or its contents |
| `HappyBird_Web_v2.10.0.zip` | 17 MB | Release archive of `site/` contents |
| `build.log` | small | Pygbag build log |

`game/build/`, `build.log`, `.venv-pygbag/` and the release zip are listed in
`.gitignore`.

## 3. Run locally

```bash
cd output/web/v2.10.0
bash scripts/run_local.sh 8000        # or any port; default is 8000
# open http://localhost:8000/
```

`run_local.sh` serves `site/` with Python's static `http.server`. Do not open
`index.html` via `file://` — browsers block WASM/archive fetches there. Any
static server works, e.g. `npx serve site`, `caddy file-server`, nginx.

## 4. Updating the vendored runtime

`vendor/pygbag-0.9.3/` contains the Pygbag CDN 0.9.3 files:

- `pythons.js`, `empty.ogg`, `cpythonrc.py`
- `cpython312/main.js`, `main.wasm`, `main.data`
- `licenses/` (Pygbag, Python, pygame-ce, SDL)

Local modification: `pythons.js` global `error`/`unhandledrejection` handlers
call `showHappyBirdError` with an `alert()` fallback so runtime failures are
shown on the page error screen. This is documented in
`site_templates/THIRD_PARTY_NOTICES.md`. If you replace the runtime with
another Pygbag version, re-apply or re-verify that patch, refresh the license
files, and rebuild.

## 5. Deploy

### Netlify

- **Git integration:** connect the repository; `netlify.toml` sets
  `publish = "site"` and no build command is needed because `site/` is
  committed prebuilt. Cache/MIME headers come from `site/_headers`.
- **Manual:** drag `site/` or the unzipped release archive into Netlify Drop,
  or run:
  ```bash
  npx netlify-cli deploy --dir=site --prod
  ```

### GitHub Pages

The repository already publishes the site from a `gh-pages` branch that
contains exactly the contents of `site/` at its root:
<https://lgbtlaogiabacti.github.io/web-happy-bird-game/>.

- **Branch method:** publish the contents of `site/` to a `gh-pages` branch
  and set Settings → Pages → Source to that branch (root). In this repository
  that is produced with:
  ```bash
  git subtree split --prefix=site -b gh-pages
  git push origin gh-pages
  ```

> The published `gh-pages` branch now hosts all versions: v2.4.1 at the
> root, each newer version under `v<ver>/` and a landing page at
> `/versions.html`. To update a version, replace that version's folder in a
> checkout of `gh-pages` with the contents of its `site/` (or use a
> `gh-pages` worktree and copy `site-multiversion/` over it). The single-
> version instructions above still apply when hosting one version on its own.
- **Actions method:** add a workflow that checks out the repo and uploads
  `output/web/v2.10.0/site` with `actions/upload-pages-artifact`, then
  deploys with `actions/deploy-pages`.

### Any other static host

Upload the contents of `site/` (identical to the release zip contents) to the
web root. Ensure `.wasm` is served as `application/wasm` if your server is not
configured for it; the included `_headers` does this for Netlify/Cloudflare
Pages-style hosts. Do not rename `game.tar.gz`, `pygbag/` or `logo.png`.

## 6. Create a GitHub release with the zip

```bash
gh release create v2.10.0-web HappyBird_Web_v2.10.0.zip \
  --repo LGBTlaogiabacti/web-happy-bird-game \
  --title "Happy Bird v2.10.0 — Web Edition" \
  --notes "Static web build of Happy Bird v2.10.0 (Pygbag 0.9.3). Unzip and serve, or deploy to Netlify/GitHub Pages."
```

## 7. Optional verification

With a local server running (`bash scripts/run_local.sh 8766`):

- Serve `site/` and confirm `http://127.0.0.1:8766/` loads the start screen,
  starts after click/tap, and renders the menu.
- Browser tests used during development were run with Python Selenium +
  headless Firefox; see `TEST_REPORT.md` for the exact matrix, commands and
  results. Unit-check the scaling rule with:
  ```bash
  cd output/web/v2.10.0/game
  SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
    /path/to/python-with-pygame-ce -c "import main; print(main.Display.logical_size(390, 844))"
  # -> (400, 866)
  ```
