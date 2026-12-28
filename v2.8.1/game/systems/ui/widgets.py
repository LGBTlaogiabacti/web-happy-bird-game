"""Small interactive widgets: scrolling, search field, toasts. They hold state; drawing goes through Gfx."""
import pygame

from systems.ui.theme import CREAM, DARK, GREEN, ORANGE, RED, WHITE, ease_out

ALLOWED_TEXT = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -\'.,')


class Scroller(object):
    """Vertical (or horizontal) scrolling with wheel, drag and smooth easing."""

    def __init__(self):
        self.pos = 0.0
        self.target = 0.0
        self.content = 0.0
        self.view = 0.0
        self.drag = None
        self.moved = 0.0

    def set_sizes(self, content, view):
        self.content, self.view = float(content), float(view)
        self.target = max(0.0, min(self.target, self.max))
        self.pos = max(0.0, min(self.pos, self.max))

    @property
    def max(self):
        return max(0.0, self.content - self.view)

    def wheel(self, notches, step=48):
        self.target = max(0.0, min(self.max, self.target - notches * step))

    def jump(self, value):
        self.target = max(0.0, min(self.max, value))
        self.pos = self.target

    def reveal(self, start, end, margin=6):
        """Scroll just enough to show the span [start, end]."""
        if start - margin < self.target:
            self.target = max(0.0, start - margin)
        elif end + margin > self.target + self.view:
            self.target = min(self.max, end + margin - self.view)

    def press(self, coord):
        self.drag = (coord, self.pos)
        self.moved = 0.0

    def motion(self, coord):
        if self.drag is None:
            return
        delta = self.drag[0] - coord
        self.moved = max(self.moved, abs(delta))
        self.pos = self.target = max(0.0, min(self.max, self.drag[1] + delta))

    def release(self):
        """True when the press was a click (the pointer barely moved)."""
        was_click = self.drag is not None and self.moved < 6
        self.drag = None
        return was_click

    def update(self, dt):
        if self.drag is None:
            self.pos += (self.target - self.pos) * min(1.0, dt * 14.0)
            if abs(self.target - self.pos) < 0.3:
                self.pos = self.target


class SearchField(object):
    def __init__(self, hint='SEARCH'):
        self.text = ''
        self.focused = False
        self.hint = hint
        self.t = 0.0
        self.max_len = 18

    def update(self, dt):
        self.t += dt

    def key(self, key, text):
        """Feed a key press. Returns True when it was consumed (so game hotkeys must not also fire)."""
        if not self.focused:
            return False
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE):
            self.focused = False
            return True
        if key == pygame.K_BACKSPACE:
            self.text = self.text[:-1]
            return True
        if text:
            for ch in text.upper():
                if ch in ALLOWED_TEXT and len(self.text) < self.max_len:
                    self.text += ch
        return True

    def draw(self, gfx, surface, rect, mouse):
        r = pygame.Rect(rect)
        pygame.draw.rect(surface, DARK, r, border_radius=5)
        pygame.draw.rect(surface, WHITE if self.focused else CREAM, r.inflate(-4, -4), border_radius=4)
        label = self.text if (self.text or self.focused) else self.hint
        color = DARK if (self.text or self.focused) else (150, 140, 130)
        shown = gfx.fit(label, r.w - 14, 1) if not self.focused else label[-max(1, (r.w - 14) // 6):]
        rr = gfx.text(surface, shown, r.x + 7, r.centery, 1, color, anchor='ml')
        if self.focused and int(self.t * 2) % 2 == 0:
            pygame.draw.rect(surface, DARK, (rr.right + 1 if self.text else r.x + 7, r.centery - 4, 2, 9))


class Toasts(object):
    """Short messages that slide in at the top: purchase feedback, equip results, errors."""

    def __init__(self):
        self.items = []

    def add(self, text, kind='info', seconds=2.4):
        self.items.append({'text': text, 'kind': kind, 't': 0.0, 'life': seconds})
        del self.items[:-3]

    def update(self, dt):
        for it in self.items:
            it['t'] += dt
        self.items = [it for it in self.items if it['t'] < it['life']]

    def draw(self, gfx, surface, width, top=8, upward=False):
        """Stacks down from `top`; with upward=True, `top` is where the newest sits and older ones go above."""
        y = top
        colors = {'good': GREEN, 'bad': RED, 'info': ORANGE}
        for it in (reversed(self.items) if upward else self.items):
            slide = ease_out(it['t'] / 0.22)
            fade = min(1.0, (it['life'] - it['t']) / 0.3)
            text = gfx.fit(it['text'], width - 40, 1)
            w = gfx.width(text, 1) + 26
            r = pygame.Rect((width - w) // 2, int(y + (1 - slide) * (24 if upward else -24)), w, 22)
            box = pygame.Surface(r.size, pygame.SRCALPHA)
            pygame.draw.rect(box, DARK + (255,), box.get_rect(), border_radius=6)
            pygame.draw.rect(box, colors.get(it['kind'], ORANGE) + (255,), box.get_rect().inflate(-4, -4), border_radius=5)
            gfx.text(box, text, r.w // 2, r.h // 2, 1, WHITE, anchor='mc', shadow=(0, 0, 0, 90))
            box.set_alpha(int(255 * fade))
            surface.blit(box, r)
            y += -26 if upward else 26
