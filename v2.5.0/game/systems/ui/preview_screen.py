"""Live preview: a small animated scene (sky, clouds, pipes, ground, a flapping bird with its trail).

The scene is drawn from a Loadout (see systems/items/cosmetic_manager.py). A PreviewState builds that Loadout
with the PURE function EquipmentManager.simulate(), so previewing never touches the real equipment or the save:
leaving the shop simply drops the PreviewState.
"""
import math

import pygame

from systems.items.cosmetic_manager import resolve_loadout
from systems.ui.theme import DARK, WHITE

FRAME_ORDER = (0, 1, 2, 1)


class PreviewState(object):
    """What the player is trying on: the real equipment plus pinned items plus the selected one."""

    def __init__(self, shop):
        self.shop = shop
        self.pinned = []

    def toggle_pin(self, item_id):
        if item_id in self.pinned:
            self.pinned.remove(item_id)
            return False
        self.pinned.append(item_id)
        del self.pinned[:-6]
        return True

    def clear(self):
        del self.pinned[:]

    def loadout(self, extra_ids=()):
        """Loadout object for: equipped + pinned + extra (the selected item or the items of a bundle)."""
        shop = self.shop
        held = shop.equipment.loadout()
        for iid in list(self.pinned) + list(extra_ids):
            item = shop.items.get(iid)
            if item is not None and item.is_cosmetic:
                held, _gone = shop.equipment.simulate(held, iid)
        return resolve_loadout(held, shop.items, shop.equipment.layers())

    def actual_loadout(self):
        shop = self.shop
        return resolve_loadout(shop.equipment.loadout(), shop.items, shop.equipment.layers())


def _cloud_surface(color, alpha, scale=2):
    s = pygame.Surface((26, 13), pygame.SRCALPHA)
    c = tuple(color)
    shade = tuple(int(v * 0.88) for v in c)
    pygame.draw.circle(s, c, (8, 8), 5)
    pygame.draw.circle(s, c, (14, 6), 6)
    pygame.draw.circle(s, c, (19, 9), 4)
    pygame.draw.rect(s, c, (6, 8, 15, 5))
    pygame.draw.rect(s, shade, (6, 12, 15, 1))
    s = pygame.transform.scale(s, (26 * scale, 13 * scale))
    s.set_alpha(alpha)
    return s


class PreviewScene(object):
    def __init__(self, gfx, assets, skin_factory, pipe_cache, trail_cls, default_cloud=(255, 255, 255)):
        self.gfx = gfx
        self.assets = assets
        self.skins = skin_factory
        self.pipes = pipe_cache
        self.trail_cls = trail_cls
        self.default_cloud = tuple(getattr(assets, 'cloud_color', default_cloud))
        self.t = 0.0
        self._emitter = None
        self._emitter_id = None
        self._clouds = {}
        self._ground = None

    # -- helpers -------------------------------------------------------------------------------------------------
    def _trail_for(self, item):
        if item is None or self.trail_cls is None:
            self._emitter, self._emitter_id = None, None
            return None
        if self._emitter_id != item.id:
            self._emitter = self.trail_cls.from_item(item, seed=3)
            self._emitter_id = item.id
        return self._emitter

    def _cloud(self, loadout):
        item = loadout.cloud
        if item is not None and not item.render.get('default'):
            key = (tuple(item.render['color']), int(item.render.get('alpha', 235)))
        else:
            key = (self.default_cloud, 215)
        surf = self._clouds.get(key)
        if surf is None:
            surf = _cloud_surface(key[0], key[1])
            self._clouds[key] = surf
        return surf

    def _ground_strip(self):
        if self._ground is None:
            ground = getattr(self.assets, 'ground', None)
            if ground is not None:
                self._ground = ground.subsurface((0, 0, ground.get_width(), min(24, ground.get_height()))).copy()
        return self._ground

    # -- drawing -------------------------------------------------------------------------------------------------
    def draw(self, surface, rect, loadout, dt, demo=None):
        """Draw the scene inside `rect`. `demo` is a gameplay Item to illustrate (or None)."""
        self.t += min(dt, 0.1)
        t = self.t
        rect = pygame.Rect(rect)
        old_clip = surface.get_clip()
        surface.set_clip(rect.clip(old_clip))
        assets = self.assets
        sky = getattr(assets, 'sky', {}).get('day', (112, 190, 255))
        surface.fill(sky, rect)
        bg = getattr(assets, 'bg', {}).get('day')
        strip = self._ground_strip()
        ground_h = strip.get_height() if strip is not None else 18
        ground_y = rect.bottom - ground_h
        if bg is not None:
            off = int(t * 8) % bg.get_width()
            by = ground_y - (bg.get_height() - int(getattr(assets, 'ground_h', 112)))
            for k in (0, 1):
                surface.blit(bg, (rect.x - off + k * bg.get_width(), by))
        cloud = self._cloud(loadout)
        for i, (speed, yf) in enumerate(((11, 0.16), (17, 0.34), (7, 0.08))):
            x = rect.right - int((t * speed + i * 83) % (rect.w + cloud.get_width())) 
            surface.blit(cloud, (x, rect.y + int(rect.h * yf)))
        # pipes
        pipe_imgs = self.pipes.pipes_for(loadout.pipe) if self.pipes else {}
        pipe = pipe_imgs.get('green')
        gap_h = 58
        gap_top = rect.y + int(rect.h * 0.30)
        speed = 58
        if pipe is not None:
            flipped = pygame.transform.flip(pipe, False, True)
            spacing = max(150, rect.w // 2 + 60)
            for k in range(2):
                px = rect.x + rect.w - int((t * speed + k * spacing) % (spacing * 2)) + 20
                surface.blit(pipe, (px, gap_top + gap_h))
                surface.blit(flipped, (px, gap_top - flipped.get_height()))
        if strip is not None:
            off = int(t * speed) % strip.get_width()
            for k in (0, 1):
                surface.blit(strip, (rect.x - off + k * strip.get_width(), ground_y))
        # bird + trail
        skin = self.skins.compose(loadout)
        bx = rect.x + int(rect.w * 0.30)
        by = gap_top + gap_h // 2 + int(math.sin(t * 3.2) * 7)
        trail = self._trail_for(loadout.trail)
        if trail is not None:
            trail.update(dt, bx - 8, by + 2, True, speed)
            trail.draw(surface)
        frame = skin.frames[FRAME_ORDER[int(t * 9) % 4]]
        angle = math.cos(t * 3.2) * -10
        img = pygame.transform.rotate(frame, angle) if abs(angle) > 2 else frame
        surface.blit(img, img.get_rect(center=(bx, by)))
        if demo is not None:
            self._demo(surface, rect, demo, bx, by, t)
        surface.set_clip(old_clip)
        pygame.draw.rect(surface, DARK, rect, 2, border_radius=3)

    # -- gameplay item illustrations ----------------------------------------------------------------------------
    def _demo(self, surface, rect, item, bx, by, t):
        gfx = self.gfx
        eff = (item.effect or {}).get('id')
        value = (item.effect or {}).get('value', 1)
        if eff == 'start_shields':
            for k in range(int(value)):
                r = 20 + k * 5 + int(math.sin(t * 4 + k) * 1.5)
                pygame.draw.circle(surface, (150, 215, 255), (bx, by), r, 2)
            gfx.text(surface, 'SHIELD x%d' % int(value), rect.centerx, rect.y + 8, 1, WHITE, outline=DARK, anchor='tc')
        elif eff == 'pickup_reach':
            phase = (t * 1.4) % 1.0
            r = int(14 + (1.0 + value * 3) * 26 * phase)
            pygame.draw.circle(surface, (255, 226, 92), (bx, by), r, 1)
            sx = int(bx + 60 - phase * 34)
            pygame.draw.polygon(surface, (255, 226, 92), [(sx, by - 8), (sx + 3, by - 2), (sx + 9, by - 2), (sx + 4, by + 2),
                                                          (sx + 6, by + 8), (sx, by + 4), (sx - 6, by + 8), (sx - 4, by + 2),
                                                          (sx - 9, by - 2), (sx - 3, by - 2)])
            gfx.text(surface, 'POWER-UPS COME TO YOU', rect.centerx, rect.y + 8, 1, WHITE, outline=DARK, anchor='tc')
        elif eff in ('score_bonus', 'coin_bonus'):
            phase = (t * 0.9) % 1.0
            label = ('+%d' % (1 + int(value))) if eff == 'score_bonus' else '+%d%% COINS' % int(round(value * 100))
            gfx.text(surface, label, bx + 24, int(by - 14 - phase * 26), 1, (255, 226, 92), outline=DARK, anchor='tl')
        elif eff == 'weather_scanner':
            chip = pygame.Rect(rect.x + 6, rect.y + 6, 92, 18)
            pygame.draw.rect(surface, DARK, chip, border_radius=4)
            pygame.draw.rect(surface, (54, 70, 110), chip.inflate(-2, -2), border_radius=3)
            gfx.text(surface, 'SUNNY  0:%02d' % (59 - int(t) % 60), chip.centerx, chip.centery, 1, WHITE, anchor='mc')
        elif eff == 'event_warning':
            if int(t * 3) % 2 == 0:
                pygame.draw.polygon(surface, (255, 190, 60), [(rect.centerx, rect.y + 6), (rect.centerx + 11, rect.y + 26),
                                                              (rect.centerx - 11, rect.y + 26)])
                gfx.text(surface, '!', rect.centerx, rect.y + 17, 1, DARK, anchor='mc')
            gfx.text(surface, 'EVENT IN %.1fS' % (value + 1.6), rect.centerx, rect.y + 32, 1, WHITE, outline=DARK, anchor='tc')
