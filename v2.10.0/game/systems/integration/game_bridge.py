"""ShopBridge: the ONLY place where the game and the shop systems touch.

The game file calls a handful of methods on `game.shop` (a ShopBridge, or a NullShop when the shop could not
start). Everything else in `systems/` stays free of game code, so each part can be tested without the game.

    start()                          once, after the profile exists
    update(dt)                       every frame (cheap: real work happens about once a second)
    on_emit(event, data)             mirror of Game.emit: weather discoveries, random events
    on_unlock(achievement)           an achievement was earned
    on_run_start(mode)               returns the RunLoadout for this run (BEFORE mode.begin_run())
    on_run_end(...)                  pays the run reward, writes the gameplay history
    value(effect_id) / has(effect_id) what the active gameplay items do in this run
    active_skin(fallback)            the bird skin to draw
    open / close / draw / on_key ... screen routing
"""
import os
import time

from systems.ui.style import dock_bottom
from systems.integration.game_state import GameStateAdapter
from systems.integration.runtime import CosmeticRuntime
from systems.common.util import short_amount
from systems.items.gameplay_item_manager import RunLoadout
from systems.shop.shop_manager import ShopManager
from systems.ui.context import ShopUI
from systems.ui.theme import upper_text
from systems.version import GAME_VERSION

# The shop UI asks for these names; the game's own Audio knows them under other names (and falls back to a
# silent cue when a file is missing, so a missing sound never breaks anything).
UI_SOUNDS = {
    'click': 'shop_click',
    'open': 'shop_open',
    'close': 'shop_close',
    'tab': 'shop_tab',
    'back': 'shop_back',
    'buy': 'shop_buy',
    'deny': 'shop_deny',
    'equip': 'shop_equip',
    'unequip': 'shop_unequip',
    'reward': 'shop_reward',
    'jackpot': 'shop_jackpot',
    'unlock': 'shop_unlock',
    'craft': 'shop_craft',
}
LEGACY_FALLBACK = {
    'click': 'swoosh', 'buy': 'medal_bronze', 'deny': 'pu_deny', 'equip': 'pu_collect',
    'reward': 'milestone', 'jackpot': 'jackpot', 'unlock': 'skin_unlock', 'craft': 'power_up',
}
SHOP_VIEWS = ('shop', 'inventory')
NOTICE_LIFE = 3.2


class _UiAudio(object):
    def __init__(self, audio, asset_root=None):
        self.audio = audio
        self._manager = None
        if asset_root:
            try:
                from systems.audio import AudioManager
                cfg = os.path.join(str(asset_root), 'data', 'audio', 'sounds.json')
                assets = os.path.join(str(asset_root), 'assets')
                if os.path.exists(cfg):
                    self._manager = AudioManager(assets, cfg, muted=getattr(audio, 'muted', False))
            except Exception:
                self._manager = None

    def play(self, name):
        cue = UI_SOUNDS.get(name, name)
        if self._manager is not None:
            self._manager.muted = bool(getattr(self.audio, 'muted', False))
            self._manager.master = float(getattr(self.audio, 'master', 1.0))
            if self._manager.play(cue):
                return
        self.audio.play(LEGACY_FALLBACK.get(name, name))


class NullShop(object):
    """Stands in when the shop systems are missing or failed to start: the game plays exactly like v2.3.0."""
    enabled = False
    problems = ()
    loadout = RunLoadout('')

    def start(self):
        pass

    def update(self, dt):
        pass

    def on_emit(self, event, data):
        pass

    def on_unlock(self, achievement):
        pass

    def on_run_start(self, mode):
        return self.loadout

    def on_run_end(self, *args, **kwargs):
        return None

    def value(self, effect_id, default=0):
        return default

    def extra(self, effect_id, key, default=0):
        return default

    def has(self, effect_id):
        return False

    def active_skin(self, fallback):
        return fallback

    def base_skin_name(self, fallback):
        return fallback

    def on_skin_chosen(self, name):
        pass

    def on_hidden_bird(self, names):
        pass

    def title_override(self):
        return None

    def coins(self):
        return None

    def collection(self):
        return None

    def coin_chip_rect(self):
        return None

    def draw_coin_chip(self, surface, mouse):
        pass

    def register_mode(self, mode_id, effects):
        pass

    def trail_update(self, *a, **k):
        pass

    def trail_draw(self, surface):
        pass

    def trail_clear(self):
        pass

    def open(self, name='shop'):
        return False

    def is_open(self):
        return False

    def typing(self):
        return False

    def draw(self, surface, dt):
        pass

    def draw_notices(self, surface, y=0):
        pass

    def on_key(self, key, text=''):
        return False

    def on_mouse_down(self, pos):
        pass

    def on_mouse_up(self, pos):
        pass

    def on_mouse_motion(self, pos):
        pass

    def on_wheel(self, dy, pos):
        pass

    def flush(self):
        pass

    # v2.5.0 online content: a shop that is off has no online content either
    def shutdown(self):
        pass

    def online_snapshot(self):
        return None

    def online_panel_height(self, key):
        return 40

    def online_head_text(self):
        return 'UNAVAILABLE'

    def draw_online_panel(self, surface, rect, key):
        pass

    def online_button(self, key):
        return 'N/A', False

    def online_toggle(self, key):
        return False

    def online_action(self, key):
        return False


class ShopBridge(object):
    enabled = True

    def __init__(self, game, root, save_dir=None):
        self.game = game
        self.root = str(root)
        data_dir = os.path.join(self.root, 'data')
        # v2.5.0: downloaded content lives next to the save file (the writable folder), never inside a read-only bundle.
        self.online = self._make_online(os.path.join(str(save_dir or self.root), 'downloaded_content'), data_dir)
        self.shop = ShopManager(game.save, data_dir, self.root, view=GameStateAdapter(game),
                                content=self.online.registry if self.online is not None else None)
        self.problems = self.shop.problems
        self.runtime = CosmeticRuntime(game, self.shop, on_item_failure=self._item_failed)
        self.ui = ShopUI(self.shop, game.font, _UiAudio(game.audio, self.root), game.assets,
                         lambda: (game.disp.width, game.disp.height), on_close=self._closed,
                         on_change=self._mark_dirty, asset_root=self.root,
                         skin_factory=self.runtime.skin_factory, pipe_cache=self.runtime.pipe_cache)
        from systems.ui.loadout_screen import LoadoutScreen
        self.loadout_screen = LoadoutScreen(self)
        self.loadout = RunLoadout('')
        self.run_id = None
        self.last_payout = None
        self._dirty = True
        self._tick = 0.0
        self._notices = []                       # [text, age]
        self._notice_cache = {}
        self.shop.equipment.listeners.append(lambda kind, item_id: self._mark_dirty())
        self.shop.events.subscribe('transaction_ok', lambda n, d: self._on_transaction(d))
        self.shop.events.subscribe('daily_claimed', lambda n, d: self._mark_dirty())
        game.profile.title_hook = self.title_override       # the Player Profile shows the equipped Shop title
        self.panel = None
        if self.online is not None:
            from systems.ui.online_panel import OnlinePanel
            self.panel = OnlinePanel(self.ui.gfx, self._item_name)
            self.online.bind(self.shop.inventory.owns, self._content_changed)

    # -- online content (v2.5.0) ---------------------------------------------------------------------------------
    @staticmethod
    def _make_online(content_dir, data_dir):
        try:
            from systems.online.content_updater import OnlineContentService
            return OnlineContentService(content_dir, data_dir, GAME_VERSION)
        except Exception as error:                       # online content is optional: the game plays without it
            print('[online] disabled: %s' % error)
            return None

    def _item_name(self, item_id):
        item = self.shop.items.get(item_id)
        return item.name if item is not None else item_id

    def _item_failed(self, item_id, reason):
        if self.online is not None:
            self.online.report_failure(item_id, reason)

    def _content_changed(self, changes):
        """Main thread, only between runs: installed content changed -> refresh only what is affected."""
        ids = changes.affected
        self.runtime.skin_factory.invalidate(ids)
        self.runtime.pipe_cache.invalidate(ids)
        try:
            from systems.ui import item_card
            item_card._small_cache.clear()
        except Exception:
            pass
        self.shop.catalog.invalidate()
        self._dirty = True
        if changes.added:
            n = len(changes.added)
            self._notice('NEW COSMETIC AVAILABLE' if n == 1 else '%d NEW COSMETICS AVAILABLE' % n)

    def shutdown(self):
        if self.online is not None:
            self.online.shutdown()

    def online_snapshot(self):
        return self.online.snapshot() if self.online is not None else None

    def online_panel_height(self, key):
        from systems.ui.online_panel import PANEL_HEIGHTS
        return PANEL_HEIGHTS.get(key, 40)

    def online_head_text(self):
        return self.panel.head_text(self.online_snapshot()) if self.panel else 'UNAVAILABLE'

    def draw_online_panel(self, surface, rect, key):
        if self.panel is not None:
            self.panel.draw(surface, rect, key, self.online_snapshot())

    def online_button(self, key):
        return self.panel.button(key, self.online_snapshot()) if self.panel else ('N/A', False)

    def online_toggle(self, key):
        return self.panel.toggle(key, self.online_snapshot()) if self.panel else False

    def online_action(self, key):
        return self.panel.perform(key, self.online) if self.panel else False

    # -- start-up ---------------------------------------------------------------------------------------------
    def start(self):
        g = self.game
        legacy = ['bird_' + name for name in self._hidden_birds_found()]
        had_bird = bool(self.shop.equipment.equipped('bird_skin'))
        self.shop.startup(legacy)
        if not had_bird:
            # first launch with the shop: the bird the player already wears in v2.3.0 stays equipped
            self.on_skin_chosen(g.assets.skins[g.skin_index].name)
        self._credit_earlier_progress()
        if self.online is not None:
            self.online.start()                  # schedules the startup check (background; the menu never waits)
        self.runtime.refresh()
        self._adopt_equipped_bird()            # the equipped bird decides the starting skin
        self.runtime.apply_world(force=True)
        if self.shop.welcome_result is not None:
            self._notice('WELCOME GIFT: 150 COINS')
        for line in self.problems[:3]:
            print('[shop] data problem: %s' % line)

    def _hidden_birds_found(self):
        """Names of every built-in or hidden bird the player can use in the game right now."""
        g = self.game
        try:
            return [skin.name for i, skin in enumerate(g.assets.skins) if g.skin_ok(i)]
        except Exception:
            return []

    # -- rewards ---------------------------------------------------------------------------------------------
    def _catalog(self, section):
        try:
            return self.game.profile.catalog.get(section, {})
        except Exception:
            return {}

    def _credit_earlier_progress(self):
        """One transaction that pays what an older save already proves (achievements, weather, events, levels)."""
        g = self.game
        events = []
        try:
            for key, info in self._catalog('achievements').items():
                if g.achievements.has(key):
                    events.append(('achievement', {'key': key, 'tier': info.get('tier')}))
            for wid, info in self._catalog('weather').items():
                if g.weather.tracker.has(wid):
                    events.append(('weather_discovered', {'weather': wid, 'rarity': info.get('rarity')}))
            counts = g.save.data['modes']['powerup'].get('events', {})
            for eid, info in self._catalog('events').items():
                if counts.get(eid, 0) > 0:
                    events.append(('pu_event', {'id': eid, 'rarity': info.get('rarity')}))
            level = int(g.profile.data['level'])
            for lvl in range(2, level + 1):
                events.append(('level', {'level': lvl}))
            state = self.shop.store.state
            state['last_level_credit'] = max(state['last_level_credit'], level)
        except Exception:
            return
        result = self.shop.rewards.pay_batch(events)
        if result is not None and result.ok:
            self._notice('EARLIER PROGRESS PAID')
            self.shop.store.commit(durable=True)

    def _pay(self, name, **data):
        try:
            paid = self.shop.rewards.on_event(name, **data)
        except Exception:
            return
        if paid:
            self.shop.store.commit(durable=False)
            for result in paid:
                self._notice(self._credit_text(result))
            self._mark_dirty()

    @staticmethod
    def _credit_text(result):
        parts = []
        for cid, amount in sorted(getattr(result, 'credited', {}).items()):
            short = {'coins': 'COINS', 'gems': 'GEMS'}.get(cid, 'FRAGMENT')
            parts.append('+%d %s' % (amount, short))
        return ' '.join(parts) or 'REWARD'

    def on_unlock(self, achievement):
        key = getattr(achievement, 'key', None)
        info = self._catalog('achievements').get(key)
        if key and info:
            self._pay('achievement', key=key, tier=info.get('tier'))

    def on_emit(self, event, data):
        if event == 'weather_discovered' and data.get('first'):
            wid = data.get('weather')
            info = self._catalog('weather').get(wid, {})
            self._pay('weather_discovered', weather=wid, rarity=info.get('rarity'))
        elif event == 'pu_event' and data.get('first'):
            eid = data.get('id')
            info = self._catalog('events').get(eid, {})
            self._pay('pu_event', id=eid, rarity=info.get('rarity'))

    def _poll_level(self):
        try:
            level = int(self.game.profile.data['level'])
        except Exception:
            return
        state = self.shop.store.state
        last = state['last_level_credit']
        if level > last:
            for lvl in range(max(2, last + 1), level + 1):
                self._pay('level', level=lvl)
            state['last_level_credit'] = level

    # -- frame update -------------------------------------------------------------------------------------------
    def update(self, dt):
        for n in self._notices:
            n[1] += dt
        if self._notices and self._notices[0][1] > NOTICE_LIFE:
            self._notices.pop(0)
        self._tick += dt
        if self._tick >= 1.0:
            self._tick = 0.0
            self.shop.tick()
            self._poll_level()
        if self.online is not None:              # applies finished downloads, but never during a run
            self.online.update(dt, safe=self.game.state not in ('play', 'dying'))
        if self._dirty and self.game.state != 'play':
            self._dirty = False
            self._apply_cosmetics()

    def _mark_dirty(self):
        self._dirty = True

    def _on_transaction(self, data):
        self._dirty = True

    def _apply_cosmetics(self):
        g = self.game
        if self.runtime.refresh() or self.runtime._world_sig is None:
            pass
        self.runtime.apply_world()
        self._adopt_equipped_bird()
        if g.bird is not None:
            skin = self.active_skin(g.assets.skins[g.skin_index])
            g.bird.skin = skin
            if hasattr(g.bird, 'frames_cache'):
                g.bird.frames_cache.clear()

    # -- bird skin -----------------------------------------------------------------------------------------------
    def active_skin(self, fallback):
        skin = self.runtime.bird_skin()
        return skin if skin is not None else fallback

    def base_skin_name(self, fallback):
        return self.runtime.base_skin_name() or fallback

    def _adopt_equipped_bird(self):
        """The shop's equipment is the source of truth; the game's skin index follows the equipped bird's base."""
        g = self.game
        name = self.runtime.base_skin_name()
        if not name:
            return
        for i, skin in enumerate(g.assets.skins):
            if skin.name == name and i != g.skin_index and g.skin_ok(i):
                g.skin_index = i
                g.save.set(skin=i)
                break

    def on_skin_chosen(self, name):
        """The player cycled the bird with C / arrows: equip the matching built-in bird item."""
        item_id = 'bird_' + name
        if self.shop.items.get(item_id) is not None and self.shop.inventory.owns(item_id):
            if item_id not in self.shop.equipment.equipped('bird_skin'):
                self.shop.equipment.equip(item_id)
                self.shop.store.commit(durable=False)
                self.runtime.refresh()
                self._dirty = True

    def on_hidden_bird(self, names):
        self.shop.sync_legacy_birds(['bird_' + n for n in names])

    def title_override(self):
        held = self.shop.equipment.equipped('title')
        item = self.shop.items.get(held[0]) if held else None
        return item.name if item is not None else None

    def coins(self):
        return self.shop.currency.balance('coins')

    def collection(self):
        """(owned, total, equipped cosmetic names) for the Player Profile. Secret items count once found."""
        owned = [i for i in self.shop.inventory.owned_items() if i is not None and i.is_cosmetic]
        total = sum(1 for i in self.shop.items.all() if i.is_cosmetic)
        worn = []
        for slot in ('bird_skin', 'trail', 'badge'):
            for item_id in self.shop.equipment.equipped(slot):
                item = self.shop.items.get(item_id)
                if item is not None:
                    worn.append(item.name)
        return len(owned), total, worn

    # -- runs ------------------------------------------------------------------------------------------------------
    def on_run_start(self, mode):
        run = getattr(self.game.profile, 'run', None)
        self.run_id = getattr(run, 'id', None)
        token = '%s:%s' % (self.run_id, mode.id) if self.run_id is not None else None
        try:
            self.loadout = self.shop.gameplay.begin_run(mode.id, token)
        except Exception:
            self.loadout = RunLoadout(mode.id)
        self.last_payout = None
        self.runtime.clear_trail()
        if self.loadout.consumed:
            self._mark_dirty()
        return self.loadout

    def on_run_end(self, record, score, new_best, medal, entry=None):
        """Pay the run reward and write the gameplay history. Never raises into the game."""
        loadout = self.shop.gameplay.end_run()
        if loadout is None:
            loadout = self.loadout
        self.loadout = RunLoadout('')
        if not record:
            return None
        summary = {'mode': record.get('mode'), 'pipes': record.get('pipes', 0), 'secs': record.get('secs', 0.0),
                   'medal': medal, 'new_best': new_best, 'events_survived': record.get('survived', 0),
                   'powerups': record.get('powerups', 0), 'run_id': record.get('id')}
        percent = int(round(loadout.value('coin_bonus') * 100))
        try:
            payout = self.shop.rewards.pay_run(summary, percent)
            usage = {'run': int(record.get('id') or 0), 'mode': str(record.get('mode') or ''),
                     'ts': time.time(), 'items': loadout.item_ids(), 'coins': payout.coins if payout.paid else 0,
                     'score': int(score)}
            ledger = self.shop.store.state['usage']
            ledger.insert(0, usage)
            del ledger[200:]
            if entry is not None:                                    # the game's own run history (clean_history keeps these)
                if usage['items']:
                    entry['items'] = list(usage['items'])
                if usage['coins']:
                    entry['coins'] = usage['coins']
            self.shop.store.commit(durable=True)
            self.last_payout = payout if payout.paid else None
            self._mark_dirty()
            return {'items': usage['items'], 'coins': usage['coins']}
        except Exception:
            return None

    # -- gameplay-item effects (read by Power-Up Mode) -----------------------------------------------------------------
    def value(self, effect_id, default=0):
        return self.loadout.value(effect_id, default)

    def extra(self, effect_id, key, default=0):
        return self.loadout.extra(effect_id, key, default)

    def has(self, effect_id):
        return self.loadout.has(effect_id)

    def register_mode(self, mode_id, effects):
        self.shop.gameplay.register_mode(mode_id, effects)

    # -- trail -----------------------------------------------------------------------------------------------------
    def trail_update(self, dt, x, y, emitting, drift=0.0):
        self.runtime.update_trail(dt, x, y, emitting, drift)

    def trail_draw(self, surface):
        self.runtime.draw_trail(surface)

    def trail_clear(self):
        self.runtime.clear_trail()

    # -- screens -------------------------------------------------------------------------------------------------------
    def open(self, name='shop'):
        g = self.game
        if g.state != 'ready':
            return False
        g.view = name
        self.ui.open(name)
        return True

    def _closed(self):
        g = self.game
        if g.view in SHOP_VIEWS:
            g.view = 'game'
        self._dirty = True
        self.shop.store.commit(durable=False)

    def is_open(self):
        return self.game.view in SHOP_VIEWS and self.ui.is_open

    def typing(self):
        return self.is_open() and self.ui.typing

    def draw(self, surface, dt):
        self.ui.inset = self.game.notice_inset()
        self.ui.draw(surface, dt, self.game_mouse())

    @staticmethod
    def game_mouse():
        import pygame
        return pygame.mouse.get_pos()

    def on_key(self, key, text=''):
        return self.ui.on_key(key, text)

    def on_mouse_down(self, pos):
        self.ui.on_mouse_down(pos, 1)

    def on_mouse_up(self, pos):
        self.ui.on_mouse_up(pos, 1)

    def on_mouse_motion(self, pos):
        self.ui.on_mouse_motion(pos, (1, 0, 0))

    def on_wheel(self, dy, pos):
        self.ui.on_wheel(dy, pos)

    # -- coin chip on the start screen -------------------------------------------------------------------------
    def coin_chip_rect(self):
        import pygame
        d = self.game.disp                          # on the sand below the ground strip: nothing else lives there
        width = 34 + self.ui.gfx.width(short_amount(self.coins()), 2)
        return pygame.Rect((d.width - width) // 2, d.ground_y + 22, width, 22)

    def draw_coin_chip(self, surface, mouse):
        import pygame
        rect = self.coin_chip_rect()
        hover = rect.collidepoint(mouse)
        pygame.draw.rect(surface, (84, 56, 71), rect, border_radius=11)
        pygame.draw.rect(surface, (120, 84, 100) if hover else (66, 44, 58), rect.inflate(-4, -4), border_radius=9)
        self.ui.gfx.price_line(surface, rect.right - 9, rect.centery, {'coins': self.coins()}, self.shop.config,
                               scale=2, anchor='r', color=(255, 255, 255))

    # -- small notices (rewards earned while playing) ---------------------------------------------------------------------
    def _notice(self, text):
        self._notices.append([text, 0.0])
        del self._notices[:-3]

    def draw_notices(self, surface, y=None):
        """Small reward pills near the bottom of the sky (clear of the HUD, the toasts and the title)."""
        if not self._notices or self.game.view in SHOP_VIEWS or self.game.view == 'settings':
            return
        import pygame
        font = self.game.font
        w = surface.get_width()
        step, x = -1, w // 2
        if y is None:
            g = self.game
            y = g.disp.ground_y - 150
            if g.state == 'over' and g.view == 'game':           # Game Over: under PLAY AGAIN and the XP bar,
                y, step = g.over_layout()['button'].bottom + 65, 1   # never on the run statistics
            elif g.state == 'ready' and g.view == 'game':        # main screen: the open sky beside BEST
                y, step, x = int(g.disp.ground_y * 0.34), 1, w - 58
            elif g.state == 'ready' and g.view == 'loadout':     # above its buttons
                y = g.disp.height - g.notice_inset() - 52
            elif g.state == 'ready' and g.view == 'achievements':     # the gallery: above its key hints
                y = g.disp.height - 28 - g.notice_inset()
            elif g.state == 'ready':                             # menus: below the content
                y = dock_bottom(g.view, g.disp.height)
                if g.toast is not None or g.profile_ui.banner_active:
                    y -= 34
        for text, age in reversed(self._notices):
            img = self._notice_cache.get(text)
            if img is None:
                img = font.render(upper_text(text), 1, (255, 236, 160))
                if len(self._notice_cache) > 24:
                    self._notice_cache.clear()
                self._notice_cache[text] = img
            fade = 1.0 if age < NOTICE_LIFE - 0.6 else max(0.0, (NOTICE_LIFE - age) / 0.6)
            pill = pygame.Surface((img.get_width() + 16, img.get_height() + 8), pygame.SRCALPHA)
            pygame.draw.rect(pill, (30, 22, 46, int(220 * fade)), pill.get_rect(), border_radius=8)
            pygame.draw.rect(pill, (255, 214, 120, int(255 * fade)), pill.get_rect(), 1, border_radius=8)
            tmp = img.copy()
            tmp.set_alpha(int(255 * fade))
            pill.blit(tmp, (8, 4))
            spot = pill.get_rect(midbottom=(x, y))
            spot.right = min(spot.right, w - 4)                 # a long reward line stays on screen
            surface.blit(pill, spot)
            y += step * (pill.get_height() + 4)

    def flush(self):
        self.shop.store.commit(durable=True)
