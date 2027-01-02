# Web Compatibility Report — Happy Bird v2.10.0

## 1. Source basis

- Original reference (untouched): `../v2.10.0/HappyBird_v2.10.0/` (untouched v2.10.0 COMPLETE archive).
- Web working copy: `output/web/v2.10.0/game/` — `main.py`, `systems/`, `data/`,
  `assets/`, `favicon.png`. Caches, desktop saves, duplicate WAV files and a
  stray `assets/sprites/format.py` helper were removed from the copy only.
- Packaging: Pygbag 0.9.3 (`--app_name happybird`, `--width 400 --height 600`,
  `--cdn ./pygbag/`, custom template `templates/happybird.tmpl`).
- Runtime: self-hosted Pygbag 0.9.3 / CPython 3.12 WASM / pygame-ce 2.5.x /
  SDL2 stack under `site/pygbag/`, licenses in `site/third_party/`.

## 2. Browser-side changes made to the game

All changes are guarded by `IS_WEB = sys.platform == 'emscripten'`; running the
same `main.py` on a desktop Python still uses the original behaviour.

### 2.1 Persistence (`SaveData`, `ReplayStorage`)

- Web mode uses `localStorage` keys prefixed with `happybird.v2.10.0:`:
  - `happybird_save.json` and `happybird_save.json.bak`
  - `happybird_ghost.json` and `happybird_ghost.json.bak`
  - optional `.corrupt*` / versioned migration backups
- Save version remains **5**; schema, validation, migration, backup refresh
  on durable writes, corruption recovery and ghost-replay decoding are the
  original code paths. A first launch creates a fresh web save.
- The tab-blur/visibility handler pauses a run and flushes progress.
- `Game.quit()` on web flushes profile/shop/save and stops the async loop
  without calling `pygame.quit()`/`sys.exit()`.

### 2.2 Audio

- `Audio._load` on web keeps only OGG candidates. All 39 OGG files (plus
  synthesised cues/loops and the shop/weather audio folders) are shipped;
  the five WAV files in v2.10.0 are 24-bit duplicates of OGG tracks.
- SDL_mixer initialises before the game starts; observed load count is 56 of
  57 cue keys, matching the original asset set (`combo4` references a
  non-existent `level-up-synth.ogg` and uses the existing fallback chain).
- Audio unlock is handled by the start overlay (see section 3).

### 2.3 Display, input and resizing (`Display`, `Game.process_events`, mouse helper)

- `Display` keeps a logical game surface separate from the SDL window on web:
  - real SDL surface ≥ 400×600 → logical size = real size (native desktop
    behaviour: 1:1 pixels, larger window shows more world).
  - smaller real sizes → `scale = max(400/w, 600/h)`, logical size
    `round(w·scale) × round(h·scale)` (≥ 400×600, aspect preserved). For
    normal phone aspect ratios this equals the Android scaled rule.
  - `present()` blits or nearest-neighbour scales the logical surface onto the
    SDL surface and flips; `map_event()` and a `pygame.mouse.get_pos()` wrapper
    translate SDL window coordinates to logical coordinates when they differ.
- `Display.resize()`/`toggle_fullscreen()` defer to the browser window; the
  resize result comes from SDL's reported surface size.
- `VIDEORESIZE` is no longer ignored on web; in addition, each frame
  `process_events()` compares the SDL surface size against `disp.real_size`
  (covers rotation/maximise without a delivered event), resyncs the display
  and calls `on_display_changed()`, giving the existing 0.6 s resize grace and
  emitting the `window` achievement event during play.
- Ready/pause hints say "TAP OR PRESS SPACE TO FLAP" / "TAP OR PRESS P TO
  RESUME" on web (touch-friendly text).
- `Game.toggle_fullscreen()` on web calls
  `window.toggleHappyBirdFullscreen()`.

### 2.4 Lifecycle, diagnostics and error reporting

- `Game.run` and `main` are async; `await asyncio.sleep(0)` after each flip.
- `web_report_error()` reports startup/runtime failures to the HTML error
  overlay (`window.showHappyBirdError`).
- `main()` calls `window.hbGameStarted()` once the `Game` object exists, and
  the template waits for that signal before hiding the loading screen.
- A read-only diagnostics hook (`Game.web_diag`) answers
  `window.__hbRequest = 'state'` via `window.hbProbe(json)`; it exposes state,
  sizes, bird/pipe positions, save summary, audio/mixer status for tests and
  troubleshooting. It cannot mutate game state. `WEB_GAME` is only a Python
  global inside the WASM runtime for debugging; it is not attached to the
  browser `window`. No cheat/console input was added to the game.

### 2.5 HTML shell (`templates/happybird.tmpl`) and vendored runtime

- Full-viewport `#app` and `#canvas`; no rounded stage, frame or letterbox.
- Loading overlay (logo, progress bar, status, first-visit size hint),
  click-to-start overlay (audio unlock + fullscreen button + controls), and
  an error overlay with Reload button.
- Startup order: unpack `game.tar.gz` → `platform.run_main` → wait preload →
  wait for audio unlock gesture → source `main.py` → wait for
  `hbGameStarted` (15 s timeout) → hide overlays → `shell.interactive()`.
- Viewport updates on `resize`, `orientationchange`, `visualViewport.resize`,
  `visibilitychange`, ResizeObserver and fullscreen changes.
- Page scroll/zoom/context-menu/double-tap suppression during play; keyboard
  focus is given to the canvas after start.
- Pygbag `pythons.js` was patched only in its global `error` /
  `unhandledrejection` handlers to call `showHappyBirdError` (original alert
  kept as fallback). Recorded in `site/THIRD_PARTY_NOTICES.md`.

### 2.6 Version-specific browser changes (v2.10.0)

- **Game version:** v2.10.0 Trophy Hall — Achievement Gallery (15 themed halls + ALL HALLS overview, filters, hall directory, exhibit detail view), 158 emblems + 4 medal designs, new unlock banner, Profile/History medals, Game Over reward pills moved clear of the run statistics; gameplay, physics, prices, balance, saves and online content unchanged from v2.9.0.
- Web storage namespace: `happybird.v2.10.0:`; Pygbag package `org.happybird.web.v2100`.
- **New Trophy Hall modules:** `systems/ui/achievement_art.py` and `systems/ui/achievement_gallery.py` are pure Python + pygame presentation modules; they ship unchanged and load art from `assets/achievements/` (168 PNG files) through `asset_path`, which resolves inside `game.tar.gz` under Pygbag. The gallery opens via the trophy icon/`A` key; browser tests confirm the view opens and closes and renders in the static site.
- **No browser-side source changes were needed beyond re-applying the existing web I/O glue:** the v2.9.0 browser patch (`main.py` web display/persistence/async loop) replays cleanly onto v2.10.0.py (26 hunks, all applied). `game_bridge.py`, `version.py`, the new modules and all assets are otherwise identical to the v2.10.0 desktop source.
- **Online content downloader disabled on web:** `shop.online = None` on web; desktop/Android keep it enabled.
- **Performance tools bypassed on web:** `SaveWriter`, `FramePacer` and `request_fine_timer` are `None` inside `if IS_WEB:`; synchronous `localStorage` + async frame yielding.
- **Earlier interfaces:** Storefront Shop/Inventory, tabbed Settings, Gameplay Items loadout, weather collection, profile/history and all shared menu plates are used unchanged on web; pointer coordinates are mapped through the logical-canvas layer on small viewports.

## 3. Feature preservation matrix

| Feature | Status | Notes / evidence |
| --- | --- | --- |
| Classic Mode (flap, pipes, ramp, moving pipes, combo, ghost) | Preserved | Same code; real autopilot run scored 3 pipes, hit game over, saved best & ghost replay, restarted, persisted after reload. |
| Power-Up Mode (Surge: shields, power-ups, PipeDirector, progression, random events, meteors) | Preserved | Same code; opened via mode screen, started run, flapped, paused/resumed, crashed, restarted; play screenshot verified. Long-session event coverage not exhaustively automated. |
| Magnet visuals (v2.10.0) | Preserved | Same code (`systems/render/magnet_fx.py`); pure pygame drawing of field, links, badge and moments. Not separately triggered in E2E scripts; upstream v2.10.0 test suite passes. |
| Game Over RUN STATS card (v2.9.0) | Preserved | Same code (`systems/ui/run_card.py`); rendered in `web_game_over.png`/`ui_powerup_over`; upstream v2.10.0 tests cover the card. |
| Achievement Gallery / emblems / medals (v2.10.0) | Preserved | Same code (`systems/ui/achievement_art.py`, `achievement_gallery.py`) and all 168 `assets/achievements/` PNG files bundled in `game.tar.gz`; gallery opens via trophy icon/A key; upstream v2.10.0 tests cover halls, filters, exhibit view, locked/hidden exhibits, progress and reward pills. |
| Unlock banner / Profile & History medals (v2.10.0) | Preserved | Same code as desktop; unlock banner and Profile/History rendered in browser tests; upstream v2.10.0 tests cover queued banner timing and medals. |
| Game Over reward pills placement (v2.10.0) | Preserved | Same `game_bridge.py` and layout code; browser Game Over screenshot shows the RUN STATS card without overlapping reward pills; upstream v2.10.0 regression tests cover three window sizes. |
| Start screen weather row / title layout (v2.10.0) | Preserved | Same code; weather bar sits on its own row below the icons in `web_menu_wide.png`, `web_ready_portrait_window.png` and scaled screenshots. |
| Weather system, transitions, discoveries, collection, audio | Preserved | Same code; rainy/snowy/cloudy weather and "new weather discovered" UI observed in screenshots. |
| Random events / power-ups / shields | Preserved | Same game systems loaded and running; not individually scripted in E2E tests. |
| Shop & Inventory (catalogue, bundles, rotation, daily, purchase/equip, cosmetics, trails, pipe/cloud skins) | Preserved | Storefront Shop and Inventory screens open and render; shop/inventory screenshots verified. Purchase flows not automated end-to-end. |
| Achievements, Profile, XP/levels, stats, history, weather collection, secrets | Preserved | All screens open via icons/keys; achievements unlocked during test run and awarded coins/XP; save updated. |
| Skins | Preserved | `C` / `Left` changed skin and saved `skin` field. |
| Audio (music/cues/ambient/sfx/volume settings/mute) | Preserved | OGG cues + synth cues; `mixer=true`, 56/57 cues, AudioContext `running` after click; mute toggles and persists. Live audible output cannot be heard in headless CI but audio context and mixer are active. |
| Settings, pause, game over, restart, main menu | Preserved | Settings screen opens; pause/resume countdown works; game over/restart verified; menu/ready screen rendered. |
| Save/load, backup, migration, ghost replay | Preserved (browser storage) | Save v5, `.bak` and ghost keys created; reload preserved best/mute; desktop saves separate and untouched. |
| Keyboard input | Preserved | WebDriver keys for Space, P, M, C, arrows, Enter, Esc, G/A/H/S/T/U/B/I shortcuts tested. |
| Mouse input | Preserved | Trusted WebDriver clicks tested on icons, cards, mute, fullscreen at 1:1 and scaled viewports. |
| Touch input | Preserved by SDL | Canvas has `touch-action: none`, multi-touch pinch blocked; SDL's standard touch→mouse path is used. Automated test was mouse/keyboard only; no physical touch device was available. |
| Responsive layout / rotation / fullscreen | Implemented | Resize across 7 window sizes, rotation with Shop open, scaled phone-like viewports, fullscreen enter/exit tested. |
| Loading/error screens | Implemented | Loading/start/error overlays tested; broken-archive startup failure shows the error overlay. |
| Offline/self-hosted runtime | Verified | Server logs show only local requests (no external hosts, no 404/5xx); built `index.html` has no external `src`. |
| Audio Settings (volume sliders 0-100, rain -20 %) | Preserved | Settings screen renders sliders (screenshot `web_settings.png`); audio mixer active after start. |
| Gameplay Loadout (Gameplay Items stage, saved selections) | Preserved | Appears on first Power-Up run in test; Enter confirms and Space starts the run; `L` key path present; screenshot `web_loadout.png`. |
| Online content downloader | Disabled on web (by design) | Single-threaded WASM has no worker threads/sockets; `shop.online = None` on web. Settings online panel still renders. Desktop/Android builds keep it enabled. |
| Performance tools (SaveWriter / FramePacer / fine timer) | Bypassed on web (by design) | Set to `None` in `if IS_WEB:`; synchronous localStorage writes and `clock.tick(FPS)` + async yield used instead. |
| Premium interface (tabbed Settings, shared plates, transitions, pause card) | Preserved | Screenshots show shared card styling and pause card; all UI screens open in tests. |

## 4. Known differences and limitations

0. **Online content is unavailable in the browser build:** v2.10.0 ships the online-content system, but Pygbag/Emscripten is single-threaded and cannot spawn the downloader worker thread (v2.6.0+ also ships a real configured endpoint). The web build forces `shop.online = None`; the Shop, Inventory and Settings screens still render and report online content as unavailable. Desktop/Android builds keep the feature.
0b. **Background save writer and frame pacer are bypassed on web:** the v2.10.0 performance modules (`SaveWriter`, `FramePacer`, `request_fine_timer`) are disabled in `main.py` on web; saves are written synchronously to `localStorage` and the loop uses `clock.tick(FPS)` + `await asyncio.sleep(0)`.
1. **Start overlay:** browsers require a user gesture for sound, so the page
   shows a short "Ready to Flap?" screen with **Tap to Start** before the game
   appears. This is the only extra screen compared with the native app.
2. **Saves are browser-local:** desktop saves in `v2.10.0/` are not imported.
   Clearing site data resets progress; different browser profiles/origins have
   separate saves. Save export/import was not added.
3. **Audio devices:** actual audible output depends on the device/browser
   audio stack; headless tests confirm Web Audio context running, mixer init
   and cue loading, not speaker output.
4. **Fullscreen on iPhone Safari:** element fullscreen is not available in
   iPhone Safari; the fullscreen button hides itself when the API is missing
   (the game still fills the browser viewport; "Add to Home Screen" runs
   standalone). Desktop browsers and Android browsers expose the API.
5. **High-DPI rendering:** SDL/Emscripten sizes the canvas backing store from
   the canvas client size (CSS pixels); the game renders 1:1 CSS pixels and
   uses pixel-art rendering. Content fills the screen and matches native
   layout, but on high-DPR phones CSS-pixel rendering may appear slightly less
   sharp than a DPR-scaled native surface. Headless DPR-2 test showed canvas
   backing store = CSS dimensions, not physical pixels.
6. **First-load size:** ~28 MB of runtime/game data on first visit (cached by
   the browser HTTP cache afterwards). No service worker is registered, so
   fully offline play after the first visit depends on the browser cache.
7. **Input nuance:** while an error overlay is not shown, browser shortcuts
   such as Ctrl+W/Ctrl+T/Ctrl+L and OS-level F11 handling remain browser/OS
   controlled; game keys listed in the README are routed to the game.
8. **Real mobile hardware not tested:** verification used headless Firefox on
   Linux with real WebDriver mouse/keyboard and window resizing. A 390-px-wide
   viewport could not be created in the desktop Firefox window (its minimum
   width is ~500 px), so the narrow-portrait formula was validated by unit
   tests on `Display.logical_size` (390×844 → 400×866) and the same scaled
   path was exercised end-to-end at 900×426 (logical 1268×600) and 500×346
   (logical 867×600), including real clicks on scaled UI targets.
9. **Browser coverage:** tested in headless **Firefox 162.0** (`geckodriver
   0.37.1`). Chrome/Edge/Safari were not available in the environment; the
   implementation uses standard WebAssembly, Web Audio, localStorage,
   ResizeObserver and Fullscreen APIs, but should be smoke-tested on those
   browsers before a wide public launch.
10. **Performance:** software surfaces and per-frame scaling on small
    viewports run inside WASM. It ran smoothly in tests (60 FPS target), but
    very low-end phones were not benchmarked.
