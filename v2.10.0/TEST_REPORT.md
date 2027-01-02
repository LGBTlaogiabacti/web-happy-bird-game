# Test Report — Happy Bird v2.10.0 Web Edition

## 1. Environment

| Component | Version / setting |
| --- | --- |
| OS | Linux (x86_64), headless |
| Browser | Mozilla Firefox 162.0 (headless), geckodriver 0.37.1 |
| Automation | Python 3.14 + Selenium (WebDriver, real trusted mouse/keyboard events) |
| Build tool | Pygbag 0.9.3, CPython 3.12 WASM runtime, pygame-ce 2.5.x (SDL 2.32) |
| Desktop check | Python 3.14 + pygame-ce 2.5.8 with `SDL_VIDEODRIVER=dummy` |
| Server | `python3 -m http.server` serving `site/` on localhost |
| Audio observation | `AudioContext` wrapper, `window.__hbAudioContexts` (`state`, `sampleRate`) and the game's own SDL_mixer status |

The browser tests live in [`tests/`](tests/) and can be re-run with
`bash tests/run_all.sh` (see section 6). Each test launches a fresh Firefox
profile, so browser storage starts empty and tests do not depend on each other.

## 2. Summary

All local tests passed on the final v2.10.0 Trophy Hall build:

| # | Test | What it proves | Result |
| --- | --- | --- | --- |
| 1 | `unit_logical_size.py` | Native scaling rule for 18 viewport sizes and Android SCALED equivalence on phone aspect ratios | **PASS** |
| 2 | `test_smoke2.py` | Loading → start → click → game starts, audio unlocks, mixer and cues load, save created | **PASS** |
| 3 | `test_resize.py` | Fullscreen enter/exit, 7 window/viewport sizes incl. scaled landscape, mid-run resize in both orientations | **PASS** |
| 4 | `test_ui.py` | Trusted clicks on every top-bar screen (including the new **Achievement Gallery**), mute, skin, mode switch, Gameplay Items/loadout stage, Power-Up run, pause/resume, game over, restart, persistence across reload | **PASS** |
| 5 | `test_autopilot.py` | Real gameplay driven by synthetic Space events: 3 pipes scored, game over, save + ghost replay written, restart, reload persistence | **PASS** |
| 6 | `test_scaled.py` | Scaled viewport (1268×600 logical) real-click mapping incl. the Achievement Gallery, rotation while Shop is open, Gameplay Items/loadout confirm, Power-Up run/pause/death/restart/classic return, 867×600 scaled mute/profile clicks | **PASS** |
| 7 | `test_error.py` | Error overlay for a real Python startup failure (broken archive copy) and for a runtime `showHappyBirdError` call; reload button present | **PASS** |

The whole suite runs with one command: `bash tests/run_all.sh`.
All seven local suites (unit check + six browser suites) passed
(`ALL TESTS PASSED`, exit code 0).

Static checks: `HappyBird_Web_v2.10.0.zip` passes `unzip -t` (21 files);
`site/index.html` has zero unrendered template placeholders and zero external
`src="http...` references; `site/game.tar.gz` contains 342 entries including
both new modules (`assets/systems/ui/achievement_art.py`,
`assets/systems/ui/achievement_gallery.py`) and all 168
`assets/assets/achievements/` PNG files (158 emblems + 10 medal assets).

## 3. Detailed results

### 3.1 Display sizing unit test (`unit_logical_size.py`)

`Display.logical_size(w, h)` was imported from `game/main.py` with SDL dummy
drivers and checked against the expected results:

| Real viewport | Logical size | Note |
| --- | --- | --- |
| 390×844 | 400×866 | phone portrait, below minimum → scaled |
| 844×390 | 1298×600 | phone landscape → scaled |
| 375×667 | 400×711 | scaled |
| 412×915 | 412×915 | native 1:1 (≥ 400×600) |
| 900×426 | 1268×600 | short desktop window → scaled |
| 500×346 | 867×600 | small landscape window → scaled |
| 1280×814 | 1280×814 | native 1:1, more world visible |
| 400×600 | 400×600 | exactly 2:3 minimum |
| 399×600 | 400×602 | one pixel below minimum |
| 400×599 | 401×600 | one pixel below minimum |
| 320×480 | 400×600 | scaled |
| 768×1024 | 768×1024 | tablet portrait native 1:1 |
| 1366×768 | 1366×768 | native 1:1 |
| 1000×500 | 1200×600 | scaled |
| 2560×1440 | 2560×1440 | native 1:1 |
| 390×500 | 468×600 | scaled (aspect preserved) |
| 600×400 | 900×600 | scaled |
| 400×300 | 800×600 | scaled |

Android-rule checks (`360×800 → 400×889`, `800×360 → 1333×600`,
`600×400 → 900×600`, etc.) and native 1:1 checks at 400×600, 412×915, 500×764,
700×814, 1280×814, 1366×682 and 2560×1440 all passed. Aspect-ratio error for
every scaled case was below 0.4 %. All checks passed.

### 3.2 Smoke / audio unlock (`test_smoke2.py`)

```
READY {'state': 'ready', 'w': 1280, 'h': 814, 'real_w': 1280, 'real_h': 814, 'best': 0, 'coins': 195, 'mode': 'classic', 'mixer': True, 'sounds': 56, 'sounds_total': 57} audio [{'state': 'running', 'time': 0.88, 'sr': 48000}]
SMOKE OK
```

- Loading overlay shown first, then the start overlay ("Tap to Start").
- A real button click unlocked Web Audio; the `AudioContext` reached
  `running` at 48 kHz.
- SDL_mixer initialised; 56 of 57 cue names loaded (the single missing name,
  `combo4 → level-up-synth`, does not exist in the original v2.10.0 asset set
  either and falls back to the existing silent/synth chain).
- Save keys were created in `localStorage` under the `happybird.v2.10.0:` namespace.

### 3.3 Resize / rotation / fullscreen (`test_resize.py`)

- **Fullscreen button:** entered fullscreen (`fullscreenElement = true`,
  `body.is-fullscreen`, button label changed to `EXIT FULLSCREEN`, viewport
  1366×768); second click exited and the window returned to 1280×814.
- **Window/viewport sizes** (outer window → inner CSS viewport → logical):
  - 1100×800 → 1100×714 → 1100×714 (native 1:1)
  - 900×650 → 900×576 → 938×600 (scaled)
  - 700×900 → 700×814 → 700×814 (portrait window, native 1:1)
  - 480×850 → 500×764 → 500×764 (portrait window, native 1:1)
  - 900×500 → 900×426 → 1268×600 (scaled landscape)
  - 500×420 → 500×346 → 867×600 (small scaled landscape)
  - 1366×768 → 1366×682 → 1366×682 (native 1:1)
- For every size: `canvas` backing store and bounding rect equalled the
  inner viewport, SDL real surface equalled the viewport, and logical size
  matched the formula. No bars or margins: rect x/y = 0/0.
- **Mid-run resize:** Space started a run (`play`, bird `[213, 261.6, 7.5]`);
  resizing to portrait mid-run gave logical 800×814 and to landscape-small
  gave 1408×600 real 1000×426; both times the state stayed `play`, `grace`
  reset to ~0.1 s, and the run kept updating (bird and world rescaled via
  `on_display_changed`).

### 3.4 UI screens, modes and persistence (`test_ui.py`)

- Trusted clicks opened and closed: **Achievements (v2.10.0 Trophy Hall
  Achievement Gallery)**, History, Settings, Weather, Profile, Shop and
  Inventory.
- The Achievement Gallery opened via the top-left trophy icon and closed with
  Esc; `ui_achievements.png` shows the progress plaque (`2/158`), finest-medal
  showcase, hall bar (`ALL HALLS` + filter), hall headers and locked medal
  cells.
- Mute button and `M` key toggled mute; `save_muted` and the persisted field
  were `true`.
- `C` changed the selected skin (0 → 1) and `Left` changed it back.
- Mode chip opened the mode screen; clicking the Power-Up card at logical
  (640, 269) switched the mode to `powerup`.
- First Power-Up run showed the **Gameplay Items / loadout** stage (`view = loadout`);
  pressing Enter confirmed it (`ready / game`), then Space started the run with 2 pipes.
- Power-Up run: Space started play with 2 pipes on screen; `P` paused
  (`paused = true`); `P` resumed with countdown (`resume_cd = 1.24`);
  the un-flapped bird fell and reached `over` (`over_t = 0.21`); the game-over
  screenshot shows the **RUN STATS** card with the v2.10.0 reward-pill
  placement (pills moved below the XP bar / PLAY AGAIN button, clear of the
  stats); Space restarted to `ready` in `powerup` mode.
- `G`, `Left`, `Enter` switched back to Classic.
- Reload preserved `muted = true`, mode `classic`, skin, best and coins, and
  the audio context was running again after the start click.

Observed log excerpt:

```
READY {'state': 'ready', 'w': 1280, 'h': 814, 'real_w': 1280, 'real_h': 814, 'best': 0, 'coins': 180, 'mode': 'classic', 'skin': 0, 'muted': False}
AUDIO [{'state': 'running', 'time': 0.69, 'sr': 48000}] storage 2
icon achievements -> view achievements
   closed -> game state ready
icon history -> view history
   closed -> game state ready
icon settings -> view settings
   closed -> game state ready
icon weather -> view weather
   closed -> game state ready
icon profile -> view profile
   closed -> game state ready
icon shop -> view shop
   closed -> game
icon inventory -> view inventory
   closed -> game
mute click -> muted True save_muted True save_muted_field True
skin 0 -> 1
mode card_h 118 click card 1 at (640.0, 269.0)
after card click -> view game mode powerup
powerup start -> ready powerup view loadout pipes 0
after loadout confirm -> ready powerup view game
powerup start (after loadout) -> play powerup pipes 2
paused -> True play
resume -> paused False resume_cd 1.24
after fall -> over score 0 over_t 0.21
restart -> ready powerup score 0
back to -> game classic
SAVE state before reload: muted True selected classic skin 0
AFTER RELOAD: {'state': 'ready', 'mode': 'classic', 'muted': True, 'save_muted': True, 'skin': 0, 'best': 0, 'coins': 210}
UI TEST OK
```

### 3.5 Gameplay autopilot (`test_autopilot.py`)

An in-page script read read-only pipe positions through `window.hbProbe` and
dispatched synthetic `KeyboardEvent('keydown', {key: ' ', code: 'Space',
keyCode: 32, which: 32})` on `#canvas`. Those events go through Emscripten's
keyboard bridge into Pygame. The heuristic can be timing-sensitive; on this
build it passed on the first run:

```
READY: {"state": "ready", "w": 1280, "h": 814, "real_w": 1280, "real_h": 814, "best": 0, "coins": 180, "mode": "classic", "mixer": true, "sounds": 56, "sounds_total": 57, "skin": 0}
AUTO: {'flaps': 6, 'states': 230, 'score': 3, 'stopFlap': True, 'done': True}
AFTER FLIGHT: {"state": "over", "score": 3, "best": 3, "best_before": 0, "over_t": 0.09, "run_secs": 4.11, "pipes": 3}
SAVE best= 3 pipes_total= 3 history0= {'n': 1, 'start': 1798886073.1, 'secs': 4.1, 'score': 3, 'ach': ['first_flight'], 'best': True, 'mode': 'classic', 'coins': 15}
KEYS: ['happybird.v2.10.0:happybird_ghost.json', 'happybird.v2.10.0:happybird_save.json', 'happybird.v2.10.0:happybird_save.json.bak'] {'happybird.v2.10.0:happybird_ghost.json': 2439, 'happybird.v2.10.0:happybird_save.json': 5553, 'happybird.v2.10.0:happybird_save.json.bak': 5553}
AFTER RESTART KEY: ready score 0 best 3
AFTER RELOAD: {'state': 'ready', 'best': 3, 'save_best': 3, 'coins': 240, 'mode': 'classic', 'skin': 0}
KEYS after reload: ['happybird.v2.10.0:happybird_ghost.json', 'happybird.v2.10.0:happybird_save.json', 'happybird.v2.10.0:happybird_save.json.bak']
AUTOPILOT TEST OK
```

This exercises real gameplay mechanics (gravity, flap, pipe spawning and
collision, scoring, weather, game over), save and backup writes, ghost replay
recording, restart, and persistence across reload. Screenshots from this run
show pipes, score popups and the game-over screen (`auto_over.png`).

### 3.6 Scaled viewport interaction (`test_scaled.py`)

At outer window 900×500 (inner 900×426, logical 1268×600):

- Start overlay shown; after click, canvas attr/rect = 900×426; SDL real =
  900×426; logical = 1268×600 (= expected formula).
- Trusted click mapped to logical (24, 24) opened the **Achievement Gallery**
  (`view = achievements`); the gallery rendered at the scaled logical size
  (`scaled_achievements.png`).
- Trusted click mapped to logical (1268−58, 24) opened **Shop**.
- While Shop was open, the window was resized to portrait 500×760 (inner
  500×674): logical = real = 500×674, Shop stayed open and rendered; Esc
  returned to the game.
- Back at 900×500 (scaled 1268×600): clicking the logical mode chip opened
  Modes; clicking the Power-Up card switched to `powerup`; the run started,
  paused (`true`), resumed (`false`), died, restarted to `ready`, and
  `G`+`Left`+`Enter` returned to Classic.
- At outer 500×420 (inner 500×346, logical 867×600): canvas rect filled the
  viewport; clicking mute at logical (843, 24) toggled mute on/off; the mode
  chip opened Modes; Esc closed it; clicking the profile icon at logical
  (160, 24) opened Profile.

Observed log excerpt:

```
START overlay inner [900, 426] fsBtn {'hidden': False, 'label': 'ENTER FULLSCREEN'} overlays {'loading': False, 'start': True, 'error': False}
READY inner (900, 426) canvasAttr (900, 426) canvasRect {'x': 0, 'y': 0, 'w': 900, 'h': 426} logical (1268, 600) real (900, 426) expected (1268, 600)
ach icon -> achievements
shop icon -> shop
rotated in shop: inner (500, 674) logical (500, 674) real (500, 674) expected (500, 674) view shop
back landscape: inner (900, 426) logical (1268, 600) expected (1268, 600)
mode chip -> modes
powerup card -> game powerup
after loadout confirm -> ready game
scaled run ended -> over
restart -> ready powerup
classic -> game classic
small landscape: inner (500, 346) logical (867, 600) real (500, 346) expected (867, 600) canvas (500, 346) rect {'x': 0, 'y': 0, 'w': 500, 'h': 346}
mute click small -> True
unmute click small -> False
profile icon small -> profile
SCALED TEST OK
```

This validates real pointer coordinate mapping on scaled viewports and
rotation while a menu is open.

### 3.7 Error overlay (`test_error.py`)

- **Broken build copy:** a temporary copy of `site/` with `game.tar.gz`
  repacked so `assets/main.py` raises at startup was served on a second port.
  The page showed the start overlay (so the runtime itself loaded), and after
  clicking Start the startup failure was detected when `hbGameStarted()` never
  arrived; the error overlay replaced the start overlay with:
  "Happy Bird did not start. The Python game code (main.py) could not be
  loaded; check the browser console for the Python error output."
- **Runtime hook:** on the healthy build after starting the game,
  `window.showHappyBirdError('simulated runtime error for overlay test')`
  switched to the error overlay and displayed the message verbatim.
- Screenshot `docs/screenshots/web_error.png` shows the overlay and Reload
  button.

### 3.8 Visual comparison

Screenshots of the web build (in `docs/screenshots/`) were refreshed from this
v2.10.0 test run and compared with the v2.10.0 desktop source layout:

- Ready screen at 1280×814 (`web_menu_wide.png` is 1366×682, portrait window
  `web_ready_portrait_window.png`, scaled landscape short window):
  full-screen background and ground, icon rows pinned to the top corners,
  centred logo/title and play UI, no borders, no letterbox bars.
- **Trophy Hall:** `web_achievements.png` shows the v2.10.0 Achievement Gallery
  (progress plaque `2/158`, finest medal showcase, `ALL HALLS` bar + filter,
  hall headers with progress, locked medal cells with `???` labels and padlocks,
  bottom discovery banner). `web_achievements_scaled.png` shows the same gallery
  rendered through the scaled 900×426 viewport path.
- `web_game_over.png` shows the Game Over RUN STATS card and the moved reward
  pill placement from v2.10.0.
- Shop, Modes, Settings, loadout, Power-Up gameplay, pause, Profile, History,
  Weather and error overlay all render with the original pixel art and layout.
- The upstream v2.10.0 test suite (`tests/test_v2100.py`, run in the source
  tree: 680 passed, 1 skipped) covers the gallery halls, filters, exhibit
  view, secrecy, dates, reward-pill placement and banner timing in detail.

### 3.9 Published GitHub Pages smoke test

Published from the multi-version `gh-pages` branch at
<https://lgbtlaogiabacti.github.io/web-happy-bird-game/v2.10.0/> (v2.4.1 remains
at the root; the landing page is `/versions.html`). Three browser suites were
run against the live URL in headless Firefox:

- `test_smoke2.py` — **PASS** (`SMOKE OK`, ready 1280×814, mixer running,
  56/57 cues, audio context `running` at 48 kHz).
- `test_autopilot.py` — **PASS** (`AUTOPILOT TEST OK`): 3 pipes scored, game
  over, save + ghost written under the `happybird.v2.10.0:` namespace, restart
  and reload persistence.
- `test_ui.py` — **PASS** (`UI TEST OK`): every top-bar screen including the
  v2.10.0 Achievement Gallery opened and closed via trusted clicks; mute/skin,
  Power-Up loadout → run → pause → resume → crash → restart → Classic, and
  reload persistence all passed.

Live excerpts:

```
READY {'state': 'ready', 'w': 1280, 'h': 814, 'real_w': 1280, 'real_h': 814, 'best': 0, 'coins': 185, 'mode': 'classic', 'mixer': True, 'sounds': 56, 'sounds_total': 57} audio [{'state': 'running', 'time': 0.81, 'sr': 48000}]
SMOKE OK

AUTO: {'flaps': 6, 'states': 271, 'score': 3, 'stopFlap': True, 'done': True}
AFTER FLIGHT: {"state": "over", "score": 3, "best": 3, "best_before": 0, "over_t": 0.05, "run_secs": 4.14, "pipes": 4}
KEYS: ['happybird.v2.10.0:happybird_ghost.json', 'happybird.v2.10.0:happybird_save.json', 'happybird.v2.10.0:happybird_save.json.bak']
AFTER RELOAD: {'state': 'ready', 'best': 3, 'save_best': 3, 'coins': 240, 'mode': 'classic', 'skin': 0}
AUTOPILOT TEST OK

icon achievements -> view achievements
after loadout confirm -> ready powerup view game
powerup start (after loadout) -> play powerup pipes 2
paused -> True play
after fall -> over score 0 over_t 0.13
back to -> game classic
AFTER RELOAD: {'state': 'ready', 'mode': 'classic', 'muted': True, 'save_muted': True, 'skin': 0, 'best': 0, 'coins': 210}
UI TEST OK
```

The published `v2.10.0/index.html` and `v2.10.0/game.tar.gz` hash-match the
local `site/` build (SHA-256 `8b287637…` and `e53ce05c…`); the landing
`versions.html` lists v2.10.0 as Latest. The release assets attached to
`v2.10.0-web` download and hash-match the local artifacts. The full local
suite (`test_resize.py`, `test_scaled.py`, `test_error.py`, and the unit test
in addition to the three suites above) passed against `site/` before
publication.

## 4. Not covered / limitations of testing

- **No physical phone/tablet:** touch input was not exercised on real
  hardware. The shell sets `touch-action: none`, blocks multi-touch pinch
  gestures and relies on SDL's standard touch→mouse emulation; mouse clicks at
  scaled coordinates are verified end-to-end.
- **No true 390-px-wide CSS viewport in the desktop browser:** Firefox's
  minimum window width (~500 px) prevented a 390×844 CSS viewport in headless
  automation. The narrow-portrait rule is verified by unit test; the identical
  scaled rendering and input-mapping path is verified end-to-end at 900×426
  (1268×600) and 500×346 (867×600).
- **Only Firefox 162 was available.** Chrome/Edge/Safari were not installed in
  the environment and should be smoke-tested before a wide public launch.
- **Audio is verified by state, not by listening:** the AudioContext is
  running at 48 kHz and SDL_mixer loaded its cues, but headless CI cannot
  confirm audible speaker output.
- **Gallery E2E depth:** browser tests verify the gallery opens via the trophy
  icon and closes via Esc, and render it at native and scaled logical sizes.
  Wheel/drag scrolling, every hall/filter combination, exhibit inspection and
  profile return are covered by the upstream v2.10.0 pytest suite headless,
  not by Selenium clicks in the web build.
- **Long-session coverage:** a full Classic run was played to 3 pipes, and a
  Power-Up run was started/paused/crashed/restarted, but multi-minute runs
  through all weather types, random events, boss/event sequences, and every
  shop purchase/equip flow were not scripted.
- **High-DPI sharpness:** the canvas backing store follows CSS pixels in the
  DPR-2 preference test rather than physical pixels; layout fills the screen
  but may be slightly softer on very high-DPR phones.
- **Fullscreen on iPhone Safari:** element fullscreen is unavailable; the
  button hides itself and the game still fills the viewport.

## 5. How the game logs and diagnostics work (for future debugging)

- `window.__hbLogs`: recent console lines captured by the shell.
- `window.__hbAudioContexts`: tracked Web Audio contexts and their state.
- `window.__hbRequest = 'state'`: the next Python frame answers through
  `window.hbProbe` with a JSON string containing state, logical/real sizes,
  bird/pipe geometry, save summary, mixer/cue status and mode/coins.
- The Python global `WEB_GAME` exists only inside the WASM runtime.

## 6. Reproduce the tests

```bash
cd output/web/v2.10.0
# 1. Build the site (only needed after changing game/template code)
bash scripts/build_web.sh

# 2. Run the full suite (serves site/ and a temporary broken fixture itself)
PYTHON_SELENIUM=/path/to/python-with-selenium \
PYTHON_PYGAME=/path/to/python-with-pygame-ce \
  bash tests/run_all.sh

# Or run one test against your own server:
bash scripts/run_local.sh 8766 &
cd tests && python3 test_ui.py     # uses HB_URL or http://127.0.0.1:8766/
```

Environment variables for the tests: `HB_URL` (default
`http://127.0.0.1:8766/`), `HB_BROKEN_URL` (default
`http://127.0.0.1:8767/`), `HB_FIREFOX`, `HB_GECKODRIVER`, `HB_SHOTS`
(screenshot/log directory, default `/tmp/hb_web_shots`).
`test_error.py` needs a broken copy served at `HB_BROKEN_URL`; `run_all.sh`
builds one automatically. `test_autopilot.py` uses synthetic keyboard events
for gameplay; the UI/resize/scaled tests use real WebDriver mouse clicks and
key presses.

> Note for running the **upstream** v2.10.0 pytest suite in `/tmp`: every test
> copies the game (about 7 MB) into pytest's `tmp_path`. Running all 681 tests
> in one session can fill a small `/tmp` tmpfs; use a larger `TMPDIR` or run
> test files in chunks and clear `/tmp/pytest-of-*` between chunks.
