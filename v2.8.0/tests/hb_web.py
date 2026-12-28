import json, os, time
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains

URL = os.environ.get('HB_URL', 'http://127.0.0.1:8766/')
BROKEN_URL = os.environ.get('HB_BROKEN_URL', 'http://127.0.0.1:8767/')
FIREFOX = os.environ.get('HB_FIREFOX', '/snap/firefox/current/usr/lib/firefox/firefox')
GECKODRIVER = os.environ.get('HB_GECKODRIVER', '/snap/bin/geckodriver')
SHOTS = Path(os.environ.get('HB_SHOTS', '/tmp/hb_web_shots'))
SHOTS.mkdir(parents=True, exist_ok=True)

def shot(d, name):
    """Save a screenshot into $HB_SHOTS and return its path."""
    path = str(SHOTS / name)
    d.save_screenshot(path)
    return path

def make_driver(width=1280, height=900, prefs=None):
    opts = Options()
    opts.add_argument('-headless')
    opts.binary_location = FIREFOX
    opts.add_argument(f'--width={width}')
    opts.add_argument(f'--height={height}')
    if prefs:
        for k, v in prefs.items():
            opts.set_preference(k, v)
    d = webdriver.Firefox(options=opts, service=Service(GECKODRIVER))
    d.set_window_size(width, height)
    return d

def page_state(d):
    return d.execute_script("""
      const $ = id => document.getElementById(id);
      const cv = $('canvas') ? $('canvas').getBoundingClientRect() : null;
      return {
        state: document.body.dataset.state,
        ready: !!window.__happybirdReady,
        inner: [window.innerWidth, window.innerHeight],
        dpr: window.devicePixelRatio,
        canvasRect: cv ? {x: Math.round(cv.x), y: Math.round(cv.y), w: Math.round(cv.width), h: Math.round(cv.height)} : null,
        canvasAttr: $('canvas') ? {w: $('canvas').width, h: $('canvas').height, cssW: $('canvas').style.width, cssH: $('canvas').style.height, opacity: getComputedStyle($('canvas')).opacity} : null,
        canvasClient: $('canvas') ? [$('canvas').clientWidth, $('canvas').clientHeight] : null,
        overlays: {loading: !$('loading-overlay').hidden, start: !$('start-overlay').hidden, error: !$('error-overlay').hidden},
        errorText: $('error-message') ? $('error-message').textContent : '',
        status: $('status') ? $('status').textContent : '',
        fsBtn: $('fullscreen-btn') ? {hidden: $('fullscreen-btn').hidden, label: $('fullscreen-btn').innerText} : null,
        fullscreenElement: !!(document.fullscreenElement || document.webkitFullscreenElement),
        fullscreenClass: document.body.classList.contains('is-fullscreen'),
        audio: (window.__hbAudioContexts || []).map(c => ({state: c.state, time: Math.round(c.currentTime * 100) / 100, sr: c.sampleRate})),
        logs: (window.__hbLogs || []).slice(-25),
        localStorage: Object.keys(localStorage)
      };
    """)

def wait_for_state(d, wanted, timeout=90, poll=0.2):
    t0 = time.time(); last = None
    while time.time() - t0 < timeout:
        last = page_state(d)
        if last['state'] in wanted:
            return last
        time.sleep(poll)
    raise RuntimeError(f'timeout waiting for {wanted}; last={json.dumps({k:last[k] for k in ("state","status","overlays","errorText")})}')

def py_state(d, timeout=4):
    """Ask the running game (web_diag hook) for a read-only state snapshot."""
    d.execute_script("window.__hbProbe = null; window.__hbRequest = 'state';")
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = d.execute_script("return window.__hbProbe;")
        if v is not None:
            return json.loads(v)
        time.sleep(0.03)
    raise RuntimeError('no diag response; recent logs=' + json.dumps(d.execute_script("return (window.__hbLogs||[]).slice(-8)")))

def wait_game(d, timeout=20):
    """Wait until __happybirdReady + diag hook respond."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        if d.execute_script("return !!window.__happybirdReady"):
            try:
                return py_state(d)
            except Exception:
                pass
        time.sleep(0.15)
    raise RuntimeError('game not ready: ' + json.dumps({k: page_state(d)[k] for k in ('state','errorText','logs')}))

def click_start_trusted(d):
    # Click the (non-animated) overlay at its centre with a real mouse action.
    # The Start button has a pulsing CSS transform, and WebDriver's
    # element.click() can reject it as "not interactable" when it happens to be
    # mid-animation (seen after exiting fullscreen). Clicking the overlay uses
    # the same trusted-click path (the overlay click handler starts the game;
    # the button under the pointer receives the click too).
    # Any earlier trusted click (for example the fullscreen button) may already
    # have unlocked browser audio, in which case the game has started by itself.
    if d.execute_script("return document.body.dataset.state") == 'playing':
        return wait_for_state(d, ('playing', 'error'), timeout=30)
    overlay = d.find_element(By.ID, 'start-overlay')
    try:
        ActionChains(d).move_to_element(overlay).pause(0.1).click().perform()
    except Exception:
        if d.execute_script("return document.body.dataset.state") == 'playing':
            return wait_for_state(d, ('playing', 'error'), timeout=30)
        raise
    return wait_for_state(d, ('playing', 'error'), timeout=30)

def key(d, *keys):
    el = d.find_element(By.ID, 'canvas')
    el.send_keys(*keys)

def click_canvas_at(d, fx, fy):
    """Trusted click at fractional position inside the visible canvas."""
    r = d.execute_script("const b=document.getElementById('canvas').getBoundingClientRect(); return {x:b.x,y:b.y,w:b.width,h:b.height};")
    x = int(r['x'] + r['w'] * fx); y = int(r['y'] + r['h'] * fy)
    ActionChains(d).move_to_element_with_offset(d.find_element(By.ID, 'canvas'), 0, 0).perform()
    d.execute_script("""(function(){
        const c = document.getElementById('canvas');
        // release any hover from previous moves
        c.dispatchEvent(new MouseEvent('mousemove', {bubbles:true}));
    })();""")
    ac = ActionChains(d)
    ac.move_to_element_with_offset(d.find_element(By.ID, 'canvas'), -r['w']/2 + 1, -r['h']/2 + 1).perform()
    ac = ActionChains(d)
    # Selenium offsets are from centre of the element
    ac.move_to_element_with_offset(d.find_element(By.ID, 'canvas'), int(r['w'] * fx - r['w'] / 2), int(r['h'] * fy - r['h'] / 2)).click().perform()
    return x, y
