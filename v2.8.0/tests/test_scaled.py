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

def expect_logical(rw, rh):
    s = 1.0
    if rw < 400 or rh < 600:
        s = max(400.0 / rw, 600.0 / rh)
    return max(400, round(rw * s)), max(600, round(rh * s))

d = make_driver(900, 500)
try:
    d.get(URL)
    st = wait_for_state(d, ('start', 'error'), 60)
    print('START overlay inner', st['inner'], 'fsBtn', st['fsBtn'], 'overlays', st['overlays'])
    shot(d, 'scaled_start_900x426.png')
    assert st['state'] == 'start'
    d.find_element(By.ID, 'start-btn').click()
    ps = wait_game(d)
    time.sleep(0.4)
    st = page_state(d); ps = py_state(d)
    iw, ih = st['inner']; exp = expect_logical(iw, ih)
    print('READY inner', (iw, ih), 'canvasAttr', (st['canvasAttr']['w'], st['canvasAttr']['h']), 'canvasRect', st['canvasRect'], 'logical', (ps['w'], ps['h']), 'real', (ps['real_w'], ps['real_h']), 'expected', exp)
    assert (ps['w'], ps['h']) == exp == tuple((st['canvasAttr']['w'], st['canvasAttr']['h'])) or (ps['w'], ps['h']) == exp
    assert (ps['real_w'], ps['real_h']) == (iw, ih)
    assert st['canvasRect']['w'] == iw and st['canvasRect']['h'] == ih
    shot(d, 'scaled_ready_900x426.png')
    lw, lh = ps['w'], ps['h']

    # click achievements icon under x/y scaling
    tap_logical(d, 24, 24); time.sleep(0.35)
    ps = py_state(d); print('ach icon ->', ps['view']); assert ps['view'] == 'achievements'
    shot(d, 'scaled_achievements.png')
    key(d, Keys.ESCAPE); time.sleep(0.3); assert py_state(d)['view'] == 'game'

    # open shop under scaling
    tap_logical(d, lw - 58, 24); time.sleep(0.45)
    ps = py_state(d); print('shop icon ->', ps['view']); assert ps['view'] == 'shop'
    shot(d, 'scaled_shop_900x426.png')

    # rotate/resize while the shop is open (landscape -> portrait window)
    d.set_window_size(500, 760); time.sleep(1.5)
    st2 = page_state(d); ps2 = py_state(d)
    iw2, ih2 = st2['inner']; exp2 = expect_logical(iw2, ih2)
    print('rotated in shop: inner', (iw2, ih2), 'logical', (ps2['w'], ps2['h']), 'real', (ps2['real_w'], ps2['real_h']), 'expected', exp2, 'view', ps2['view'])
    assert (ps2['w'], ps2['h']) == exp2 and (ps2['real_w'], ps2['real_h']) == (iw2, ih2)
    assert ps2['view'] == 'shop'
    shot(d, 'scaled_shop_portrait.png')
    key(d, Keys.ESCAPE); time.sleep(0.3)
    assert py_state(d)['view'] == 'game'

    # rotate back to landscape small and click mode chip + power-up card
    d.set_window_size(900, 500); time.sleep(1.5)
    st = page_state(d); ps = py_state(d)
    iw, ih = st['inner']; exp = expect_logical(iw, ih)
    print('back landscape: inner', (iw, ih), 'logical', (ps['w'], ps['h']), 'expected', exp)
    assert (ps['w'], ps['h']) == exp
    lw, lh, gy = ps['w'], ps['h'], ps['ground_y']
    tap_logical(d, lw / 2, gy - 85); time.sleep(0.45)
    ps = py_state(d); print('mode chip ->', ps['view']); assert ps['view'] == 'modes'
    shot(d, 'scaled_modes_900x426.png')
    card_h = int(max(78, min(118, (gy - 30 - 80 - 100 - 14) / 2 - 12)))
    tap_logical(d, lw / 2, 80 + (card_h + 12) + card_h / 2); time.sleep(0.85)
    ps = py_state(d); print('powerup card ->', ps['view'], ps['mode']); assert ps['view'] == 'game' and ps['mode'] == 'powerup'

    # run, pause, die, restart at scaled landscape size; synthetic trust via WebDriver keys
    key(d, Keys.SPACE); time.sleep(0.35)
    ps = py_state(d)
    if ps['view'] == 'loadout':
        # v2.6.0+ Gameplay Items stage before the first Power-Up run; Enter confirms, then Space starts.
        shot(d, 'scaled_loadout.png')
        key(d, Keys.ENTER); time.sleep(0.55)
        ps = py_state(d); print('after loadout confirm ->', ps['state'], ps['view'])
        assert ps['state'] == 'ready' and ps['view'] == 'game'
    key(d, Keys.SPACE); time.sleep(0.25)
    shot(d, 'scaled_powerup_play.png')
    key(d, 'p'); time.sleep(0.25); assert py_state(d)['paused'] is True
    key(d, 'p'); time.sleep(0.25); assert py_state(d)['paused'] is False
    t0 = time.time(); ps = py_state(d)
    while time.time() - t0 < 8 and ps['state'] != 'over':
        time.sleep(0.2); ps = py_state(d)
    print('scaled run ended ->', ps['state']); assert ps['state'] == 'over'
    time.sleep(1.4)
    shot(d, 'scaled_gameover.png')
    key(d, Keys.SPACE); time.sleep(0.4)
    ps = py_state(d); print('restart ->', ps['state'], ps['mode']); assert ps['state'] == 'ready'
    key(d, 'g'); time.sleep(0.4); key(d, Keys.LEFT); time.sleep(0.15); key(d, Keys.ENTER); time.sleep(0.85)
    ps = py_state(d); print('classic ->', ps['view'], ps['mode']); assert ps['mode'] == 'classic'

    # smaller landscape window -> 500x346 CSS, logical ~867x600
    d.set_window_size(500, 420); time.sleep(1.5)
    st = page_state(d); ps = py_state(d)
    iw, ih = st['inner']; exp = expect_logical(iw, ih)
    print('small landscape: inner', (iw, ih), 'logical', (ps['w'], ps['h']), 'real', (ps['real_w'], ps['real_h']), 'expected', exp, 'canvas', (st['canvasAttr']['w'], st['canvasAttr']['h']), 'rect', st['canvasRect'])
    assert (ps['w'], ps['h']) == exp and (ps['real_w'], ps['real_h']) == (iw, ih)
    assert st['canvasRect']['w'] == iw and st['canvasRect']['h'] == ih
    lw, lh, gy = ps['w'], ps['h'], ps['ground_y']
    shot(d, 'scaled_ready_500x346.png')
    # click mute (right side) then unmute
    tap_logical(d, lw - 24, 24); time.sleep(0.3)
    ps = py_state(d); print('mute click small ->', ps['muted']); assert ps['muted'] is True
    tap_logical(d, lw - 24, 24); time.sleep(0.3)
    ps = py_state(d); print('unmute click small ->', ps['muted']); assert ps['muted'] is False
    # click mode chip -> modes -> Esc
    tap_logical(d, lw / 2, gy - 85); time.sleep(0.45)
    assert py_state(d)['view'] == 'modes'
    key(d, Keys.ESCAPE); time.sleep(0.6)
    assert py_state(d)['view'] == 'game'
    # click profile chip? profile icon at (160,24) then Esc
    tap_logical(d, 160, 24); time.sleep(0.35)
    ps = py_state(d); print('profile icon small ->', ps['view']); assert ps['view'] == 'profile'
    key(d, Keys.ESCAPE); time.sleep(0.3); assert py_state(d)['view'] == 'game'
    print('SCALED TEST OK')
finally:
    d.quit()
