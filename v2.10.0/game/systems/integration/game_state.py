"""GameStateAdapter: lets the shop READ the game's existing achievement, weather, event and profile systems.

The shop never keeps its own copy of any of this. Every answer is looked up in the game when asked, so the
existing systems stay the single source of truth. Every lookup is wrapped: a game that is half way through
starting up (or a data oddity) answers "not yet" instead of raising.
"""
from systems.shop.unlocks import GameStateView


def _safe(fn, default):
    try:
        return fn()
    except Exception:
        return default


class GameStateAdapter(GameStateView):
    def __init__(self, game):
        self.game = game

    # -- achievements ----------------------------------------------------------------------------------------
    def _ach_info(self, key):
        return _safe(lambda: self.game.profile.catalog['achievements'].get(key), None)

    def achievement_done(self, key):
        return _safe(lambda: bool(self.game.achievements.has(key)), False)

    def achievement_name(self, key):
        info = self._ach_info(key)
        return info['name'] if info else None

    # -- level ----------------------------------------------------------------------------------------------
    def level(self):
        return _safe(lambda: int(self.game.profile.data['level']), 1)

    # -- weather ---------------------------------------------------------------------------------------------
    def weather_found(self, wid):
        return _safe(lambda: bool(self.game.weather.tracker.has(wid)), False)

    def weather_name(self, wid):
        return _safe(lambda: self.game.profile.catalog['weather'][wid]['name'], None)

    def weather_count(self):
        return _safe(lambda: int(self.game.weather.tracker.count), 0)

    # -- random events (Power-Up Mode) ----------------------------------------------------------------------------
    def _event_counts(self):
        return _safe(lambda: self.game.save.data['modes']['powerup'].get('events', {}), {}) or {}

    def event_seen(self, eid):
        return _safe(lambda: self._event_counts().get(eid, 0) > 0, False)

    def event_name(self, eid):
        return _safe(lambda: self.game.profile.catalog['events'][eid]['name'], None)

    def event_count(self):
        return _safe(lambda: sum(1 for v in self._event_counts().values() if v > 0), 0)

    # -- profile statistics -----------------------------------------------------------------------------------
    def stat(self, name):
        g = self.game
        if name == 'level':
            return self.level()
        if name == 'achievements':
            return _safe(lambda: int(g.achievements.count), 0)
        if name == 'weather_found':
            return self.weather_count()
        if name == 'events_seen':
            return self.event_count()
        totals = _safe(lambda: g.profile.stats.totals(), None)
        if not totals:
            return 0
        if name == 'best_score':
            return int(totals.get('best', 0))
        if name == 'games':
            return int(totals.get('games', 0))
        if name == 'pipes':
            return int(totals.get('pipes', 0))
        if name == 'playtime_hours':
            return float(totals.get('playtime', 0.0)) / 3600.0
        return 0

    def mode_ids(self):
        return _safe(lambda: tuple(m.id for m in self.game.modes.ordered()), ())
