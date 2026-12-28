"""CosmeticRuntime: puts the player's equipped cosmetics into the running game (pygame side).

Visual only. It never touches hitboxes, masks, physics or balance: a composed bird has the base skin's size,
masks and feather colours, and accessories are drawn into a padded canvas around it.

    runtime.bird_skin()          the Skin-like object for the bird right now
    runtime.refresh()            re-read the equipment; returns True when something visible changed
    runtime.apply_world()        recolour pipes / clouds when the equipped pipe or cloud skin changed
    runtime.update_trail(dt, x, y, emitting, drift) / runtime.draw_trail(surface)
"""
from systems.items.cosmetic_manager import resolve_loadout
from systems.render.skin_factory import SkinFactory
from systems.render.trail_system import TrailEmitter
from systems.render.world_skins import PipeSkinCache

CLOUD_BASE_ALPHA = 215          # the game's own cloud alpha (make_cloud)


class CosmeticRuntime(object):
    def __init__(self, game, shop, on_item_failure=None):
        self.game = game
        self.shop = shop
        self.on_item_failure = on_item_failure       # v2.5.0: callback(item_id, error) for a downloaded item that fails
        self.skin_factory = SkinFactory(game.assets.skins)
        self.pipe_cache = PipeSkinCache(game.assets.pipes)       # keeps the ORIGINAL pipes for the default skin
        self.original_cloud = game.assets.cloud_color
        self.loadout = None
        self._world_sig = None
        self._trail = None
        self._trail_id = None
        self._skin = None
        self.refresh()

    # -- reading the equipment ---------------------------------------------------------------------------
    def refresh(self):
        old = self.loadout.signature() if self.loadout is not None else None
        try:
            self.loadout = resolve_loadout(self.shop.equipment.loadout(), self.shop.items, self.shop.equipment.layers())
            self._compose_safely()
        except Exception:                                  # never let a cosmetic problem stop the game
            self._skin = None
        return self.loadout is not None and self.loadout.signature() != old

    def _compose_safely(self):
        """Compose the bird. If a DOWNLOADED item breaks the renderer, report exactly that item (it is quarantined or
        restored from its backup) and draw without it, instead of losing the whole loadout on every refresh."""
        try:
            self._skin = self.skin_factory.compose(self.loadout)
            return
        except Exception as error:
            lo = self.loadout
            bad = [i for i in [lo.skin] + list(lo.accessories) if i is not None and getattr(i, 'remote', False)]
            if not bad:
                raise
            for item in bad:
                self._report(item, error)
            if lo.skin in bad:
                lo.skin = None
            lo.accessories = [a for a in lo.accessories if a not in bad]
        self._skin = self.skin_factory.compose(self.loadout)

    def _report(self, item, error):
        if self.on_item_failure is not None:
            try:
                self.on_item_failure(item.id, repr(error))
            except Exception:
                pass

    def bird_skin(self):
        """The composed skin, or None when the plain built-in skin should be used."""
        return self._skin

    def base_skin_name(self):
        """Name of the built-in skin the equipped bird is based on (blue, red, yellow, black, ghost)."""
        skin = self._skin
        return getattr(skin, 'base_name', None) if skin is not None else None

    # -- world ---------------------------------------------------------------------------------------------
    def apply_world(self, force=False):
        """Recolour the pipes and clouds. Cheap when nothing changed."""
        lo = self.loadout
        if lo is None:
            return False
        sig = (lo.pipe.id if lo.pipe else '', lo.cloud.id if lo.cloud else '')
        if sig == self._world_sig and not force:
            return False
        self._world_sig = sig
        g = self.game
        try:
            try:
                g.assets.pipes = self.pipe_cache.pipes_for(lo.pipe)
            except Exception as error:
                if lo.pipe is None or not getattr(lo.pipe, 'remote', False):
                    raise
                self._report(lo.pipe, error)               # a bad downloaded pipe skin: report it, show the default pipes
                lo.pipe = None
                g.assets.pipes = self.pipe_cache.pipes_for(None)
            g.pipe_art.height = 0                          # forces the pipe images to be rebuilt
            g.pipe_art.ensure(g.disp.height)
        except Exception:
            pass
        try:
            cloud = lo.cloud
            if cloud is None or cloud.render.get('default'):
                g.assets.cloud_color = self.original_cloud
                alpha = CLOUD_BASE_ALPHA
            else:
                g.assets.cloud_color = tuple(cloud.render['color'])
                alpha = int(round(CLOUD_BASE_ALPHA * cloud.render.get('alpha', 255) / 255.0))
            g.backdrop.resize(g.disp.width, g.disp.height)
            seen = set()
            for c in g.backdrop.clouds:
                img = c['img']
                if id(img) not in seen:
                    seen.add(id(img))
                    img.set_alpha(alpha)
        except Exception:
            pass
        return True

    # -- trail ---------------------------------------------------------------------------------------------
    def _emitter(self):
        item = self.loadout.trail if self.loadout is not None else None
        if item is None:
            self._trail, self._trail_id = None, None
        elif item.id != self._trail_id:
            self._trail = TrailEmitter.from_item(item)
            self._trail_id = item.id
        return self._trail

    def update_trail(self, dt, x, y, emitting, drift=0.0):
        em = self._emitter()
        if em is not None:
            em.update(dt, x, y, emitting, drift)

    def clear_trail(self):
        if self._trail is not None:
            self._trail.clear()

    def draw_trail(self, surface):
        if self._trail is not None and self._trail.parts:
            self._trail.draw(surface)
