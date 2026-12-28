"""Centralized, config-driven AudioManager with caching, cooldowns, priorities, and variations."""
import os
import random
import time

import pygame

from systems.audio.audio_config import AudioConfig, PRIORITY_LEVELS


class AudioManager(object):
    """Manages sound caching, channel allocation, priorities, cooldowns, and variations."""

    def __init__(self, asset_dir, config_path=None, muted=False, clock_fn=None, rng=None):
        self.asset_dir = str(asset_dir)
        self.config = AudioConfig(config_path)
        self.muted = bool(muted)
        self.master = 1.0
        self.group_volume = dict(self.config.groups)
        self.group_volume.setdefault('powerup', 1.0)
        self.group_volume.setdefault('weather', 1.0)

        self._clock = clock_fn or time.monotonic
        self._rng = rng or random.Random(17)
        self._sound_cache = {}
        self._cue_sounds = {}
        self._synth_sounds = {}
        self._loop_sounds = {}
        self._loop_channels = {}
        self._last_played = {}
        self._last_variant = {}
        self._channel_prio = {}
        self.missing_files = []
        self.load_errors = []

        self._load_all()

    def _load_file(self, rel_path):
        if rel_path in self._sound_cache:
            return self._sound_cache[rel_path]
        full = os.path.join(self.asset_dir, rel_path.replace('/', os.sep))
        if not os.path.exists(full):
            if rel_path not in self.missing_files:
                self.missing_files.append(rel_path)
            return None
        if not pygame.mixer.get_init():
            return None
        try:
            snd = pygame.mixer.Sound(full)
            self._sound_cache[rel_path] = snd
            return snd
        except Exception as exc:
            self.load_errors.append('%s: %s' % (rel_path, exc))
            return None

    def _load_all(self):
        for cue_id, spec in self.config.cues.items():
            loaded = []
            for rel in spec.files:
                snd = self._load_file(rel)
                if snd is not None:
                    snd.set_volume(spec.volume)
                    loaded.append(snd)
            if loaded:
                self._cue_sounds[cue_id] = loaded
        for loop_id, spec in self.config.ambient_loops.items():
            snd = self._load_file(spec.file)
            if snd is not None:
                snd.set_volume(spec.volume)
                self._loop_sounds[loop_id] = snd

    def register_synth(self, cue_id, sound):
        if sound is not None:
            self._synth_sounds[cue_id] = sound

    def register_loop_fallback(self, loop_id, sound):
        if sound is not None and loop_id not in self._loop_sounds:
            self._loop_sounds[loop_id] = sound

    def has_cue(self, name):
        return name in self._cue_sounds or name in self._synth_sounds

    def _resolve_cue(self, name):
        hops = 0
        seen = set()
        cur = name
        while cur and hops < 5 and cur not in seen:
            seen.add(cur)
            if cur in self._cue_sounds:
                return cur, self._cue_sounds[cur]
            if cur in self._synth_sounds:
                return cur, [self._synth_sounds[cur]]
            spec = self.config.cues.get(cur)
            cur = spec.fallback if spec else None
            hops += 1
        return None, None

    def _pick_variant(self, cue_id, sounds):
        if len(sounds) == 1:
            return sounds[0]
        last = self._last_variant.get(cue_id)
        choices = [i for i in range(len(sounds)) if i != last]
        idx = self._rng.choice(choices) if choices else 0
        self._last_variant[cue_id] = idx
        return sounds[idx]

    def _effective_volume(self, cue_id, sound):
        spec = self.config.cues.get(cue_id)
        base = spec.volume if spec else sound.get_volume()
        group = spec.group if spec else ('powerup' if cue_id.startswith('pu_') else 'weather' if cue_id.startswith('wx_') else None)
        g_vol = self.group_volume.get(group, 1.0) if group else 1.0
        vol = base * self.master * g_vol
        return 0.0 if vol < 0.0 else 1.0 if vol > 1.0 else vol

    def _pick_channel(self, rank, now):
        if not pygame.mixer.get_init():
            return None, None
        num_ch = pygame.mixer.get_num_channels()
        ch_cfg = self.config.channels
        amb_end = int(ch_cfg.get('ambient_start', 0)) + int(ch_cfg.get('ambient_count', 3))
        crit_ch = int(ch_cfg.get('critical_channel', 3))
        high_chs = [int(c) for c in ch_cfg.get('high_channels', [4, 5]) if c < num_ch]
        sfx_start = int(ch_cfg.get('sfx_start', 6))

        if rank >= PRIORITY_LEVELS['critical'] and crit_ch < num_ch:
            return pygame.mixer.Channel(crit_ch), crit_ch

        if rank >= PRIORITY_LEVELS['high']:
            for cid in high_chs:
                ch = pygame.mixer.Channel(cid)
                if not ch.get_busy():
                    return ch, cid

        for cid in range(max(amb_end, sfx_start), num_ch):
            ch = pygame.mixer.Channel(cid)
            if not ch.get_busy():
                return ch, cid

        if rank >= PRIORITY_LEVELS['high']:
            best_cid = None
            best_key = (rank, now)
            for cid in range(amb_end, num_ch):
                prev_rank, prev_t = self._channel_prio.get(cid, (0, 0.0))
                if (prev_rank, prev_t) < best_key:
                    best_key = (prev_rank, prev_t)
                    best_cid = cid
            if best_cid is not None:
                return pygame.mixer.Channel(best_cid), best_cid
        return None, None

    def play(self, name):
        if self.muted or not name:
            return False
        resolved_id, sounds = self._resolve_cue(name)
        if not sounds:
            return False

        now = self._clock()
        spec = self.config.cues.get(resolved_id)
        if spec and spec.cooldown > 0.0:
            last_t = self._last_played.get(resolved_id, -1e9)
            if (now - last_t) < spec.cooldown:
                return False

        sound = self._pick_variant(resolved_id, sounds)
        vol = self._effective_volume(resolved_id, sound)
        if vol <= 0.001:
            return False

        rank = spec.priority_rank if spec else PRIORITY_LEVELS['normal']
        try:
            sound.set_volume(vol)
            ch, cid = self._pick_channel(rank, now)
            if ch is not None:
                ch.play(sound)
                self._channel_prio[cid] = (rank, now)
            else:
                sound.play()
            self._last_played[resolved_id] = now
            return True
        except pygame.error:
            return False

    def set_ambience(self, targets):
        ch_cfg = self.config.channels
        amb_start = int(ch_cfg.get('ambient_start', 0))
        amb_count = int(ch_cfg.get('ambient_count', 3))
        num_ch = pygame.mixer.get_num_channels() if pygame.mixer.get_init() else 0

        for idx, (name, sound) in enumerate(self._loop_sounds.items()):
            if sound is None:
                continue
            spec = self.config.ambient_loops.get(name)
            base_vol = spec.volume if spec else 1.0
            grp = spec.group if spec else 'weather'
            level = targets.get(name, 0.0)
            vol = 0.0 if self.muted else min(1.0, level * base_vol * self.master * self.group_volume.get(grp, 1.0))
            channel = self._loop_channels.get(name)
            if vol <= 0.003:
                if channel is not None:
                    try:
                        channel.stop()
                    except pygame.error:
                        pass
                    self._loop_channels.pop(name, None)
                continue
            try:
                if channel is None or not channel.get_busy() or channel.get_sound() is not sound:
                    if idx < amb_count and (amb_start + idx) < num_ch:
                        channel = pygame.mixer.Channel(amb_start + idx)
                        channel.play(sound, loops=-1)
                    else:
                        channel = sound.play(loops=-1)
                    self._loop_channels[name] = channel
                if channel is not None:
                    channel.set_volume(vol)
            except pygame.error:
                self._loop_channels.pop(name, None)
