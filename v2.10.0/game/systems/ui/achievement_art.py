"""Achievement artwork at run time: a medal = one of the four bodies + the achievement's own emblem.

The pictures are PNGs under assets/achievements/ (painted by tools/build_achievement_art.py).  Nothing is loaded
until it is first shown; composed medals are cached at the size they were asked for, and the cache is capped, so
a collection of 158 never sits in memory all at once.  The stored tier is still 'platinum' - SAPPHIRE is only the
name and look the fourth tier is presented with.
"""
import os
import time
from collections import OrderedDict

import pygame

ART_TIER = {'bronze': 'bronze', 'silver': 'silver', 'gold': 'gold', 'platinum': 'sapphire'}
TIER_NAME = {'bronze': 'BRONZE', 'silver': 'SILVER', 'gold': 'GOLD', 'platinum': 'SAPPHIRE'}
TIER_COLOR = {'bronze': (224, 142, 82), 'silver': (200, 214, 230), 'gold': (255, 206, 66), 'platinum': (84, 168, 255)}
TIER_DEEP = {'bronze': (118, 62, 38), 'silver': (84, 96, 122), 'gold': (150, 100, 22), 'platinum': (26, 62, 150)}
TIERS = ('bronze', 'silver', 'gold', 'platinum')

EARNED, LOCKED, SEALED = 'earned', 'locked', 'sealed'

#: art tier -> (centre x, centre y, radius) of the enamel field, in units of the 100 x 100 medal square.
#: The same table as tools/achievement_art/frames.py (a test keeps the two equal).
FIELDS = {'bronze': (50.0, 47.5, 31.0), 'silver': (50.0, 46.0, 30.0), 'gold': (50.0, 53.0, 29.5),
          'sapphire': (50.0, 50.0, 30.0)}
CANVAS = 256
FRAME_BUDGET = 0.007            # seconds of medal building allowed in one frame before placeholders are used
CACHE_BYTES = 10 * 1024 * 1024
KEPT_SIZES = 96                 # medals up to this size share the cache; bigger ones are few and replaced first


class MedalArt(object):
    def __init__(self, folder, limit=CACHE_BYTES):
        self.folder = str(folder)
        self.limit = limit
        self._bodies = {}                    # body name -> 256px surface (ten small files, kept)
        self._cache = OrderedDict()          # (kind, ...) -> surface, least recently used first
        self.bytes = 0
        self._spent = 0.0
        self.pending = 0                     # medals that had to wait for a later frame
        self.missing = set()

    # -- loading ------------------------------------------------------------------------------
    def _load(self, *parts):
        try:
            image = pygame.image.load(os.path.join(self.folder, *parts))
        except (pygame.error, OSError):
            self.missing.add('/'.join(parts))
            return None
        return image.convert_alpha() if pygame.display.get_surface() is not None else image

    def body(self, name):
        image = self._bodies.get(name)
        if image is None:
            image = self._load('medals', name + '.png') or self._stand_in(name)
            self._bodies[name] = image
        return image

    @staticmethod
    def _stand_in(name):
        """A plain disc, so a damaged install still shows something instead of crashing."""
        tier = name.split('_')[0]
        color = {'bronze': (170, 108, 66), 'silver': (170, 180, 196), 'gold': (214, 170, 56),
                 'sapphire': (60, 120, 200)}.get(tier, (120, 108, 130))
        image = pygame.Surface((CANVAS, CANVAS), pygame.SRCALPHA)
        pygame.draw.circle(image, (48, 32, 46), (128, 128), 124)
        pygame.draw.circle(image, color, (128, 128), 116)
        pygame.draw.circle(image, (70, 50, 70), (128, 128), 82)
        return image

    # -- cache --------------------------------------------------------------------------------
    def _get(self, key):
        image = self._cache.get(key)
        if image is not None:
            self._cache.move_to_end(key)
        return image

    def _put(self, key, image):
        self._cache[key] = image
        self.bytes += image.get_width() * image.get_height() * 4
        while self.bytes > self.limit and len(self._cache) > 1:
            _, old = self._cache.popitem(last=False)
            self.bytes -= old.get_width() * old.get_height() * 4
        return image

    def clear(self):
        self._cache.clear()
        self.bytes = 0

    def begin_frame(self):
        self._spent = 0.0
        self.pending = 0

    # -- medals -------------------------------------------------------------------------------
    def medal(self, key, tier, state=EARNED, size=64, wait=False):
        """The medal of achievement `key` at `size` pixels.  With wait=True a medal that would overrun this
        frame's budget is returned as an empty body and built on a later frame."""
        size = int(size)
        cache_key = ('medal', key, tier, state, size)
        image = self._get(cache_key)
        if image is not None:
            return image
        if wait and self._spent >= FRAME_BUDGET:
            self.pending += 1
            return self.blank(tier, size)
        started = time.perf_counter()
        image = self._compose(key, tier, state)
        if size != CANVAS:
            image = pygame.transform.smoothscale(image, (size, size))
        self._put(cache_key, image)
        self._spent += time.perf_counter() - started
        return image

    def blank(self, tier, size):
        """The unlit body of a tier, with nothing on it."""
        cache_key = ('blank', tier, int(size))
        image = self._get(cache_key)
        if image is None:
            body = self.body(ART_TIER.get(tier, 'bronze') + '_locked')
            image = self._put(cache_key, pygame.transform.smoothscale(body, (int(size), int(size))))
        return image

    def empty(self, tier, size):
        """The lit body of a tier without an emblem (tallies and the empty showcase)."""
        cache_key = ('empty', tier, int(size))
        image = self._get(cache_key)
        if image is None:
            body = self.body(ART_TIER.get(tier, 'bronze'))
            image = self._put(cache_key, pygame.transform.smoothscale(body, (int(size), int(size))))
        return image

    def _compose(self, key, tier, state):
        art = ART_TIER.get(tier, 'bronze')
        cx, cy, r = FIELDS[art]
        unit = CANVAS / 100.0
        image = self.body(art if state == EARNED else art + '_locked').copy()
        centre = (int(round(cx * unit)), int(round(cy * unit)))
        if state == SEALED:
            lid = self.body('seal')
            span = int(round(2 * r * unit * 0.98))
            lid = pygame.transform.smoothscale(lid, (span, span))
            image.blit(lid, lid.get_rect(center=centre))
            return image
        emblem = self._load('emblems', key + '.png')
        if emblem is None:
            return image
        span = int(round(2 * r * unit * 1.02))
        emblem = pygame.transform.smoothscale(emblem, (span, span))
        if state == LOCKED:                  # engraved in stone: the shape shows, the colours do not
            emblem = pygame.transform.grayscale(emblem)
            emblem.fill((96, 90, 122), special_flags=pygame.BLEND_RGB_MULT)
            emblem.fill((26, 22, 40), special_flags=pygame.BLEND_RGB_ADD)
        image.blit(emblem, emblem.get_rect(center=centre))
        return image

    def padlock(self, size):
        cache_key = ('padlock', int(size))
        image = self._get(cache_key)
        if image is None:
            image = self._put(cache_key, pygame.transform.smoothscale(self.body('padlock'), (int(size), int(size))))
        return image

    def silhouette(self, image, cache_key):
        """A white copy of a medal that keeps its outline: the mask the glint is cut with."""
        key = ('mask',) + tuple(cache_key)
        mask = self._get(key)
        if mask is None:
            mask = image.copy()
            mask.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
            self._put(key, mask)
        return mask
