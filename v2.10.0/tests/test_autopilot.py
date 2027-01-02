import os, sys, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hb_web import *

URL = os.environ.get('HB_URL', 'http://127.0.0.1:8766/')
TARGET = 3
d = make_driver(1280, 900)
try:
    d.get(URL)
    st = wait_for_state(d, ('start', 'error'), 60)
    assert st['state'] == 'start', st
    st = click_start_trusted(d)
    assert st['state'] == 'playing', st
    ps = wait_game(d)
    print('READY:', json.dumps({k: ps[k] for k in ('state','w','h','real_w','real_h','best','coins','mode','mixer','sounds','sounds_total','skin')}))
    time.sleep(0.4)

    d.execute_script("""
      (function(){
        const canvas = document.getElementById('canvas');
        const keyOpts = {key:' ', code:'Space', keyCode:32, which:32, bubbles:true, cancelable:true};
        function press() {
          canvas.dispatchEvent(new KeyboardEvent('keydown', keyOpts));
          canvas.dispatchEvent(new KeyboardEvent('keyup', keyOpts));
        }
        const A = window.__hbAuto = {flaps:0, active:true, states:0, score:0, target: arguments[0], stopFlap:false, done:false, maxY:0};
        const prevProbe = window.hbProbe;
        window.hbProbe = function(text) {
          prevProbe(text);
          if (!A.active) return;
          let s; try { s = JSON.parse(text); } catch(e) { return; }
          A.last = s; A.states++;
          A.score = s.score;
          if (s.state === 'ready') { press(); return; }
          if (s.state === 'play') {
            if (s.score >= A.target) { A.stopFlap = true; return; }
            if (A.stopFlap) return;
            const pipes = s.pipes_info || [];
            if (!pipes.length) return;
            let target = null;
            for (const p of pipes) { if (p[0] + 90 > s.bird[0]) { target = p; break; } }
            if (!target) return;
            const gapCenter = target[1] + target[2] / 2;
            const targetTop = gapCenter - s.bird_h / 2;
            const by = s.bird[1], vy = s.bird[2];
            if (vy > -50 && by > targetTop + 26) { press(); A.flaps++; }
          }
          if (s.state === 'over' || s.state === 'dying') { A.done = true; }
        };
        function poll() {
          if (!A.active) return;
          window.__hbRequest = 'state';
          setTimeout(poll, 4);
        }
        poll();
      })(arguments[0]);
    """, TARGET)

    # wait for score target or death
    t0 = time.time(); last = None; shot_play = False
    while time.time() - t0 < 25:
        ps = py_state(d)
        last = ps
        if ps['state'] == 'play' and ps['score'] >= 1 and not shot_play:
            shot_play = True
            shot(d, 'auto_play.png')
        if ps['state'] == 'over':
            break
        if ps['state'] == 'ready' and time.time() - t0 > 3:
            print('unexpected ready again')
            break
        time.sleep(0.15)
    auto = d.execute_script("const A=window.__hbAuto; return A?{flaps:A.flaps,states:A.states,score:A.score,stopFlap:A.stopFlap,done:A.done}:null;")
    print('AUTO:', auto)
    ps = py_state(d)
    print('AFTER FLIGHT:', json.dumps({k: ps[k] for k in ('state','score','best','best_before','over_t','run_secs','pipes')}))
    assert ps['state'] == 'over', ps
    shot(d, 'auto_over.png')

    # save contents immediately after game over
    save = d.execute_script("return JSON.parse(localStorage.getItem('happybird.v2.10.0:happybird_save.json'));")
    print('SAVE best=', save.get('best'), 'pipes_total=', save.get('pipes_total'), 'history0=', (save.get('history') or [None])[0])
    keys = d.execute_script("return Object.keys(localStorage).sort();")
    print('KEYS:', keys, {k: len(d.execute_script('return localStorage.getItem(arguments[0])', k)) for k in keys})

    # restart with space after game-over button is active
    time.sleep(1.2)
    d.execute_script("window.__hbAuto.active = false;")
    key(d, Keys.SPACE)
    time.sleep(0.4)
    ps = py_state(d)
    print('AFTER RESTART KEY:', ps['state'], 'score', ps['score'], 'best', ps['best'])
    assert ps['state'] == 'ready' and ps['score'] == 0 and ps['best'] == TARGET, ps
    save = d.execute_script("return JSON.parse(localStorage.getItem('happybird.v2.10.0:happybird_save.json'));")
    assert save.get('best') == TARGET

    # reload -> best persisted in fresh page
    d.get(URL)
    st = wait_for_state(d, ('start', 'error'), 60)
    assert st['state'] == 'start', st
    click_start_trusted(d)
    ps = wait_game(d)
    print('AFTER RELOAD:', {k: ps[k] for k in ('state','best','save_best','coins','mode','skin')})
    assert ps['best'] == TARGET and ps['save_best'] == TARGET, ps
    keys = d.execute_script("return Object.keys(localStorage).sort();")
    print('KEYS after reload:', keys)
    print('AUTOPILOT TEST OK')
finally:
    d.quit()
