import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hb_web import *
URL = os.environ.get('HB_URL', 'http://127.0.0.1:8766/')

def expect_logical(rw, rh):
    s = 1.0
    if rw < 400 or rh < 600:
        s = max(400.0 / rw, 600.0 / rh)
    return max(400, round(rw * s)), max(600, round(rh * s))

d = make_driver(1280, 900)
try:
    d.get(URL)
    st = wait_for_state(d, ('start', 'error'), timeout=60)
    assert st['state'] == 'start', st
    # enter fullscreen from the start overlay via trusted click
    d.find_element(By.ID, 'fullscreen-btn').click()
    time.sleep(1.2)
    st = page_state(d)
    print('FULLSCREEN:', 'fsEl=', st['fullscreenElement'], 'class=', st['fullscreenClass'], 'inner=', st['inner'], 'label=', st['fsBtn']['label'], 'state=', st['state'])
    if st['fullscreenElement']:
        # exit again for the rest of the resize test
        d.execute_script("window.toggleHappyBirdFullscreen();")
        time.sleep(1.0)
        print('EXIT FS:', page_state(d)['fullscreenElement'], page_state(d)['inner'])
        d.set_window_size(1280, 900); time.sleep(0.6)
    click_start_trusted(d)
    ps = wait_game(d)
    print('READY', ps['state'], 'logical', (ps['w'], ps['h']), 'real', (ps['real_w'], ps['real_h']))

    for (ww, hh) in [(1100, 800), (900, 650), (700, 900), (480, 850), (900, 500), (500, 420), (1366, 768)]:
        d.set_window_size(ww, hh)
        time.sleep(1.4)
        st = page_state(d); ps = py_state(d)
        iw, ih = st['inner']
        exp = expect_logical(iw, ih)
        print(f'win={ww}x{hh} inner={iw}x{ih} canvasAttr={st["canvasAttr"]["w"]}x{st["canvasAttr"]["h"]} canvasRect={st["canvasRect"]["w"]}x{st["canvasRect"]["h"]} logical={ps["w"]}x{ps["h"]} real={ps["real_w"]}x{ps["real_h"]} expect={exp}')
        assert (st['canvasAttr']['w'], st['canvasAttr']['h']) == (iw, ih), 'canvas attr should match viewport'
        assert (ps['real_w'], ps['real_h']) == (iw, ih), 'SDL real size should match viewport'
        assert (ps['w'], ps['h']) == exp, f'logical mismatch {ps["w"]}x{ps["h"]} vs {exp}'
        assert st['canvasRect']['w'] == iw and st['canvasRect']['h'] == ih
        shot(d, f'resize_{ww}x{hh}.png')

    # resize during play
    d.set_window_size(1280, 900); time.sleep(1.2)
    key(d, Keys.SPACE)  # first action starts? (state ready -> play)
    time.sleep(0.25)
    ps = py_state(d)
    print('after space:', ps['state'], ps['bird'], 'best', ps['best'])
    if ps['state'] != 'play':
        key(d, Keys.SPACE); time.sleep(0.2); ps = py_state(d); print('after space2:', ps['state'], ps['bird'])
    d.set_window_size(800, 900); time.sleep(0.5)
    ps = py_state(d); print('midrun portrait:', ps['state'], 'logical', ps['w'], ps['h'], 'grace', ps['grace'], 'bird', ps['bird'])
    d.set_window_size(1000, 500); time.sleep(0.5)
    ps = py_state(d); print('midrun landscape small:', ps['state'], 'logical', ps['w'], ps['h'], 'real', ps['real_w'], ps['real_h'], 'grace', ps['grace'], 'bird', ps['bird'])
    shot(d, 'resize_midrun.png')
finally:
    d.quit()
