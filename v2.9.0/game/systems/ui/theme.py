"""UI theme and drawing helpers shared by every shop screen.

The screens never import the game. The game hands in two small objects:
    font   anything with  render(text, scale, fill, outline, shadow, gradient) -> Surface   (the game's PixelFont)
    audio  anything with  play(name)                                                       (the game's Audio)
so the whole UI can be tested with a stand-in font and a silent audio.
"""
import pygame

from systems.common.util import short_amount, upper_text
from systems.render import shapes

DARK = (84, 56, 71)
ORANGE = (252, 121, 67)
SAND = (222, 216, 149)
SAND_DARK = (190, 182, 118)
CREAM = (244, 240, 200)
WHITE = (255, 255, 255)
PLUM = (112, 86, 102)
PLUM_DARK = (84, 62, 80)
GREEN = (76, 160, 72)
GREEN_LIGHT = (122, 206, 112)
RED = (208, 68, 60)
GOLD = (255, 214, 80)
GREY = (150, 146, 130)
SHADOW = (0, 0, 0, 90)


def ease_out(t):
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    return 1 - (1 - t) * (1 - t)


def lighten(c, amount):
    return tuple(min(255, int(v + (255 - v) * amount)) for v in c)


def darken(c, amount):
    return tuple(int(v * (1 - amount)) for v in c)


class Gfx(object):
    """Text, panels and small controls in the game's pixel style."""

    def __init__(self, font, audio=None):
        self.font = font
        self.audio = audio
        self._cur_icons = {}

    # -- sound ---------------------------------------------------------------------------------------------------
    def play(self, name):
        if self.audio is not None:
            try:
                self.audio.play(name)
            except Exception:                       # sound trouble must never break a screen
                pass

    # -- text ----------------------------------------------------------------------------------------------------
    def width(self, text, scale=1):
        text = upper_text(str(text))
        return max(0, len(text) * 6 - 1) * scale

    def surf(self, text, scale=1, fill=DARK, outline=None, shadow=None, gradient=None):
        return self.font.render(upper_text(str(text)), scale, fill, outline, shadow, gradient)

    def text(self, surface, text, x, y, scale=1, fill=DARK, outline=None, shadow=None, anchor='tl', gradient=None):
        """Draw text. anchor: tl, tc, tr, ml, mc, mr (first letter vertical, second horizontal). Returns the rect."""
        img = self.surf(text, scale, fill, outline, shadow, gradient)
        rect = img.get_rect()
        if anchor[1] == 'c':
            rect.centerx = x
        elif anchor[1] == 'r':
            rect.right = x
        else:
            rect.left = x
        if anchor[0] == 'm':
            rect.centery = y
        else:
            rect.top = y
        surface.blit(img, rect)
        return rect

    def fit(self, text, max_w, scale=1):
        text = upper_text(str(text))
        if self.width(text, scale) <= max_w:
            return text
        while len(text) > 1 and self.width(text + '..', scale) > max_w:
            text = text[:-1]
        return text.rstrip() + '..'

    def wrap(self, text, max_w, scale=1, max_lines=99):
        words = upper_text(str(text)).split()
        lines, cur = [], ''
        for word in words:
            trial = word if not cur else cur + ' ' + word
            if self.width(trial, scale) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = self.fit(lines[-1] + '..', max_w, scale)
        return lines

    # -- shapes --------------------------------------------------------------------------------------------------
    def panel(self, surface, rect, fill=SAND, border=DARK, radius=5, width=2):
        rect = pygame.Rect(rect)
        pygame.draw.rect(surface, border, rect, border_radius=radius)
        inner = rect.inflate(-2 * width, -2 * width)
        if inner.w > 0 and inner.h > 0:
            pygame.draw.rect(surface, fill, inner, border_radius=max(0, radius - 1))
            edge = max(2, radius - 2)
            if inner.h >= 14 and inner.w > 3 * edge:           # bevel: light top edge, shaded bottom edge
                surface.fill(lighten(fill, 0.34), (inner.x + edge, inner.y + 1, inner.w - 2 * edge, 2))
                surface.fill(darken(fill, 0.15), (inner.x + edge, inner.bottom - 3, inner.w - 2 * edge, 2))
        return rect

    def shadowed_panel(self, surface, rect, fill=SAND, border=DARK, radius=5):
        r = pygame.Rect(rect)
        pygame.draw.rect(surface, (26, 24, 40), r.move(0, 3), border_radius=radius)
        return self.panel(surface, r, fill, border, radius)

    def button(self, surface, rect, label, mouse, kind='primary', enabled=True, pressed=False, scale=1, icon=None):
        """Draw a button; returns the rect it was drawn at (with hover / press animation applied)."""
        r = pygame.Rect(rect)
        hover = enabled and r.collidepoint(mouse)
        fills = {'primary': (ORANGE, (255, 150, 96)), 'secondary': (PLUM, (140, 110, 128)),
                 'good': (GREEN, (110, 196, 100)), 'danger': (RED, (232, 100, 90)),
                 'light': (CREAM, WHITE), 'chip': (PLUM_DARK, PLUM)}
        base, hot = fills.get(kind, fills['primary'])
        fill = hot if hover else base
        if not enabled:
            fill = (150, 146, 138)
        pressed = pressed or (hover and pygame.mouse.get_pressed()[0])
        draw = r.copy()
        if pressed:
            draw.y += 2
        elif hover:
            draw.y -= 1
        pygame.draw.rect(surface, DARK, draw.move(0, 2), border_radius=5)
        pygame.draw.rect(surface, DARK, draw, border_radius=5)
        pygame.draw.rect(surface, fill, draw.inflate(-4, -4), border_radius=4)
        if enabled:
            pygame.draw.rect(surface, lighten(fill, 0.35), (draw.x + 3, draw.y + 3, draw.w - 6, 2))
            if draw.h >= 18:
                pygame.draw.rect(surface, darken(fill, 0.18), (draw.x + 3, draw.bottom - 5, draw.w - 6, 2))
        color = DARK if kind == 'light' else WHITE
        if not enabled:
            color = (214, 210, 200)
        label_w = self.width(label, scale)
        icon_w = (icon.get_width() + 4) if icon is not None else 0
        x = draw.centerx - (label_w + icon_w) // 2
        if icon is not None:
            surface.blit(icon, (x, draw.centery - icon.get_height() // 2))
            x += icon_w
        self.text(surface, label, x, draw.centery, scale, color, anchor='ml',
                  shadow=(0, 0, 0, 70) if enabled and kind != 'light' else None)
        return draw

    def pill(self, surface, x, y, label, fill, text_color=WHITE, scale=1, pad=4, anchor='l'):
        """A small rounded tag. anchor 'l' = x is the left edge, 'r' = the right edge. Returns its rect."""
        w, h = self.width(label, scale) + pad * 2, 7 * scale + 4
        r = pygame.Rect(x if anchor == 'l' else x - w, y, w, h)
        pygame.draw.rect(surface, DARK, r, border_radius=4)
        pygame.draw.rect(surface, fill, r.inflate(-2, -2), border_radius=3)
        self.text(surface, label, r.centerx, r.centery, scale, text_color, anchor='mc')
        return r

    def bar(self, surface, rect, fraction, fill=ORANGE, back=PLUM_DARK):
        r = pygame.Rect(rect)
        pygame.draw.rect(surface, DARK, r, border_radius=r.h // 2)
        inner = r.inflate(-4, -4)
        pygame.draw.rect(surface, back, inner, border_radius=max(1, inner.h // 2))
        w = int(inner.w * max(0.0, min(1.0, fraction)))
        if w > 0:
            pygame.draw.rect(surface, fill, (inner.x, inner.y, w, inner.h), border_radius=max(1, inner.h // 2))

    # -- currency ------------------------------------------------------------------------------------------------
    def currency_icon(self, cur):
        """Small 18 px icon for a currency dict (coins, gems, fragments)."""
        cid = cur['id']
        icon = self._cur_icons.get(cid)
        if icon is None:
            color = tuple(cur.get('color', (255, 255, 255)))
            if cid == 'coins':
                icon = shapes.make_shape('coin', [color, (214, 146, 24)], 1)
            elif cur.get('kind') == 'fragment':
                icon = shapes.make_shape('star', [color, darken(color, 0.35)], 1)
            else:
                icon = shapes.make_shape('gem', [color, darken(color, 0.3)], 1)
            self._cur_icons[cid] = icon
        return icon

    def price_line(self, surface, x, y, price, config, have=None, scale=1, anchor='l', color=DARK):
        """Draw 'icon 120  icon 5' prices. have = balances dict: amounts the player lacks are drawn red.
        Returns the total width drawn."""
        parts = []
        for cid, amount in price.items():
            cur = config.currency(cid)
            if cur is None:
                continue
            ok = have is None or have.get(cid, 0) >= amount
            parts.append((self.currency_icon(cur), short_amount(amount), ok))
        total = sum(p[0].get_width() + 2 + self.width(p[1], scale) + 6 for p in parts) - (6 if parts else 0)
        if anchor == 'r':
            x -= total
        elif anchor == 'c':
            x -= total // 2
        cx = x
        for icon, text, ok in parts:
            surface.blit(icon, (cx, y - icon.get_height() // 2))
            cx += icon.get_width() + 2
            self.text(surface, text, cx, y, scale, color if ok else RED, anchor='ml')
            cx += self.width(text, scale) + 6
        return total
