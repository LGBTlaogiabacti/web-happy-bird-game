"""The storefront look shared by the Shop and the Inventory (v2.8.2): awning header, pixel glyphs,
rarity "stages" behind item art, big price / state plates and tag ribbons.

Everything that costs real time (the awning, a stage's gradient and glow, a glyph) is built once and cached.
"""
import math

import pygame

from systems.common.util import short_amount
from systems.ui.theme import CREAM, DARK, GOLD, GREEN, ORANGE, PLUM, PLUM_DARK, RED, WHITE, darken, lighten

AWNINGS = {'shop': ((226, 88, 62), (250, 234, 194)), 'inventory': ((40, 122, 136), (208, 236, 222))}
AWNING_H = 44           # solid part
SCALLOP = 10            # depth of the hanging edge below it
INK = (72, 46, 62)
MUTED = (112, 92, 104)

_awnings = {}
_glyphs = {}
_stages = {}
_STAGE_LIMIT = 48


def mix(a, b, k):
    return tuple(int(x + (y - x) * k) for x, y in zip(a[:3], b[:3]))


def clear_caches():
    _awnings.clear()
    _stages.clear()


# -- the awning ------------------------------------------------------------------------------------------------
def awning(surface, theme):
    """A striped shop awning with a scalloped edge across the top of the window."""
    width = surface.get_width()
    image = _awnings.get((width, theme))
    if image is None:
        if len(_awnings) >= 4:
            _awnings.clear()
        main, light = AWNINGS.get(theme, AWNINGS['shop'])
        image = pygame.Surface((width, AWNING_H + SCALLOP + 4), pygame.SRCALPHA)
        count = max(8, int(round(width / 34.0)))
        step = width / float(count)
        shadow = (16, 20, 40, 90)
        for i in range(count):
            x0, x1 = int(i * step), int((i + 1) * step)
            drop = pygame.Rect(x0, AWNING_H - SCALLOP + 4, x1 - x0, SCALLOP * 2)
            pygame.draw.ellipse(image, shadow, drop)
        for i in range(count):
            x0, x1 = int(i * step), int((i + 1) * step)
            color = main if i % 2 == 0 else light
            tail = pygame.Rect(x0, AWNING_H - SCALLOP, x1 - x0, SCALLOP * 2)
            pygame.draw.ellipse(image, DARK, tail)
            pygame.draw.ellipse(image, darken(color, 0.12), tail.inflate(-4, -4))
            image.fill(color, (x0, 0, x1 - x0, AWNING_H))
            image.fill(lighten(color, 0.22), (x0, 0, x1 - x0, 5))
            image.fill(darken(color, 0.1), (x0, AWNING_H - 8, x1 - x0, 8))
            image.fill(darken(color, 0.22), (x1 - 1, 0, 1, AWNING_H))
        image.fill(DARK, (0, AWNING_H, width, 2))
        _awnings[(width, theme)] = image
    surface.blit(image, (0, 0))


# -- pixel glyphs ----------------------------------------------------------------------------------------------
_ART = {
    'lock': ('..####..', '.#....#.', '.#....#.', '########', '###..###', '###..###', '########'),
    'check': ('.......#', '......##', '.....##.', '#...##..', '##.##...', '.###....', '..#.....'),
    'gift': ('.##..##.', '#..##..#', '########', '########', '.##..##.', '.##..##.', '.######.'),
    'funnel': ('########', '#######.', '.#####..', '..###...', '..##....', '..##....'),
    'star': ('...##...', '...##...', '########', '.######.', '..####..', '.##..##.', '##....##'),
    'lens': ('.####...', '#....#..', '#....#..', '#....#..', '.####...', '....##..', '.....##.'),
}


def glyph(name, color, scale=2):
    key = (name, tuple(color), scale)
    image = _glyphs.get(key)
    if image is None:
        rows = _ART[name]
        image = pygame.Surface((len(rows[0]) * scale, len(rows) * scale), pygame.SRCALPHA)
        for y, row in enumerate(rows):
            for x, cell in enumerate(row):
                if cell == '#':
                    image.fill(color, (x * scale, y * scale, scale, scale))
        _glyphs[key] = image
    return image


# -- the stage behind item art ----------------------------------------------------------------------------------
def stage(size, color, tier, radius=5):
    """Gradient, glow, floor shadow (and for rare things, rays and sparkles) in the item's rarity colour."""
    w, h = size
    key = (w, h, tuple(color), tier, radius)
    image = _stages.get(key)
    if image is not None:
        return image
    if len(_stages) >= _STAGE_LIMIT:
        _stages.clear()
    strip = pygame.Surface((1, 3), pygame.SRCALPHA)
    strip.set_at((0, 0), mix(color, (30, 34, 66), 0.62) + (255,))
    strip.set_at((0, 1), mix(color, (60, 62, 104), 0.28) + (255,))
    strip.set_at((0, 2), mix(color, (255, 250, 226), 0.42) + (255,))
    image = pygame.transform.smoothscale(strip, (w, h))
    cx, cy = w // 2, int(h * 0.50)
    layer = pygame.Surface((w, h), pygame.SRCALPHA)
    if tier >= 3:                                            # a sunburst for rare and better
        rays, reach = 12, max(w, h)
        for i in range(rays):
            a = i * (2 * math.pi / rays) + 0.13
            b = a + math.pi / rays * 0.8
            pygame.draw.polygon(layer, (255, 250, 220, 24 + 8 * (tier - 3)),
                                ((cx, cy), (cx + math.cos(a) * reach, cy + math.sin(a) * reach),
                                 (cx + math.cos(b) * reach, cy + math.sin(b) * reach)))
        image.blit(layer, (0, 0))
        layer.fill((0, 0, 0, 0))
    top = max(12, int(min(w, h) * 0.52))
    for i in range(5):
        layer.fill((0, 0, 0, 0))
        pygame.draw.circle(layer, lighten(color, 0.55) + (30,), (cx, cy), max(2, top - i * top // 6))
        image.blit(layer, (0, 0))
    floor = pygame.Rect(0, 0, int(min(w * 0.6, h * 1.0)), max(6, h // 9))
    floor.center = (cx, h - floor.h // 2 - 5)
    layer.fill((0, 0, 0, 0))
    pygame.draw.ellipse(layer, (20, 16, 40, 80), floor)
    image.blit(layer, (0, 0))
    if tier >= 2:
        for k, (fx, fy) in enumerate(((0.10, 0.62), (0.88, 0.28), (0.80, 0.74), (0.18, 0.22), (0.93, 0.56))[:tier]):
            x, y, s = int(w * fx), int(h * fy), 3 if k % 2 == 0 else 2
            image.fill(WHITE, (x - s, y, 2 * s + 1, 1))
            image.fill(WHITE, (x, y - s, 1, 2 * s + 1))
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=radius)
    image.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    _stages[key] = image
    return image


# -- text helpers ----------------------------------------------------------------------------------------------
def fit_scale(gfx, text, max_w, prefer=2):
    """The largest scale (down from `prefer`) at which `text` fits in max_w."""
    scale = prefer
    while scale > 1 and gfx.width(text, scale) > max_w:
        scale -= 1
    return scale


def title_lines(gfx, text, max_w, scale=2, max_lines=2):
    """(lines, scale): keep the big size if the words fit on max_lines, otherwise step down."""
    while scale > 1:
        lines = gfx.wrap(text, max_w, scale, 99)
        if len(lines) <= max_lines and all(gfx.width(line, scale) <= max_w for line in lines):
            return lines, scale
        scale -= 1
    return gfx.wrap(text, max_w, 1, max_lines), 1


# -- plates and ribbons ----------------------------------------------------------------------------------------
def plate(surface, rect, fill, radius=7, lip=3):
    """A chunky button-like plate: dark frame, fill, light top, shaded lip."""
    r = pygame.Rect(rect)
    pygame.draw.rect(surface, DARK, r, border_radius=radius)
    inner = r.inflate(-4, -4)
    pygame.draw.rect(surface, fill, inner, border_radius=max(0, radius - 2))
    surface.fill(lighten(fill, 0.34), (inner.x + 3, inner.y + 1, max(0, inner.w - 6), 2))
    surface.fill(darken(fill, 0.2), (inner.x + 2, inner.bottom - lip, max(0, inner.w - 4), lip))


def state_plate(gfx, surface, rect, text, fill, icon=None, color=WHITE):
    """A wide plate carrying a state such as OWNED or LOCKED, with its glyph."""
    r = pygame.Rect(rect)
    plate(surface, r, fill)
    image = glyph(icon, color) if icon else None
    extra = image.get_width() + 6 if image else 0
    scale = fit_scale(gfx, text, r.w - 14 - extra)
    if scale == 1 and image is not None:
        scale, image, extra = fit_scale(gfx, text, r.w - 14), None, 0
    text = gfx.fit(text, r.w - 12 - extra, scale)
    x = r.centerx - (gfx.width(text, scale) + extra) // 2
    if image is not None:
        surface.blit(image, (x, r.centery - image.get_height() // 2))
        x += extra
    gfx.text(surface, text, x, r.centery, scale, color, shadow=(0, 0, 0, 80), anchor='ml')


def price_row(gfx, surface, center, price, config, have=None, max_w=170, color=WHITE, poor=(255, 176, 160),
              shadow=(0, 0, 0, 90), scale=2):
    """Coin / gem / fragment amounts centred on `center`, big when they fit. Returns the width drawn."""
    parts = []
    for cid, amount in price.items():
        cur = config.currency(cid)
        if cur is not None:
            parts.append((gfx.currency_icon(cur), short_amount(amount), have is None or have.get(cid, 0) >= amount))
    if not parts:
        return 0

    def total(s):
        return sum(p[0].get_width() + 3 + gfx.width(p[1], s) for p in parts) + 9 * (len(parts) - 1)

    if scale > 1 and total(scale) > max_w:
        scale = 1
    width = total(scale)
    x, y = center[0] - width // 2, center[1]
    for icon, text, ok in parts:
        surface.blit(icon, (x, y - icon.get_height() // 2))
        x += icon.get_width() + 3
        gfx.text(surface, text, x, y, scale, color if ok else poor, shadow=shadow, anchor='ml')
        x += gfx.width(text, scale) + 9
    return width


def tag_color(tag):
    if tag.startswith('-'):
        return RED
    if tag.startswith('SAVE'):
        return GREEN
    if tag in ('NEW', 'EVENT'):
        return ORANGE
    return PLUM


def ribbon(gfx, surface, x, y, text, fill, scale=2, anchor='l', color=WHITE):
    """A tag with a notched tail, readable at a glance. anchor 'l' or 'r'. Returns its rect."""
    w, h = gfx.width(text, scale) + 12, 7 * scale + 6
    r = pygame.Rect(x if anchor == 'l' else x - w, y, w, h)
    pygame.draw.rect(surface, DARK, r.inflate(2, 2), border_radius=4)
    pygame.draw.rect(surface, fill, r, border_radius=3)
    surface.fill(lighten(fill, 0.3), (r.x + 2, r.y + 1, r.w - 4, 2))
    surface.fill(darken(fill, 0.2), (r.x + 2, r.bottom - 3, r.w - 4, 2))
    gfx.text(surface, text, r.centerx, r.centery, scale, color, shadow=(0, 0, 0, 70), anchor='mc')
    return r


def short_tag(tag):
    """'SAVE 25%' -> '-25%': the same fact in less room."""
    if tag.startswith('SAVE '):
        return '-' + tag[5:]
    return tag


def badge(gfx, surface, center, text, fill=RED):
    """A round count / alert bubble."""
    pygame.draw.circle(surface, DARK, center, 9)
    pygame.draw.circle(surface, fill, center, 7)
    if text:
        gfx.text(surface, text, center[0] + 1, center[1], 1, WHITE, anchor='mc')
