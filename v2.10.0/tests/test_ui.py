import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hb_web import *
from selenium.webdriver.common.action_chains import ActionChains

URL = os.environ.get('HB_URL', 'http://127.0.0.1:8766/')

def tap_logical(d, lx, ly):
    ps = py_state(d)
    r = d.execute_script("const b=document.getElementById('canvas').getBoundingClientRect(); return {x:b.x,y:b.y,w:b.width,h:b.height};")
    px = r['x'] + (lx / ps['w']) * r['w']
    py = r['y'] + (ly / ps['h']) * r['h']
    el = d.find_element(By.ID, 'canvas')
    dx = int(round(px - (r['x'] + r['w'] / 2.0)))
    dy = int(round(py - (r['y'] + r['h'] / 2.0)))
    ActionChains(d).move_to_element_with_offset(el, dx, dy).click().perform()

def view(d):
    return py_state(d)['view']

def esc(d, n=1):
    for _ in range(n):
        key(d, Keys.ESCAPE)

def close_view(d, expect_game=True):
    esc(d)
    time.sleep(0.25)
    v = view(d)
    if v != 'game':
        # some overlays use the top-left back icon
        tap_logical(d, 24, 24)
        time.sleep(0.3)
    return view(d)

d = make_driver(1280, 900)
try:
    d.get(URL)
    st = wait_for_state(d, ('start', 'error'), 60)
    assert st['state'] == 'start', st
    click_start_trusted(d)
    ps = wait_game(d)
    time.sleep(0.4)
    ps = py_state(d)
    w, h = ps['w'], ps['h']
    print('READY', {k: ps[k] for k in ('state','w','h','real_w','real_h','best','coins','mode','skin','muted')})
    st = page_state(d)
    print('AUDIO', st['audio'], 'storage', len(st['localStorage']))
    assert st['audio'] and st['audio'][0]['state'] == 'running', st['audio']

    # --- top-bar icons via real clicks ---
    for name, lx in [('achievements', 24), ('history', 58), ('settings', 92), ('weather', 126), ('profile', 160)]:
        tap_logical(d, lx, 24)
        time.sleep(0.35)
        v = view(d)
        print('icon', name, '-> view', v)
        assert v == name, (name, v)
        shot(d, f'ui_{name}.png')
        v2 = close_view(d)
        print('   closed ->', v2, 'state', py_state(d)['state'])
        assert v2 == 'game', (name, v2)
        time.sleep(0.15)

    # --- shop & inventory icons ---
    for name, dx in [('shop', -58), ('inventory', -92)]:
        tap_logical(d, w + dx, 24)
        time.sleep(0.45)
        v = view(d)
        print('icon', name, '-> view', v)
        assert v == name, (name, v)
        shot(d, f'ui_{name}.png')
        v2 = close_view(d)
        print('   closed ->', v2)
        assert v2 == 'game', (name, v2)
        time.sleep(0.15)

    # --- mute button (click) + M key ---
    assert py_state(d)['muted'] is False
    tap_logical(d, w - 24, 24)
    time.sleep(0.25)
    ps = py_state(d)
    save = d.execute_script("return JSON.parse(localStorage.getItem('happybird.v2.10.0:happybird_save.json'));")
    print('mute click -> muted', ps['muted'], 'save_muted', save.get('muted'), 'save_muted_field', ps['save_muted'])
    assert ps['muted'] is True and save.get('muted') is True
    key(d, 'm'); time.sleep(0.25)
    assert py_state(d)['muted'] is False
    key(d, 'm'); time.sleep(0.25)
    assert py_state(d)['muted'] is True

    # --- skin cycle with C / Left ---
    ps0 = py_state(d); key(d, 'c'); time.sleep(0.25); ps1 = py_state(d)
    print('skin', ps0['skin'], '->', ps1['skin'])
    assert ps1['skin'] != ps0['skin']
    key(d, Keys.LEFT); time.sleep(0.25)
    assert py_state(d)['skin'] == ps0['skin']

    # --- mode screen via chip click -> choose Power-Up card by click ---
    gy = ps['ground_y']
    tap_logical(d, w / 2, gy - 85)
    time.sleep(0.45)
    assert view(d) == 'modes'
    shot(d, 'ui_modes.png')
    # card geometry from ModeScreen.layout at this logical size
    ground_y = gy
    card_h = int(max(78, min(118, (ground_y - 30 - 80 - 100 - 14) / 2 - 12)))
    card_y = 80 + (card_h + 12) + card_h / 2
    print('mode card_h', card_h, 'click card 1 at', (w / 2, card_y))
    tap_logical(d, w / 2, card_y)
    time.sleep(0.85)
    ps = py_state(d)
    print('after card click -> view', ps['view'], 'mode', ps['mode'])
    assert ps['view'] == 'game' and ps['mode'] == 'powerup', ps

    # --- Power-Up run: start, flap, pause/resume countdown, crash, restart ---
    key(d, Keys.SPACE); time.sleep(0.35)
    ps = py_state(d); print('powerup start ->', ps['state'], ps['mode'], 'view', ps['view'], 'pipes', ps['pipes'])
    if ps['view'] == 'loadout':
        # v2.6.0+ shows the Gameplay Items stage before the first run in a mode that uses items.
        shot(d, 'ui_loadout.png')
        key(d, Keys.ENTER); time.sleep(0.55)
        ps = py_state(d); print('after loadout confirm ->', ps['state'], ps['mode'], 'view', ps['view'])
        assert ps['state'] == 'ready' and ps['view'] == 'game'
        key(d, Keys.SPACE); time.sleep(0.35)
        ps = py_state(d); print('powerup start (after loadout) ->', ps['state'], ps['mode'], 'pipes', ps['pipes'])
    assert ps['state'] == 'play' and ps['mode'] == 'powerup'
    key(d, Keys.SPACE); time.sleep(0.2)
    shot(d, 'ui_powerup_play.png')
    key(d, 'p'); time.sleep(0.25)
    ps = py_state(d); print('paused ->', ps['paused'], ps['state'])
    assert ps['paused'] is True
    shot(d, 'ui_paused.png')
    key(d, 'p'); time.sleep(0.25)
    ps = py_state(d); print('resume -> paused', ps['paused'], 'resume_cd', ps['resume_cd'])
    assert ps['paused'] is False and ps['resume_cd'] > 0
    time.sleep(1.7)
    # let bird fall to its death without flapping
    t0 = time.time(); ps = py_state(d)
    while time.time() - t0 < 7 and ps['state'] not in ('over',):
        time.sleep(0.2); ps = py_state(d)
    print('after fall ->', ps['state'], 'score', ps['score'], 'over_t', ps['over_t'])
    assert ps['state'] == 'over', ps
    time.sleep(1.4)  # over_t > GAME_OVER_INPUT_DELAY
    shot(d, 'ui_powerup_over.png')
    key(d, Keys.SPACE); time.sleep(0.4)
    ps = py_state(d); print('restart ->', ps['state'], ps['mode'], 'score', ps['score'])
    assert ps['state'] == 'ready' and ps['mode'] == 'powerup'

    # --- back to Classic via keys G, Left, Enter ---
    key(d, 'g'); time.sleep(0.4); assert view(d) == 'modes'
    key(d, Keys.LEFT); time.sleep(0.15)
    key(d, Keys.ENTER); time.sleep(0.85)
    ps = py_state(d); print('back to ->', ps['view'], ps['mode'])
    assert ps['view'] == 'game' and ps['mode'] == 'classic'

    # --- save persistence across reload: muted=True and mode selected ---
    save = d.execute_script("return JSON.parse(localStorage.getItem('happybird.v2.10.0:happybird_save.json'));")
    print('SAVE state before reload: muted', save.get('muted'), 'selected', save.get('modes', {}).get('selected'), 'skin', save.get('skin'))
    assert save.get('muted') is True and save.get('modes', {}).get('selected') == 'classic'
    d.get(URL)
    st = wait_for_state(d, ('start', 'error'), 60)
    assert st['state'] == 'start'
    click_start_trusted(d)
    ps = wait_game(d)
    time.sleep(0.4)
    ps = py_state(d)
    print('AFTER RELOAD:', {k: ps[k] for k in ('state','mode','muted','save_muted','skin','best','coins')})
    assert ps['muted'] is True and ps['save_muted'] is True, ps
    assert ps['mode'] == 'classic'
    st = page_state(d)
    assert st['audio'] and st['audio'][0]['state'] == 'running', st['audio']
    # unmute again
    key(d, 'm'); time.sleep(0.25)
    assert py_state(d)['muted'] is False
    print('UI TEST OK')
finally:
    d.quit()
