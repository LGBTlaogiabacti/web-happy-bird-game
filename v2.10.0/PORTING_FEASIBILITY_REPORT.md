# Porting Feasibility Report — Happy Bird v2.10.0 to the Browser

## 1. Scope and constraints

The goal was to turn the real **Happy Bird v2.10.0** desktop/Android game into
a static website that runs in a normal browser while preserving gameplay,
content and behaviour as far as technically possible.

Hard constraints:

- Work from the real v2.10.0 source in `../v2.10.0/HappyBird_v2.10.0/` (untouched), not a simplified
  reimplementation. Do not modify or delete anything under `v2.10.0/`.
- Keep all browser-port work inside `output/web/` (dedicated copy of the game).
- Preserve Classic Mode, Power-Up Mode, weather, random events, power-ups,
  shields, achievements, stats, profile, shop, inventory, cosmetics, skins,
  audio, settings, save/load, game-over, main menu, visuals and animations.
- Keyboard, mouse and touch support; block page scroll/zoom during play.
- Work around browser autoplay rules without removing audio.
- Store browser saves separately from desktop saves and preserve progression.
- Look and size like the native app: fill the viewport, support free resizing
  and portrait/landscape rotation, centred UI, **no letterbox bars and no
  zoomed gameplay**.
- Provide loading screen, error display, fullscreen control, responsive
  layout and orientation handling.
- Produce a deployable static site, a release zip, documentation and a
  GitHub repository/release.

## 2. What the v2.10.0 source looks like

Inspection of `../v2.10.0/HappyBird_v2.10.0/` (untouched release archive) showed:

- A single large `main.py` (about 620 KB) plus a `systems/` package
  (`audio`, `common`, `economy`, `integration`, `inventory`, `items`,
  `persistence`, `render`, `shop`, `ui`), `data/` tables and `assets/`
  (sprites, OGG audio, fonts, weather art).
- Pygame / pygame-ce APIs for the window, drawing, fonts, mixer, input,
  events and pixel-accurate surfaces. Gameplay is heavily custom-drawn in
  Python/Pygame (not a simple asset flip).
- Desktop persistence as JSON files (`happybird_save.json`, backup `.bak`,
  ghost replay `happybird_ghost.json`) with versioned migration and recovery.
- Audio is OGG (plus five WAV duplicates that are 24-bit); responsive window
  resizing is already implemented (`Display`, `on_display_changed`,
  `apply_resize`, `VIDEORESIZE`, window polling) with a native minimum logical
  size of 400×600 and a "bigger window shows more world" rule.
- The Android build uses a scaled logical canvas on small screens (portrait
  width 400; landscape height 600, maintaining aspect).

## 3. Technology options evaluated

| Option | How it works | Source reuse | Feature/visual parity | Risk / effort | Verdict |
| --- | --- | --- | --- | --- | --- |
| **Pygbag 0.9.3 + pygame-ce (CPython 3.12 in WebAssembly)** | Pygbag packages the game folder into a browser archive and boots it with a CPython WASM build that includes a pygame-ce/SDL2 wheel, SDL_mixer Web Audio and a canvas/GL bridge. | Very high — the real Python game runs through Pygbag's async loop; only I/O glue changes. | Highest achievable: same code, assets, fonts, mixer, drawing and systems. | Mature project, but needs async loop, storage/audio/display glue and a custom HTML shell. | **Chosen** |
| Pyodide (CPython WASM) + pygame | Use Pyodide runtime and load pygame separately. | Medium. | Low unless pygame-ce is compiled to WASM with SDL2/mixer/input bindings; Pyodide alone does not provide a Pygame display/mixer stack. | Very high: would require maintaining our own Emscripten pygame-ce build and event/audio bridge. | Rejected |
| pygame-ce WASM build directly | Compile/link pygame-ce with Emscripten and write a custom CPython embedding/loader. | Medium. | Good once working. | High: equivalent to reimplementing Pygbag's packaging, loader, preloads, archive mounting, event loop and deployment plumbing. | Rejected |
| JavaScript / TypeScript + WebGL / WASM rewrite | Port game logic and assets by hand. | None. | Impossible to reach parity realistically (610 KB main.py, dozens of systems, shop, profile, weather, achievements, pixel-perfect animations). | Very high and open-ended. | Rejected |

### Why Pygbag 0.9.3 is the right fit

- It is purpose-built for **pygame / pygame-ce on the web** and already ships
  CPython 3.12, pygame-ce 2.5.x, SDL2, SDL_mixer and SDL_image in WASM.
- The game's systems (`systems/`, data tables, save schema, render helpers)
  import and run unchanged; there is no gameplay re-implementation drift.
- It supports **custom HTML templates** and a **user-managed canvas**
  (`user_canvas`, `user_canvas_managed`), which was essential to remove the
  default Pygbag infobox/canvas sizing and reproduce the native app layout.
- Its runtime is small enough to self-host (`pythons.js`, `cpythonrc.py`,
  `cpython312/main.{js,wasm,data}`, `empty.ogg`) so the site works on any
  static host without a third-party CDN.

## 4. Key feasibility questions and how they were resolved

### 4.1 Synchronous game loop → browser-friendly loop

Pygbag expects the top-level game loop to yield to the browser. The web copy
of `main.py` converts `Game.run` and `main` to `async def`, adds
`await asyncio.sleep(0)` after each `pygame.display.flip()`, and runs via
`asyncio.run(main())`. On web, `Game.quit()` stops the loop cleanly instead of
calling `pygame.quit()` / `sys.exit()`.

### 4.2 Desktop save files → browser storage

`SaveData` and `ReplayStorage` gained a web mode (`sys.platform == 'emscripten'`):
reads/writes/removes go to `localStorage` under the `happybird.v2.10.0:` prefix.
The existing version migration, backup (`.bak`), corruption recovery and
ghost-replay validation logic are preserved. Desktop saves in `v2.10.0/` are
neither read nor modified. Save payloads are ~5–6 KB and ghost replays ~2.5 KB,
well inside typical `localStorage` quotas.

### 4.3 Audio and browser autoplay policy

Browsers suspend Web Audio until a user gesture. The custom shell shows a
**Tap to Start** screen and, on the real click/tap/Enter, plays the bundled
`pygbag/empty.ogg` probe to unlock audio, sets Pygbag's `MM.UME` flag and only
then lets the Python game start. No audio assets or cues are removed; on the
web build the loader prefers OGG copies (every WAV in v2.10.0 has an OGG twin)
since 24-bit WAV is unreliable in some SDL_mixer/WASM builds. In headless
Firefox tests the tracked `AudioContext` reached `state = "running"` and
SDL_mixer initialised with 56/57 cues loaded (the missing one,
`combo4 → level-up-synth.ogg`, does not exist in v2.10.0 either and already
uses the game's silent-fallback chain on desktop).

### 4.4 Native-like display, resizing and rotation

This was the main risk, because Pygbag's default template gives a fixed/odd
canvas and the original game assumes SDL reports the window size. The
implemented solution has two cooperating parts:

1. **HTML/CSS shell:** the Pygbag canvas is the full viewport at 1:1 CSS pixels
   (`--hb-vw`/`--hb-vh` updated from `innerWidth`/`innerHeight`, visual
   viewport, ResizeObserver, orientation and fullscreen events). No decorative
   frame, rounded card, margin or letterbox exists. Emscripten/SDL sees the
   canvas's client size and resizes its backing store with the window.
2. **Game display layer (`Display` in `main.py`):**
   - Viewports **≥ 400×600**: logical size = real SDL size. This is native
     desktop behaviour — 1:1 pixels, a larger window reveals more world, UI is
     centred by the game.
   - Viewports **smaller than 400×600** (typical phones or short windows): the
     game renders to a virtual surface scaled up preserving aspect ratio to at
     least 400×600 (`scale = max(400/w, 600/h)`), then `present()` scales that
     surface to the SDL window. For normal phone aspect ratios this is exactly
     the Android scaled rule (portrait: width 400, height
     `max(600, round(400·h/w))`; landscape: height 600, width
     `max(400, round(600·w/h))`). A 390×844 viewport gives logical 400×866; an
     844×390 viewport gives 1298×600; 900×426 gives 1268×600; 500×346 gives
     867×600.
   - Mouse/touch events and `pygame.mouse.get_pos()` are mapped from SDL window
     pixels to logical game pixels when the two differ, so clicks/hover line up
     at every scale.
   - On resize, the game's existing `on_display_changed()` layout update runs
     (background, pipe art, weather, bird, pipes, particles, grace period) and
     a mid-run resize emits the game's `window` achievement event. The resize
     is picked up both from `VIDEORESIZE` and by polling the SDL surface size
     each frame, which covers rotation and orientation changes.

This keeps the webpage free of bars/stretch and preserves native gameplay
mechanics during resizes.

### 4.5 Fullscreen, keyboard and page gestures

The shell owns browser fullscreen (`requestFullscreen`/`exitFullscreen` on
`document.documentElement`) via a button on the start screen and the game's
`F11` handler (`Game.toggle_fullscreen` calls `toggleHappyBirdFullscreen()`).
Scroll/arrow/space keys are prevented while playing; wheel/ctrl-pinch,
double-tap zoom, context menus and multi-touch page gestures are suppressed.

### 4.6 Self-hosted runtime and reliability

The Pygbag 0.9.3 runtime was vendored under `vendor/pygbag-0.9.3/` and the
build uses `--cdn ./pygbag/`. `pythons.js` has a minimal error-reporting patch
so global `error`/`unhandledrejection` failures call the page's error overlay.
The custom template shows an error screen for unpack/startup failures and
waits for a `hbGameStarted()` signal from `main.py`, so top-level failures in
`main.py` also surface an error instead of a blank page.

## 5. Conclusion

Pygbag 0.9.3 running the unmodified game logic is feasible and was
implemented. It gives the best parity-to-risk ratio and satisfied the
responsive/rotation requirement after replacing the default template and
adding a small virtual-surface display layer. The remaining limitations
(browser-required start gesture, browser storage instead of files, desktop
saves not imported, no physical touch-phone test, etc.) are documented in
`WEB_COMPATIBILITY_REPORT.md` and `TEST_REPORT.md`.

## 6. Version-specific notes (v2.10.0)

- **Trophy Hall:** a presentation release on top of v2.9.0.

  - **Achievement Gallery:** replaces the old list page with a hall-based trophy room (`systems/ui/achievement_gallery.py`): progress plaque, finest medal, 15 themed halls plus an ALL HALLS overview, filters, hall directory, mouse-wheel/drag scrolling, keyboard navigation and an exhibit detail view per achievement. It is read-only: browsing never unlocks or changes saves.
  - **Artwork:** 158 emblems (one per achievement) and four medal designs (Bronze, Silver, Gold, Sapphire; 10 medal PNG files including locked/padlock/seal variants) under `assets/achievements/` (~2.5 MB). Modules use the existing `ASSET_DIR` / `asset_path` mechanism, so they load unchanged under Pygbag; the art is inside `game.tar.gz` (168 files).
  - **Unlock banner and Game Over:** the unlock banner shows the achievement's own medal and queued unlocks move faster; in-flight banner stays above the score. Game Over reward pills moved below the XP bar / PLAY AGAIN button, clear of the RUN STATS card (`game_bridge.py`).
  - Gameplay, physics, prices, balance, saves (`SAVE_VERSION` 5, no migration), unlock conditions and online content are unchanged; no new dependency. Both new modules are Python + pygame drawing and import cleanly under Pygbag.
- All v2.9.0 Showtime, v2.8.2 Storefront, v2.8.1 Interface Refinement, v2.8.0 premium UI, v2.7.0 performance systems, v2.6.0 audio settings/loadout and v2.5.0 online-content code paths.
- **Web adjustments:**
  - **Online content downloader disabled on web:** `shop.online = None` on web; desktop/Android keep it enabled.
  - **Performance tools bypassed on web:** `SaveWriter`, `FramePacer` and `request_fine_timer` are `None` inside `if IS_WEB:`; synchronous `localStorage` + async frame yielding.
