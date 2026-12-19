import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hb_web import *
d = make_driver(1280, 900)
try:
    d.get(URL)
    time.sleep(0.25)
    shot(d, 'final_loading.png')
    st = wait_for_state(d, ('start','error'), 60)
    assert st['state']=='start', st
    shot(d, 'final_start.png')
    d.find_element(By.ID, 'start-btn').click()
    ps = wait_game(d)
    time.sleep(0.6)
    ps = py_state(d); st = page_state(d)
    print('READY', {k: ps[k] for k in ('state','w','h','real_w','real_h','best','coins','mode','mixer','sounds','sounds_total')}, 'audio', st['audio'])
    assert ps['state']=='ready' and st['audio'][0]['state']=='running' and ps['mixer']
    print('SMOKE OK')
finally:
    d.quit()
