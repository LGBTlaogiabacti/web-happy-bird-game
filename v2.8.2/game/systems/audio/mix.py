"""Volume rules of v2.6.0 (pure Python, no pygame).

final = designed cue volume x MASTER x category slider [x sub-category slider] [x built-in gain]

Categories:  sfx (game, medal, achievement, profile and shop sounds)   powerup ('pu_' cues)
             weather -> rain / wind / snow (ambient loops), thunder, alerts (weather stingers)
The game ships no background music, so there is no music slider.
"""

VOLUME_KEYS = ('master', 'sfx', 'powerup', 'weather', 'rain', 'wind', 'snow', 'thunder', 'alerts')
DEFAULTS = {key: 100 for key in VOLUME_KEYS}

# Rain was too loud in v2.5.0: its effective level is 20 % lower. This is the ONLY place the reduction is applied
# (the loop itself and the WEATHER entries are unchanged); slider 100 means this new normal level.
RAIN_GAIN = 0.8
LOOP_GAIN = {'rain': RAIN_GAIN}


def clean_percent(value, default=100):
    """An int 0..100 from whatever a save file holds: numbers are clamped, everything else -> default."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return default
    return int(round(min(100, max(0, value))))


def cue_scale(name, groups):
    """Product of the category sliders (fractions) that apply to a one-shot cue. MASTER is applied by the caller."""
    g = lambda key: groups.get(key, 1.0)
    if name == 'pu_thunder':                      # the Lightning Storm event is both a power-up cue and thunder
        return g('powerup') * g('thunder')
    if name.startswith('pu_'):
        return g('powerup')
    if name == 'wx_thunder':
        return g('weather') * g('thunder')
    if name.startswith('wx_'):
        return g('weather') * g('alerts')
    return g('sfx')


def loop_level(name, level, master, groups):
    """Channel volume (0..1) of an ambient loop whose weather-driven level is `level`."""
    raw = level * master * groups.get('weather', 1.0) * groups.get(name, 1.0)
    return max(0.0, min(1.0, raw)) * LOOP_GAIN.get(name, 1.0)
