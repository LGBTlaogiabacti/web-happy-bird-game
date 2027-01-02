# Happy Bird v2.10.0 — Web Edition

A faithful static-browser port of **Happy Bird v2.10.0**, built with
[Pygbag 0.9.3](https://github.com/pygame-web/pygbag) so the original
Python + Pygame (pygame-ce) game runs in the browser through WebAssembly.

- **Play online (GitHub Pages):** <https://lgbtlaogiabacti.github.io/web-happy-bird-game/v2.10.0/>
- **Source repository:** <https://github.com/LGBTlaogiabacti/web-happy-bird-game>
- **Release with downloadable zip:** <https://github.com/LGBTlaogiabacti/web-happy-bird-game/releases/tag/v2.10.0-web>

- **No game rewrite:** the v2.10.0 game code, assets, data tables and gameplay
  systems are reused; only the browser-facing I/O glue was adapted.
- **Looks and behaves like the desktop/Android app:** the canvas fills the
  whole viewport, the game UI stays centred, and it resizes/rotates freely
  between portrait and landscape with no letterbox bars. Viewports of at least
  400×600 use native 1:1 pixels (a larger window shows more world, exactly like
  resizing the desktop build); smaller viewports render to a virtual surface of
  at least 400×600 with the viewport's aspect ratio, then scale to the screen
  (the same idea as the Android `SCALED` build).
- **Self-contained static site:** the Pygbag/CPython/pygame-ce runtime is
  self-hosted under `site/pygbag/`; the page makes no external network requests
  at run time.
- **Browser saves:** progress is stored in `localStorage`, completely separate
  from the desktop save files in `v2.10.0/`.

| Wide desktop window | Portrait window |
| --- | --- |
| ![Ready screen in a wide window](docs/screenshots/web_menu_wide.png) | ![Ready screen in a portrait window](docs/screenshots/web_ready_portrait_window.png) |

## What is new in v2.10.0

- **Trophy Hall** — an achievement presentation release on top of v2.9.0; gameplay, physics, prices, balance, saves (`SAVE_VERSION` 5), unlock conditions, online content and signature checking are unchanged:
  - **Achievement Gallery:** replaces the old achievement list with a trophy room — a progress plaque, your finest medal, 15 themed halls plus an ALL HALLS overview, filters, a hall directory, mouse-wheel/drag scrolling and keyboard navigation, plus an exhibit detail view for every achievement showing its large medal, feat or clue, date earned, progress and reward. Opening the gallery from the start screen (`A` or the trophy icon) works in the browser; locked exhibits never reveal names or descriptions, and hidden halls show no artwork.
  - **158 original emblems and four medal designs:** one illustration for each achievement (`assets/achievements/emblems/`, 158 PNG files) and Bronze, Silver, Gold and Sapphire medals (`assets/achievements/medals/`, 10 PNG files including locked/padlock/seal art); the old "Platinum" rank is now called Sapphire. The art loads lazily on first gallery open and is cached.
  - **Unlock banner:** shows the achievement's own medal, moves queued unlocks along faster (`TOAST_HOLD_QUEUED`), and the in-flight banner is slimmer and stays above the score.
  - **Profile and History** use the same medals.
  - **Game Over fix:** the "+25 COINS" reward pills no longer overlap the run statistics; they appear below the XP bar / PLAY AGAIN button.
- All v2.9.0 Showtime, v2.8.2 Storefront, v2.8.1 Interface Refinement, v2.8.0 premium UI, v2.7.0 performance systems, v2.6.0 audio settings/loadout and v2.5.0 online-content code paths.
- v2.9.0 saves load unchanged (`SAVE_VERSION = 5`, no migration).
- **Online content downloader disabled on web:** `shop.online = None` on web; desktop/Android keep it enabled.
- **Performance tools bypassed on web:** `SaveWriter`, `FramePacer` and `request_fine_timer` are `None` inside `if IS_WEB:`; synchronous `localStorage` + async frame yielding.

| Achievement Gallery — v2.10.0 Trophy Hall (browser test) | Game Over — RUN STATS card (v2.10.0) |
| --- | --- |
| ![Achievement Gallery](docs/screenshots/web_achievements.png) | ![Game over with RUN STATS card](docs/screenshots/web_game_over.png) |

## Play locally

```bash
cd output/web/v2.10.0
bash scripts/run_local.sh 8000       # serves the prebuilt site/ folder
# open http://localhost:8000/
```

Any static web server works (nginx, Apache, `python3 -m http.server`,
GitHub Pages, Netlify, Cloudflare Pages, S3 + CDN, ...). Opening
`site/index.html` through `file://` is **not** supported by browsers for
WASM/fetch; always serve it over HTTP(S).

The first click/tap on the **Tap to Start** screen is required by browser
autoplay rules; that gesture unlocks Web Audio and starts the game. The first
visit downloads about 28 MB of runtime and game data (the browser HTTP-caches
it afterwards).

## Deploy

### Netlify (prebuilt, zero build command)

`netlify.toml` publishes `site/` as-is. Either connect the repository in
Netlify (publish directory `site`), or drag the `site/` folder / upload
`HappyBird_Web_v2.10.0.zip` in the Netlify UI. Cache/MIME headers are in
`site/_headers` (copied from `site_templates/_headers`).

### Any static host / GitHub Pages

Upload the **contents of `site/`** (or unzip `HappyBird_Web_v2.10.0.zip`) to the
web root. Keep the folder layout intact (`index.html`, `game.tar.gz`,
`logo.png`, `favicon.png`, `pygbag/...`). For GitHub Pages you can publish the
contents of `site/` from a `gh-pages` branch or a Pages workflow.

> `site/index.html` must not be cached aggressively. The bundled headers
> revalidate `index.html` and `game.tar.gz`, and cache the versioned `pygbag/`
> runtime for a year.

## Controls

| Input | Action |
| --- | --- |
| `Space`, `Up`, `W`, `Enter`, click or tap | Flap / confirm / restart |
| `P` or `Esc` | Pause / resume (3-2-1 countdown on resume) |
| `M` | Mute / unmute |
| `F11` or the **Enter Fullscreen** button on the start screen | Browser fullscreen |
| `C` / `Right`, `Left` | Next / previous unlocked bird on the ready screen |
| `L` | Open the Gameplay Items (loadout) stage on the ready screen when available |
| `A`, `H`, `S`, `T`, `U`, `G`, `B`, `I` | Achievements, History, Settings, Weather collection, Profile, Game Modes, Shop, Inventory |
| `F3` | FPS counter |
| Mouse wheel / drag | Scroll lists in shop, achievements, history, settings, weather and profile |

Keyboard, mouse and touch input are all active; mouse and touch coordinates
are mapped to logical game pixels on scaled small viewports. Page scrolling,
pinch-zoom, double-tap zoom and context menus are suppressed over the game.

## What is preserved from v2.10.0

- **Classic Mode** and **Power-Up Mode** (shields, power-ups, dynamic pipes,
  weather systems, random events, progression manager, combos, ghost/best
  replay) — original game logic and data are unchanged.
- **Weather** (all weather types, transitions, discoveries, collection,
  weather audio/visuals) and **random events**.
- **Showtime visuals**: Game Over RUN STATS card with count-up values, redesigned Magnet field/links/badge effects, and the start-screen weather row clear of the Profile button.
- **Trophy Hall (v2.10.0)**: Achievement Gallery with 158 emblems, four medal designs (Bronze, Silver, Gold, Sapphire), exhibit view, hall directory, filters, new unlock banner, Profile/History medals and the Game Over reward-pill placement fix.
- **Shop & Inventory**: redesigned Storefront with large cards, Spotlight/Featured, Daily/Weekly stock countdowns, Filters sheet, Inventory loadout showcase, redesigned buy dialog and daily reward; wallet currencies, catalogue, bundles, rotation, purchases, equipment, cosmetics, skins and trails.
- **Player profile**, XP/levels, ranks, titles, session history, run history,
  stats pages, achievements, hidden secrets/codes and **Settings**.
- **Audio**: OGG Vorbis assets plus synthesised cues and ambient loops, with
  master/power-up/weather volume settings and mute; SDL_mixer Web Audio output.
- **Menus, animation, pixel art, HUD, game-over flow, pause, restart**, and
  **save/load** including backup saves and ghost replay.

See [`WEB_COMPATIBILITY_REPORT.md`](WEB_COMPATIBILITY_REPORT.md) for the exact
list of browser-side changes and known differences.

## Saves in the browser

All persistence uses `localStorage` under the namespace
`happybird.v2.10.0:` (desktop saves are never read or written):

- `happybird.v2.10.0:happybird_save.json` and `.bak` — main profile, version 5
- `happybird.v2.10.0:happybird_ghost.json` and `.bak` — best-run replay
- `.corrupt*` / versioned migration backups when recovery is needed

The tab-blur/visibility handler flushes progress; durable writes (game over,
purchases, level-up, quit) refresh the `.bak` copy. A first launch creates a
fresh save.

## Project layout

```
output/web/v2.10.0/
├── game/                      web copy of v2.10.0 source + assets (adapted main.py)
├── templates/
│   ├── happybird.tmpl         custom Pygbag page shell (loading/start/error, responsive canvas, fullscreen)
│   └── logo.png               pixel-font logo
├── vendor/pygbag-0.9.3/       self-hosted Pygbag / CPython 3.12 / pygame-ce WASM runtime
├── site_templates/            _headers, robots.txt, THIRD_PARTY_NOTICES.md
├── scripts/
│   ├── build_web.sh           builds game.tar.gz/APK, assembles site/, creates zip
│   └── run_local.sh           local static preview
├── site/                      ready-to-deploy static site (28 MB)
├── HappyBird_Web_v2.10.0.zip   release archive of site/ (17 MB)
├── netlify.toml               Netlify publish configuration
├── tests/                     reproducible Selenium/browser tests + sizing unit test
├── docs/screenshots/          QA screenshots
├── README.md
├── PORTING_FEASIBILITY_REPORT.md
├── WEB_COMPATIBILITY_REPORT.md
├── BUILD_INSTRUCTIONS.md
└── TEST_REPORT.md
```

The original `v2.10.0/` source tree is untouched. The Android/Linux build
outputs previously under `android-build-lab/outputs` were moved to
`/home/kienlap/outputs`.

## Rebuild

```bash
cd output/web/v2.10.0
bash scripts/build_web.sh          # installs pygbag==0.9.3 in .venv-pygbag if needed
bash scripts/run_local.sh 8000
```

See [`BUILD_INSTRUCTIONS.md`](BUILD_INSTRUCTIONS.md) and
[`PORTING_FEASIBILITY_REPORT.md`](PORTING_FEASIBILITY_REPORT.md) for details.

## Licensing

Game code and assets come from the Happy Bird v2.10.0 project. Third-party
runtime components are listed in [`site/THIRD_PARTY_NOTICES.md`](site/THIRD_PARTY_NOTICES.md)
with full license texts in `site/third_party/` (Pygbag MIT, CPython PSF,
pygame-ce LGPL-2.1, SDL zlib). The vendored `pygbag/pythons.js` carries one
small error-reporting patch documented in the notices file.
