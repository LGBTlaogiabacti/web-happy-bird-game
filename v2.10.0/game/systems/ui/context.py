"""ShopUI: owns the Shop and Inventory screens and forwards input to whichever one is open.

The game talks only to this class (through integration/game_bridge.py):
    ui.open('shop' | 'inventory')   ui.draw(surface, dt, mouse)   ui.on_key / on_mouse_* / on_wheel
    ui.is_open                      ui.close()
"""
from systems.render.icon_factory import IconFactory
from systems.render.skin_factory import SkinFactory
from systems.render.trail_system import TrailEmitter
from systems.render.world_skins import PipeSkinCache
from systems.ui.inventory_screen import InventoryScreen
from systems.ui.preview_screen import PreviewScene
from systems.ui.shop_screen import ShopScreen
from systems.ui.theme import Gfx


class ShopUI(object):
    def __init__(self, shop, font, audio, assets, size_fn, on_close=None, on_change=None, asset_root=None,
                 skin_factory=None, pipe_cache=None):
        self.shop = shop
        self.gfx = Gfx(font, audio)
        self.assets = assets
        self.size = size_fn
        self._on_close = on_close
        self._on_change = on_change
        self.skin_factory = skin_factory or SkinFactory(assets.skins)
        self.pipe_cache = pipe_cache or PipeSkinCache(assets.pipes)
        self.icons = IconFactory(asset_root, self.skin_factory, assets, self.pipe_cache, TrailEmitter)
        self.scene = PreviewScene(self.gfx, assets, self.skin_factory, self.pipe_cache, TrailEmitter)
        self.screens = {}
        self.current = None
        self.glide = {}              # animated positions of the tab markers, shared by both screens
        self.clock = 0.0
        self.inset = 0               # bottom pixels taken by a notification right now

    # screens call these through `ctx`
    def close(self):
        if self.current is not None:
            self.current.close()
        self.current = None
        if self._on_close:
            self._on_close()

    def switch(self):
        target = 'inventory' if self.current is self.screens.get('shop') else 'shop'
        self.open(target)

    def after_shop_change(self):
        if self._on_change:
            self._on_change()

    @property
    def is_open(self):
        return self.current is not None

    def _screen(self, name):
        if name not in self.screens:
            self.screens[name] = (ShopScreen if name == 'shop' else InventoryScreen)(self)
        return self.screens[name]

    def open(self, name='shop'):
        if self.current is not None:
            self.current.close()
        self.current = self._screen(name)
        self.current.open()

    # -- forwarding ------------------------------------------------------------------------------------------
    def draw(self, surface, dt, mouse):
        if self.current is not None:
            self.clock += min(dt, 0.1)
            self.current.draw(surface, dt, mouse)

    def on_key(self, key, text=''):
        return self.current.on_key(key, text) if self.current is not None else False

    def on_mouse_down(self, pos, button=1):
        if self.current is not None:
            self.current.on_mouse_down(pos, button)

    def on_mouse_up(self, pos, button=1):
        if self.current is not None:
            self.current.on_mouse_up(pos, button)

    def on_mouse_motion(self, pos, buttons=(0, 0, 0)):
        if self.current is not None:
            self.current.on_mouse_motion(pos, buttons)

    def on_wheel(self, dy, pos):
        if self.current is not None:
            self.current.on_wheel(dy, pos)

    @property
    def typing(self):
        return self.current is not None and self.current.search.focused
