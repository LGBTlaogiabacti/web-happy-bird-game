"""The "RUN STATS" card on the game-over screen (v2.9.0).

Presentation only: it is handed the finished numbers of a run and never calculates a score. It is built from the
same materials as the score panel above it (chunky dark frame, sand fill, medal-style slots, the pixel font).

    +------------[ RUN STATS ]------------+
    |  (star) POINTS                  81  |   the headline: arcade points, with the points record
    |  +-------+  +-------+  +-------+    |
    |  | COMBO |  |PERFECT|  |PASSES |    |   how well you flew
    |  |  12   |  |   7   |  |  23   |    |
    |  +-------+  +-------+  +-------+    |
    |  [ BONUS    +58 ] [ MULT       X3 ] |   what the flying was worth
    +-------------------------------------+

The frame, slots, icons and labels are drawn once per run. The numbers count up while the card arrives, then the
finished picture is cached and blitted as one surface.
"""
import math

import pygame

CARD_W, CARD_H = 226, 150

DARK = (84, 56, 71)
SAND = (222, 216, 149)
SAND_LIP = (198, 189, 120)
SLOT = (196, 186, 118)
PLUM = (66, 44, 58)
ORANGE = (252, 121, 67)
LABEL = (150, 66, 40)                  # darker than the panel's orange: these labels are small
WHITE = (255, 255, 255)
MUTED_FILL = (236, 232, 204)           # a zero is still readable, but does not compete with real results
MUTED_EDGE = (138, 122, 96)
GOLD_TOP, GOLD_BOTTOM = (255, 232, 110), (255, 150, 44)

ACCENTS = {
    'points': (255, 214, 84),
    'combo': (255, 176, 52),
    'perfect': (84, 208, 250),
    'passes': (110, 196, 96),
    'bonus': (252, 121, 67),
    'mult': (170, 116, 244),
}

# 7x7 icons: '#' is the accent colour, 'o' its highlight
ICONS = {
    'points': ('...o...', '..#o#..', '###o###', '.#####.', '..###..', '.##.##.', '.#...#.'),
    'combo': ('...#...', '..##...', '..###.#', '.######', '##oo###', '##ooo##', '.#ooo#.'),
    'perfect': ('..###..', '.#...#.', '#..o..#', '#.ooo.#', '#..o..#', '.#...#.', '..###..'),
    'passes': ('#######', '#o####.', '.o###..', '.o###..', '.......', '.o###..', '#o####.'),
    'bonus': ('.##.##.', '..###..', '###o###', '###o###', '.##o##.', '.##o##.', '.##o##.'),
    'mult': ('...###.', '..##o..', '.##o...', '######.', '..##...', '.##....', '.#.....'),
}

# When each part starts, in seconds after the card does; then it counts up for COUNT_TIME.
REVEAL = {'points': 0.12, 'combo': 0.22, 'perfect': 0.30, 'passes': 0.38, 'bonus': 0.46, 'mult': 0.52}
COUNT_TIME = 0.45
SETTLED = max(REVEAL.values()) + COUNT_TIME
SLIDE_TIME = 0.35

HERO = pygame.Rect(8, 24, 210, 36)
TILES = (('combo', 'COMBO', pygame.Rect(8, 64, 67, 48)),
         ('perfect', 'PERFECT', pygame.Rect(79, 64, 68, 48)),
         ('passes', 'PASSES', pygame.Rect(151, 64, 67, 48)))
CHIPS = (('bonus', 'BONUS', pygame.Rect(8, 116, 122, 26)),     # wider: a bonus grows into the thousands
         ('mult', 'MULT', pygame.Rect(134, 116, 84, 26)))     # a multiplier is always two characters


def _whole(value, floor=0):
    """A missing or damaged statistic is shown as its empty value instead of crashing the results screen."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or value in (float('inf'), float('-inf')):
        return floor
    return max(floor, int(value))


def _darker(color, k=0.55):
    return tuple(int(c * k) for c in color)


def make_icon(kind, color, dim=False):
    """A 7x7 bitmap with a one-pixel dark outline, doubled: 18x18."""
    rows = ICONS[kind]
    small = pygame.Surface((9, 9), pygame.SRCALPHA)
    cells = [(x + 1, y + 1, cell) for y, row in enumerate(rows) for x, cell in enumerate(row) if cell != '.']
    for x, y, _ in cells:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                small.set_at((x + dx, y + dy), DARK)
    light = tuple(min(255, c + 110) for c in color)
    for x, y, cell in cells:
        small.set_at((x, y), color if cell == '#' else light)
    image = pygame.transform.scale(small, (18, 18))
    if dim:
        image.set_alpha(120)
    return image


class RunCard(object):
    """One finished run. `stats` needs the attributes of the game's ComboStatistics; all are optional."""

    def __init__(self, font, stats, best_points=0, combo_color=None):
        self.font = font
        number = lambda name, floor=0: _whole(getattr(stats, name, floor), floor)
        self.values = {
            'points': number('points'), 'combo': number('best_combo'), 'perfect': number('perfects'),
            'passes': number('passes'), 'bonus': number('bonus'), 'mult': number('best_mult', 1),
        }
        self.new_best = bool(getattr(stats, 'new_best_points', False))
        self.best_points = _whole(best_points)
        self.accents = dict(ACCENTS)
        if combo_color is not None:                        # the streak takes the colour of the best tier it reached
            self.accents['combo'] = tuple(combo_color)
        self._base = None
        self._chip_scale = {}
        self._final = None
        self._frame = None

    # -- what is written -----------------------------------------------------------------------------------------
    def zero(self, key):
        return self.values[key] == (1 if key == 'mult' else 0)

    def text(self, key, progress=1.0):
        """The string shown for a statistic when its count-up is `progress` (0..1) of the way."""
        final = self.values[key]
        if progress >= 1.0:
            shown = final
        else:
            start = 1 if key == 'mult' else 0
            k = 1.0 - (1.0 - max(0.0, progress)) ** 3
            shown = start + int((final - start) * k)
        if key == 'bonus':
            return '+%d' % shown
        if key == 'mult':
            return 'X%d' % shown
        return '%d' % shown

    def _fit(self, text, room, scales, **style):
        """The largest listed scale at which the exact number fits; numbers are never abbreviated or cut."""
        image = None
        for scale in scales:
            image = self.font.render(text, scale, **style)
            if image.get_width() <= room:
                return image
        return image

    def _number(self, key, text, room, scales):
        if self.zero(key):
            return self._fit(text, room, scales, fill=MUTED_FILL, outline=MUTED_EDGE)
        return self._fit(text, room, scales, fill=WHITE, outline=DARK)

    # -- static parts --------------------------------------------------------------------------------------------
    def base(self):
        if self._base is None:
            self._base = self._build_base()
        return self._base

    def _build_base(self):
        card = pygame.Surface((CARD_W, CARD_H), pygame.SRCALPHA)
        # the frame is drawn at half size and doubled, like the score panel, so both have the same chunky edge
        w, h = CARD_W // 2, (CARD_H - 8) // 2
        frame = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(frame, DARK, (0, 0, w, h), border_radius=4)
        pygame.draw.rect(frame, SAND_LIP, (2, 2, w - 4, h - 4), border_radius=3)
        pygame.draw.rect(frame, SAND, (2, 2, w - 4, h - 5), border_radius=3)
        card.blit(pygame.transform.scale(frame, (w * 2, h * 2)), (0, 8))

        tab = pygame.Rect(0, 0, 132, 22)
        tab.midtop = (CARD_W // 2, 0)
        pygame.draw.rect(card, DARK, tab, border_radius=8)
        pygame.draw.rect(card, ORANGE, tab.inflate(-4, -4), border_radius=6)
        card.fill((255, 170, 120), (tab.x + 8, tab.y + 3, tab.w - 16, 2))
        title = self.font.render('RUN STATS', 2, fill=WHITE, shadow=DARK)     # an outline would box each word
        card.blit(title, title.get_rect(center=(tab.centerx, tab.centery)))
        for x in (tab.left - 12, tab.right + 11):                    # a small diamond each side of the tab
            pygame.draw.polygon(card, DARK, ((x, 12), (x + 6, 18), (x, 24), (x - 6, 18)))
            pygame.draw.polygon(card, (255, 214, 84), ((x, 15), (x + 3, 18), (x, 21), (x - 3, 18)))

        # headline slot
        pygame.draw.rect(card, DARK, HERO, border_radius=7)
        pygame.draw.rect(card, PLUM, HERO.inflate(-4, -4), border_radius=5)
        card.fill((96, 68, 88), (HERO.x + 7, HERO.y + 3, HERO.w - 14, 2))
        card.blit(make_icon('points', self.accents['points']), (HERO.x + 7, HERO.y + 9))
        label = self.font.render('POINTS', 2, fill=(255, 224, 150))
        record = self.new_best or self.best_points > 0
        label_y = HERO.y + (6 if record else 11)
        card.blit(label, (HERO.x + 30, label_y))
        if record and not self.new_best:
            best = self.font.render('BEST %d' % self.best_points, 1, fill=(188, 164, 178))
            if best.get_width() <= 100:
                card.blit(best, (HERO.x + 30, HERO.y + 24))

        for key, name, rect in TILES:
            pygame.draw.rect(card, DARK, rect, border_radius=6)
            pygame.draw.rect(card, SLOT, rect.inflate(-4, -4), border_radius=4)
            card.fill(self.accents[key], (rect.x + 4, rect.bottom - 5, rect.w - 8, 3))
            icon = make_icon(key, self.accents[key], self.zero(key))
            text = self.font.render(name, 1, fill=LABEL)
            total = icon.get_width() + 2 + text.get_width()
            x = rect.x + max(3, (rect.w - total) // 2)
            card.blit(icon, (x, rect.y + 3))
            card.blit(text, text.get_rect(midleft=(x + icon.get_width() + 2, rect.y + 12)))

        for key, name, rect in CHIPS:
            pygame.draw.rect(card, DARK, rect, border_radius=6)
            pygame.draw.rect(card, SLOT, rect.inflate(-4, -4), border_radius=4)
            card.fill(self.accents[key], (rect.x + 3, rect.y + 4, 3, rect.h - 8))
            # the layout follows the FINAL number, so nothing jumps while it counts
            label = self.font.render(name, 1, fill=LABEL)
            wide = self.font.render(self.text(key), 2, outline=DARK).get_width()
            show_icon, scale = True, 2
            if 7 + 19 + label.get_width() + 2 + wide + 4 > rect.w:
                show_icon = False
                if 9 + label.get_width() + 1 + wide + 3 > rect.w:
                    scale = 1
            x = rect.x + (7 if show_icon else 9)
            if show_icon:
                card.blit(make_icon(key, self.accents[key], self.zero(key)), (x, rect.y + 4))
                x += 19
            card.blit(label, label.get_rect(midleft=(x, rect.centery)))
            self._chip_scale[key] = scale
        return card

    # -- numbers ---------------------------------------------------------------------------------------------------
    def _draw_numbers(self, card, age):
        def progress(key):
            return (age - REVEAL[key]) / COUNT_TIME

        p = progress('points')
        if p >= 0:
            room = HERO.right - 8 - (HERO.x + 30 + 70) - 3       # right of the word POINTS
            text = self.text('points', p)
            if self.zero('points'):
                image = self._fit(text, room, (3, 2, 1), fill=MUTED_FILL, outline=DARK)
            else:
                image = self._fit(text, room, (3, 2, 1), gradient=(GOLD_TOP, GOLD_BOTTOM), outline=(40, 24, 34))
            card.blit(image, image.get_rect(midright=(HERO.right - 8, HERO.centery)))

        for key, _name, rect in TILES:
            p = progress(key)
            if p >= 0:
                image = self._number(key, self.text(key, p), rect.w - 6, (3, 2, 1))
                card.blit(image, image.get_rect(center=(rect.centerx, rect.y + 31)))

        for key, _name, rect in CHIPS:
            p = progress(key)
            if p >= 0:
                image = self._number(key, self.text(key, p), rect.w, (self._chip_scale[key],))
                card.blit(image, image.get_rect(midright=(rect.right - 4, rect.centery)))

    # -- drawing -----------------------------------------------------------------------------------------------------
    def compose(self, age):
        """The card as it looks `age` seconds after it starts (without the slide and the record badge)."""
        if age >= SETTLED:
            if self._final is None:
                self._final = self.base().copy()
                self._draw_numbers(self._final, SETTLED + 1.0)
                self._frame = None
            return self._final
        if self._frame is None:
            self._frame = pygame.Surface((CARD_W, CARD_H), pygame.SRCALPHA)
        self._frame.fill((0, 0, 0, 0))
        self._frame.blit(self.base(), (0, 0))
        self._draw_numbers(self._frame, age)
        return self._frame

    def draw(self, surface, rect, age):
        """Draw at `rect` (top-left), `age` seconds after the card was due. Nothing before that."""
        k = min(1.0, max(0.0, age / SLIDE_TIME))
        if k <= 0:
            return
        k = 1.0 - (1.0 - k) ** 3
        image = self.compose(age)
        image.set_alpha(int(255 * k))
        y = rect.y + int(round((1 - k) * 18))
        surface.blit(image, (rect.x, y))
        if self.new_best and age >= REVEAL['points'] + COUNT_TIME * 0.6:
            self._draw_record(surface, rect.x, y, age)

    def _draw_record(self, surface, x, y, age):
        """The pulsing NEW BEST tag inside the headline slot."""
        pulse = 0.5 + 0.5 * math.sin(age * 7.0)
        text = self.font.render('NEW BEST', 1, fill=WHITE, outline=(150, 26, 40))
        tag = pygame.Rect(0, 0, text.get_width() + 8, 13)
        tag.topleft = (x + HERO.x + 29, y + HERO.y + 21)
        pygame.draw.rect(surface, (255, int(70 + 70 * pulse), int(60 + 30 * pulse)), tag, border_radius=5)
        pygame.draw.rect(surface, (255, 226, 150), tag, 1, border_radius=5)
        surface.blit(text, text.get_rect(center=tag.center))
