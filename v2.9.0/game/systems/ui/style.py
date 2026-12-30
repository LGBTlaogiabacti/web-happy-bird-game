"""The shared look of the menus (v2.8.x): backdrop, headings, raised plates, tabs, key hints, tooltips,
notification docking and screen transitions.

Everything expensive is built once and cached; a transition keeps one screen copy and frees it when done.
"""
import pygame

from systems.ui.theme import CREAM, DARK, ORANGE, PLUM_DARK, SAND, WHITE, darken, lighten

GOLD = (255, 214, 84)
TRANSITION_SECONDS = 0.2
DIP_TURN, DIP_LEVEL = 0.42, 0.35      # screen change: when the pictures swap, and how dim it is just then
_backdrop = {}          # window size -> surface (only the current size is kept)
_hints = {}             # (hints, width) -> surface; a handful of entries, one per menu
_HINTS_LIMIT = 24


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


def dock_bottom(view, height):
    """Where a notification's bottom edge rests while a menu is open: along the very bottom, under the coins and
    the item strip. The screens that keep buttons down there (Shop, Inventory, loadout) move them up meanwhile."""
    return height - 2


def key_hints(surface, font, hints, center, max_width=None):
    """A strip of keycaps with their actions: ((key, action), ...). Built once per content and cached."""
    max_width = max_width or surface.get_width() - 8
    cache_key = (tuple(hints), max_width)
    image = _hints.get(cache_key)
    if image is None:
        parts = [(font.render(key, 1, DARK), font.render(action, 1, WHITE, outline=DARK)) for key, action in hints]
        widths = [key.get_width() + 8 + 3 + action.get_width() for key, action in parts]
        gap = 12
        if len(parts) > 1:
            gap = max(3, min(gap, (max_width - 16 - sum(widths)) // (len(parts) - 1)))
        image = pygame.Surface((sum(widths) + gap * (len(parts) - 1) + 16, 21), pygame.SRCALPHA)
        pygame.draw.rect(image, (28, 30, 52, 165), image.get_rect(), border_radius=10)
        x = 8
        for (key, action), width in zip(parts, widths):
            cap = pygame.Rect(x, 4, key.get_width() + 8, 13)
            pygame.draw.rect(image, DARK, cap.move(0, 1), border_radius=3)
            pygame.draw.rect(image, CREAM, cap, border_radius=3)
            image.blit(key, key.get_rect(center=cap.center))
            image.blit(action, action.get_rect(midleft=(cap.right + 3, cap.centery)))
            x += width + gap
        if len(_hints) >= _HINTS_LIMIT:
            _hints.clear()
        _hints[cache_key] = image
    surface.blit(image, image.get_rect(center=center))


def tooltip(surface, font, anchor, text):
    """A small labelled bubble under `anchor`, pointing at it and always inside the window."""
    label = font.render(text, 1, WHITE)
    box = pygame.Rect(0, 0, label.get_width() + 14, 19)
    box.midtop = (anchor.centerx, anchor.bottom + 7)
    box.x = max(4, min(box.x, surface.get_width() - box.w - 4))
    tip = anchor.centerx
    pygame.draw.polygon(surface, GOLD, ((tip, box.y - 5), (tip - 5, box.y), (tip + 5, box.y)))
    pygame.draw.rect(surface, GOLD, box, border_radius=6)
    pygame.draw.rect(surface, PLUM_DARK, box.inflate(-2, -2), border_radius=5)
    surface.blit(label, label.get_rect(center=box.center))


def segmented(surface, rect, labels, font, active, glide, mouse):
    """A tab bar; `glide` is the (animated) position of the gold indicator in tab units."""
    r = pygame.Rect(rect)
    plate(surface, r, PLUM_DARK, DARK, 9)
    slot = (r.w - 6) / float(len(labels))
    marker = pygame.Rect(int(r.x + 3 + slot * glide), r.y + 3, int(slot), r.h - 6)
    pygame.draw.rect(surface, ORANGE, marker, border_radius=7)
    surface.fill(lighten(ORANGE, 0.35), (marker.x + 5, marker.y + 2, max(0, marker.w - 10), 2))
    scale = 2 if all(font.render(label, 2).get_width() <= tab_rect(r, len(labels), 0).w - 4 for label in labels) else 1
    for i, label in enumerate(labels):
        cell = tab_rect(r, len(labels), i)
        if i != active and cell.collidepoint(mouse):
            pygame.draw.rect(surface, lighten(PLUM_DARK, 0.16), cell.inflate(-2, -6), border_radius=6)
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
    """The hand-over between what was on screen and what is on screen now. Purely visual: the new screen is
    already live, so input is never delayed. Two pages of content are never blended into each other:

        push  a tab, category or page inside one screen: the old slides out as the new slides in, edge to edge,
              and only `region` moves, so titles and tab bars stay still
        dip   another screen: the old one dims away, then the new one brightens in
        fade  pausing and resuming, which only lays a card over a frozen picture
    """

    def __init__(self):
        self.key = None
        self.snap = None
        self.kind = None
        self.start = 0.0
        self.direction = 1
        self.area = None
        self.size = None
        self._incoming = None

    def begin(self, screen, key, now, region=None):
        """Call before drawing: the display still holds the previous frame. key = (depth, name, sub-page...)."""
        old, self.key = self.key, key
        if key is None or old is None:
            self.snap = None
            return
        if key == old:
            return
        kind, area = 'dip', None
        if 'paused' in (key[1], old[1]):
            kind = 'fade'
        elif key[:2] == old[:2]:
            area = pygame.Rect(region).clip(screen.get_rect()) if region is not None else None
            if area is None or area.w <= 0 or area.h <= 0:
                self.snap = None
                return
            kind = 'push'
            self.direction = 1 if key[2:] > old[2:] else -1          # 1: the new page comes from the right
        self.kind, self.area, self.start, self.size = kind, area, now, screen.get_size()
        self.snap = screen.subsurface(area).copy() if area else screen.copy()

    def draw(self, screen, now):
        if self.snap is None:
            return
        p = max(0.0, (now - self.start) / TRANSITION_SECONDS)
        if p >= 1.0 or self.size != screen.get_size():
            self.snap = None
            return
        if self.kind == 'push':
            self._push(screen, 1.0 - (1.0 - p) ** 3)
        elif self.kind == 'dip':
            if p < DIP_TURN:
                screen.blit(self.snap, (0, 0))
                level = 1.0 - (1.0 - DIP_LEVEL) * p / DIP_TURN
            else:
                level = DIP_LEVEL + (1.0 - DIP_LEVEL) * (p - DIP_TURN) / (1.0 - DIP_TURN)
            grey = int(255 * level)
            screen.fill((grey, grey, grey), special_flags=pygame.BLEND_RGB_MULT)
        else:
            self.snap.set_alpha(int(255 * (1.0 - p) ** 3))
            screen.blit(self.snap, (0, 0))

    def _push(self, screen, eased):
        area = self.area
        moved = int(round(area.w * eased))
        if self._incoming is None or self._incoming.get_size() != area.size:
            self._incoming = pygame.Surface(area.size, 0, screen)
        self._incoming.blit(screen, (0, 0), area)
        previous = screen.get_clip()
        screen.set_clip(area)
        screen.blit(self._incoming, (area.x + self.direction * (area.w - moved), area.y))
        screen.blit(self.snap, (area.x - self.direction * moved, area.y))
        screen.set_clip(previous)
