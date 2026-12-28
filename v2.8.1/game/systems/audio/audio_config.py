"""Configuration loader and validator for data/audio/sounds.json (pure Python, no pygame)."""
import os

from systems.common.jsonio import load_json
from systems.common.util import is_num

PRIORITY_LEVELS = {
    'low': 0,
    'normal': 1,
    'high': 2,
    'critical': 3,
}


class CueSpec(object):
    """Validated specification for a single sound cue."""
    __slots__ = ('id', 'category', 'group', 'files', 'volume', 'cooldown', 'priority', 'priority_rank', 'fallback')

    def __init__(self, cue_id, category, group, files, volume, cooldown, priority, fallback=None):
        self.id = cue_id
        self.category = category
        self.group = group
        self.files = tuple(files)
        self.volume = float(volume)
        self.cooldown = float(cooldown)
        self.priority = priority
        self.priority_rank = PRIORITY_LEVELS[priority]
        self.fallback = fallback


class LoopSpec(object):
    """Validated specification for an ambient loop."""
    __slots__ = ('id', 'file', 'volume', 'group')

    def __init__(self, loop_id, file_path, volume, group='weather'):
        self.id = loop_id
        self.file = file_path
        self.volume = float(volume)
        self.group = group


class AudioConfig(object):
    """Loads and validates data/audio/sounds.json without requiring pygame."""

    def __init__(self, config_path=None):
        self.version = '2.4.1'
        self.channels = {
            'total': 16,
            'ambient_start': 0,
            'ambient_count': 3,
            'critical_channel': 3,
            'high_channels': [4, 5],
            'sfx_start': 6,
        }
        self.groups = {}
        self.cues = {}
        self.ambient_loops = {}
        self.errors = []
        self.warnings = []
        if config_path and os.path.exists(config_path):
            self.load(config_path)

    def load(self, config_path):
        data, err = load_json(config_path)
        if err:
            self.errors.append(err)
            return
        if not isinstance(data, dict):
            self.errors.append('sounds.json must be a JSON object')
            return
        self.version = str(data.get('version', '2.4.1'))
        if isinstance(data.get('channels'), dict):
            self.channels.update(data['channels'])
        groups = data.get('groups', {})
        if isinstance(groups, dict):
            for gid, val in groups.items():
                if is_num(val) and 0.0 <= float(val) <= 1.0:
                    self.groups[str(gid)] = float(val)
                else:
                    self.warnings.append('group %s: volume must be 0..1' % gid)

        loops = data.get('ambient_loops', {})
        if isinstance(loops, dict):
            for lid, raw in loops.items():
                if not isinstance(raw, dict) or not isinstance(raw.get('file'), str):
                    self.errors.append('ambient_loops.%s: missing "file"' % lid)
                    continue
                vol = float(raw.get('volume', 1.0)) if is_num(raw.get('volume', 1.0)) else 1.0
                vol = max(0.0, min(1.0, vol))
                grp = str(raw.get('group', 'weather'))
                self.ambient_loops[str(lid)] = LoopSpec(str(lid), raw['file'], vol, grp)

        cues = data.get('cues', {})
        if not isinstance(cues, dict):
            self.errors.append('cues must be an object')
            return
        for cid, raw in cues.items():
            if not isinstance(raw, dict):
                self.errors.append('cues.%s: must be an object' % cid)
                continue
            files = []
            if isinstance(raw.get('files'), list):
                files = [str(f) for f in raw['files'] if isinstance(f, str) and f.strip()]
            elif isinstance(raw.get('file'), str) and raw['file'].strip():
                files = [raw['file'].strip()]
            if not files:
                self.warnings.append('cues.%s: no audio files listed' % cid)
            vol = float(raw.get('volume', 0.8)) if is_num(raw.get('volume', 0.8)) else 0.8
            vol = max(0.0, min(1.0, vol))
            cd = float(raw.get('cooldown', 0.0)) if is_num(raw.get('cooldown', 0.0)) else 0.0
            cd = max(0.0, cd)
            prio = str(raw.get('priority', 'normal')).lower()
            if prio not in PRIORITY_LEVELS:
                self.warnings.append('cues.%s: unknown priority %r, using normal' % (cid, prio))
                prio = 'normal'
            cat = str(raw.get('category', 'general'))
            grp = str(raw.get('group', cat))
            fb = raw.get('fallback')
            fb = str(fb) if isinstance(fb, str) and fb.strip() else None
            self.cues[str(cid)] = CueSpec(str(cid), cat, grp, files, vol, cd, prio, fb)
