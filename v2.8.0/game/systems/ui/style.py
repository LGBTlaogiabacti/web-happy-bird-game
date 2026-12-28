"""The shared look of the menus (v2.8.0): backdrop, headings, raised plates, tabs and screen transitions.

Everything expensive is built once and cached; a transition keeps one screen copy and frees it when done.
"""
import pygame

from systems.ui.theme import CREAM, DARK, ORANGE, PLUM_DARK, SAND, WHITE, darken, lighten

GOLD = (255, 214, 84)
TRANSITION_SECONDS = 0.18
_backdrop = {}          # window size -> surface (only the current size is kept)


def backdrop(surface, alpha=165):
    """Dusk gradient behind every menu: one opaque surface per window size, faded with a single alpha value."""
    size = surface.get_size()
    veil = _backdrop.get(size)
    if veil is None:
        _backdrop.clear()
        strip = pygame.Surface((1, 4))
        for y, color in enumerate(((16, 36, 66), (28, 52, 82), (44, 46, 76), (50, 30, 54))):
            strip.set_at((0, y), color)
        veil = _backdrop[size] = pygame.transform.smoothscale(strip.convert(), size)
    veil.set_alpha(int(alpha))
    surface.blit(veil, (0, 0))


def plate(surface, rect, fill=SAND, border=DARK, radius=7):
    """A raised card: drop shadow, frame, fill, a light top edge and a shaded bottom edge."""
    r = pygame.Rect(rect)
    if r.w < 12 or r.h < 12:
        pygame.draw.rect(surface, border, r, border_radius=radius)
        pygame.draw.rect(surface, fill, r.inflate(-4, -4), border_radius=max(0, radius - 1))
        return r
    pygame.draw.rect(surface, (26, 24, 40), r.move(0, 3), border_radius=radius)
    pygame.draw.rect(surface, border, r, border_radius=radius)
    inner = r.inflate(-4, -4)
    pygame.draw.rect(surface, fill, inner, border_radius=max(0, radius - 1))
    edge = max(3, radius - 2)
    surface.fill(lighten(fill, 0.38), (inner.x + edge, inner.y + 1, inner.w - 2 * edge, 2))
    surface.fill(darken(fill, 0.16), (inner.x + edge, inner.bottom - 3, inner.w - 2 * edge, 2))
    return r


def ornament(surface, center_x, y, half_width):
    """A gold rule with three diamonds, under a screen title."""
    for side in (-1, 1):
        near, far = center_x + side * 14, center_x + side * half_width
        pygame.draw.line(surface, DARK, (near, y + 1), (far, y + 1), 3)
        pygame.draw.line(surface, GOLD, (near, y), (far, y), 1)
        for x, size in ((far, 3), (near, 2)):
            pygame.draw.polygon(surface, GOLD, ((x, y - size), (x + size, y), (x, y + size), (x - size, y)))
    pygame.draw.polygon(surface, DARK, ((center_x, y - 6), (center_x + 6, y), (center_x, y + 6), (center_x - 6, y)))
    pygame.draw.polygon(surface, GOLD, ((center_x, y - 4), (center_x + 4, y), (center_x, y + 4), (center_x - 4, y)))


def approach(store, key, target, now, rate=16.0):
    """A value that glides to `target`; `store` remembers it. The first sight of a key starts at the target."""
    value, then = store.get(key, (target, now))
    step = min(1.0, max(0.0, now - then) * rate)
    value += (target - value) * step
    if abs(target - value) < 0.01:
        value = target
    store[key] = (value, now)
    return value


def segmented(surface, rect, labels, font, active, glide, mouse):
    """A tab bar; `glide` is the (animated) position of the gold indicator in tab units."""
    r = pygame.Rect(rect)
    plate(surface, r, PLUM_DARK, DARK, 9)
    slot = (r.w - 6) / float(len(labels))
    marker = pygame.Rect(int(r.x + 3 + slot * glide), r.y + 3, int(slot), r.h - 6)
    pygame.draw.rect(surface, ORANGE, marker, border_radius=7)
    surface.fill(lighten(ORANGE, 0.35), (marker.x + 5, marker.y + 2, max(0, marker.w - 10), 2))
    for i, label in enumerate(labels):
        cell = tab_rect(r, len(labels), i)
        scale = 2 if font.render(label, 2).get_width() <= cell.w - 4 else 1
        color = WHITE if i == active or cell.collidepoint(mouse) else (196, 176, 190)
        image = font.render(label, scale, color, outline=DARK)
        surface.blit(image, image.get_rect(center=cell.center))


def tab_rect(rect, count, index):
    r = pygame.Rect(rect)
    slot = (r.w - 6) / float(count)
    return pygame.Rect(int(r.x + 3 + slot * index), r.y, int(slot), r.h)


def toggle(surface, rect, position):
    """A switch; position 0 = off, 1 = on (animated in between)."""
    r = pygame.Rect(rect)
    off, on = (132, 120, 132), (96, 188, 84)
    fill = tuple(int(a + (b - a) * position) for a, b in zip(off, on))
    pygame.draw.rect(surface, DARK, r, border_radius=r.h // 2)
    pygame.draw.rect(surface, fill, r.inflate(-4, -4), border_radius=r.h // 2)
    radius = r.h // 2 - 4
    x = int(r.x + radius + 5 + (r.w - 2 * radius - 10) * position)
    pygame.draw.circle(surface, DARK, (x, r.centery + 1), radius + 2)
    pygame.draw.circle(surface, CREAM, (x, r.centery), radius)
    pygame.draw.circle(surface, WHITE, (x - 2, r.centery - 2), max(1, radius // 3))


class Transition(object):
    """Cross-fades (and gently slides) from the previous screen. Purely visual: the new screen is already live,
    so input is never delayed."""

    def __init__(self):
        self.key = None
        self.snap = None
        self.start = 0.0
        self.slide = 0

    def begin(self, screen, key, now):
        """Call before drawing: the display still holds the previous frame. key = (depth, name...)."""
        old, self.key = self.key, key
        if key is None or old is None:
            self.snap = None
        elif key != old:
            self.snap = screen.copy()
            self.start = now
            self.slide = 0 if key[0] == old[0] else (-1 if key[0] > old[0] else 1)

    def draw(self, screen, now):
        if self.snap is None:
            return
        p = (now - self.start) / TRANSITION_SECONDS
        if p >= 1.0 or self.snap.get_size() != screen.get_size():
            self.snap = None
            return
        eased = 1.0 - (1.0 - max(0.0, p)) ** 3
        self.snap.set_alpha(int(255 * (1.0 - eased)))
        screen.blit(self.snap, (int(self.slide * 22 * eased), 0))
