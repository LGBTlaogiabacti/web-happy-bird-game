import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hb_web import *

# 1) A real Python startup failure in a broken copy of the site.
d = make_driver(1000, 760)
try:
    d.get(BROKEN_URL)
    time.sleep(0.8)
    shot(d, 'error_loading.png')
    st = wait_for_state(d, ('start', 'error'), 60)
    print('BROKEN SITE before start:', st['state'], 'overlays:', st['overlays'])
    assert st['state'] == 'start'
    st = click_start_trusted(d)
    if st['state'] != 'error':
        st = wait_for_state(d, ('error',), 20)
    print('BROKEN SITE state:', st['state'], 'overlays:', st['overlays'])
    print('errorText:', st['errorText'][:300])
    if st['state'] != 'error':
        print('logs:', json.dumps(st['logs'][-8:], indent=1))
        raise SystemExit(1)
    assert st['overlays'] == {'loading': False, 'start': False, 'error': True}
    assert 'did not start' in st['errorText'].lower() and 'main.py' in st['errorText'].lower(), st['errorText']
    shot(d, 'error_overlay.png')
    # reload button works
    d.find_element(By.ID, 'reload-btn').click()
    time.sleep(0.5)
finally:
    d.quit()

# 2) Runtime showHappyBirdError hook in a healthy build.
d = make_driver(1000, 760)
try:
    d.get(URL)
    wait_for_state(d, ('start', 'error'), 60)
    click_start_trusted(d)
    wait_game(d)
    d.execute_script("window.showHappyBirdError('simulated runtime error for overlay test');")
    time.sleep(0.3)
    st = page_state(d)
    print('HOOK state:', st['state'], 'overlays:', st['overlays'], 'errorText:', st['errorText'])
    assert st['state'] == 'error' and st['overlays'] == {'loading': False, 'start': False, 'error': True}
    assert st['errorText'] == 'simulated runtime error for overlay test'
    shot(d, 'error_hook.png')
    print('ERROR OVERLAY TEST OK')
finally:
    d.quit()
