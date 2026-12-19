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
    def __init__(self, game, shop):
        self.game = game
        self.shop = shop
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
            self._skin = self.skin_factory.compose(self.loadout)
        except Exception:                                  # never let a cosmetic problem stop the game
            self._skin = None
        return self.loadout is not None and self.loadout.signature() != old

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
            g.assets.pipes = self.pipe_cache.pipes_for(lo.pipe)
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
