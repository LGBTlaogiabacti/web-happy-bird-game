"""The Achievement Gallery: the museum that took the place of the old achievement list.

Presentation only.  What is unlocked, when, and how far each counter has got all comes from the game through a
small `host` object; nothing in here changes the achievement system.

    header      title, collection count, progress bar, tally per medal tier
    showcase    the finest medal earned so far (an invitation while there is none)
    hall bar    one hall per achievement group, plus ALL HALLS; ALL / EARNED / MISSING filter
    collection  the medals on their stands, hall by hall
    exhibit     one medal up close
    directory   every hall with its progress, to walk straight there

The host provides:
    groups, by_group, catalog, by_key        the achievement catalogue, as the game defines it
    unlocked(a), unlock_index(key)           what has been earned, and in which order
    unlock_stamp(key)                        epoch seconds, or None when no date was ever recorded
    is_hidden(a)                             a hidden exhibit keeps its artwork under a seal until earned
    progress(a)                              (current, target, unit) from a real counter, or None
    reward_xp(a)                             profile XP this achievement is worth
    now(), sound(name), close(), back_rect(), bottom_inset()
"""
import math
import time

import pygame

from systems.ui import style
from systems.ui.achievement_art import EARNED, LOCKED, SEALED, TIER_COLOR, TIER_DEEP, TIER_NAME, TIERS
from systems.ui.theme import CREAM, DARK, ORANGE, WHITE, lighten

INK = (28, 18, 38)
GOLD = (255, 214, 84)
PALE_GOLD = (255, 236, 170)
MUTED = (172, 152, 186)
VELVET = (86, 32, 58)
PARCHMENT = (246, 233, 192)
PARCHMENT_LINE = (206, 184, 132)
BRICK = (176, 66, 24)
EARNED_GREEN = (86, 162, 82)
LOCKED_SLATE = (100, 92, 120)

HEADER_H = 134
HINT_H = 26
SHOWCASE_H = 118
BAR_H = 38
SIGN_H = 26
EMPTY_H = 130
RANK_H = 62                     # the four-tier strip under an exhibit
MAX_COLUMN = 736
FILTERS = ('ALL', 'EARNED', 'MISSING')
ALL_HALLS = 'ALL HALLS'
OPEN_SECONDS = 0.45
GLINT_EVERY = 3.4
GLINT_SECONDS = 0.7

K_ENTER = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)


def wrap(text, columns, lines=None):
    """Greedy word wrap for the fixed-width pixel font; the last allowed line ends in '..' if text remains."""
    columns = max(1, int(columns))
    out, line = [], ''
    for word in str(text).split():
        while len(word) > columns:
            if line:
                out.append(line)
                line = ''
            out.append(word[:columns])
            word = word[columns:]
        if not line:
            line = word
        elif len(line) + 1 + len(word) <= columns:
            line += ' ' + word
        else:
            out.append(line)
            line = word
    if line:
        out.append(line)
    if lines is not None and len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][:max(0, columns - 2)].rstrip() + '..'
    return out


def columns_for(width, scale):
    """How many glyphs of the 5x7 font fit in `width` pixels (outline included)."""
    return max(1, (int(width) - scale) // (6 * scale))


def ease_out(t):
    return 1.0 - (1.0 - t) ** 3


def ease_out_back(t):
    return 1.0 + 2.70158 * (t - 1.0) ** 3 + 1.70158 * (t - 1.0) ** 2


def clamp(value, low, high):
    return max(low, min(high, value))


def date_text(stamp):
    return time.strftime('%d/%m/%Y', time.localtime(stamp))


class Gallery(object):
    def __init__(self, host, art, font):
        self.host, self.art, self.font = host, art, font
        self._wall = None
        self._glows, self._stands, self._laurels = {}, {}, {}
        self._layout_key = self._layout = None
        self.hits = []                       # (rect, action, argument) of the frame on screen
        self.reset()

    # -- state ------------------------------------------------------------------------------------
    def reset(self):
        self.hall = 0                        # 0 = all halls, 1.. = host.groups[hall - 1]
        self.filter = 0
        self.scroll = 0.0
        self.cursor = None                   # keyboard selection: index into self.order
        self.order = []                      # achievement keys, as the collection shows them
        self.detail = None                   # key of the medal being inspected
        self.sequence = []                   # what PREVIOUS / NEXT walk through
        self.detail_at = self.turn_at = -10.0
        self.turn = 0
        self.directory = False
        self.directory_row = 0
        self.drag = None                     # [press position, scroll at press, moved]
        self.opened_at = -10.0

    def open(self):
        self.reset()
        self.opened_at = self.host.now()

    def release_memory(self):
        """Drop the composed medals when the gallery is left; they are rebuilt in a few frames if needed."""
        self.art.clear()
        self._wall = None
        self._glows.clear()
        self.drag = None

    # -- the collection, as data --------------------------------------------------------------------
    def tally(self, items=None):
        items = self.host.catalog if items is None else items
        return sum(1 for a in items if self.host.unlocked(a)), len(items)

    def tier_tally(self):
        return [(tier, self.tally([a for a in self.host.catalog if a.tier == tier])) for tier in TIERS]

    def featured(self):
        """The finest medal earned: highest tier, and of those the most recent."""
        earned = [a for a in self.host.catalog if self.host.unlocked(a)]
        if not earned:
            return None
        return max(earned, key=lambda a: (TIERS.index(a.tier), self.host.unlock_index(a.key)))

    def hall_count(self):
        return len(self.host.groups) + 1

    def hall_info(self, hall=None):
        """(title, achievements) of a hall."""
        hall = self.hall if hall is None else hall
        if hall == 0:
            return ALL_HALLS, self.host.catalog
        code, title = self.host.groups[hall - 1]
        return title, self.host.by_group[code]

    def visible_groups(self):
        codes = [g[0] for g in self.host.groups] if self.hall == 0 else [self.host.groups[self.hall - 1][0]]
        titles = dict(self.host.groups)
        out = []
        for code in codes:
            items = self.host.by_group[code]
            if self.filter:
                want = self.filter == 1
                items = [a for a in items if self.host.unlocked(a) == want]
            if items:
                out.append((code, titles[code], items))
        return out

    # -- layout --------------------------------------------------------------------------------------
    def view_rect(self, width, height):
        inset = self.host.bottom_inset()
        return pygame.Rect(0, HEADER_H, width, max(80, height - HEADER_H - HINT_H - inset))

    def layout(self, width):
        """The scrolling part, in content coordinates.  Cached until hall, filter, width or progress change."""
        key = (width, self.hall, self.filter, self.tally()[0])
        if key == self._layout_key:
            return self._layout
        column = min(width - 14, MAX_COLUMN)
        left = (width - column) // 2
        per_row = int(clamp(column // 90, 3, 8))
        cell_w = column // per_row
        medal = int(min(80, cell_w - 10))
        cell_h = medal + 32
        left += (column - cell_w * per_row) // 2
        items, cells, y = [], [], 0
        if self.hall == 0:
            items.append(('showcase', None, pygame.Rect((width - column) // 2, 4, column, SHOWCASE_H)))
            y = 4 + SHOWCASE_H + 8
        else:
            y = 4
        bar = pygame.Rect((width - column) // 2, y, column, BAR_H)
        y += BAR_H + 8
        groups = self.visible_groups()
        for code, title, members in groups:
            if self.hall == 0:
                items.append(('sign', code, pygame.Rect((width - column) // 2, y, column, SIGN_H)))
                y += SIGN_H + 6
            for i, a in enumerate(members):
                cells.append((a, pygame.Rect(left + (i % per_row) * cell_w, y + (i // per_row) * cell_h,
                                             cell_w, cell_h)))
            y += ((len(members) + per_row - 1) // per_row) * cell_h + 4
        if not groups:
            items.append(('empty', None, pygame.Rect((width - column) // 2, y, column, EMPTY_H)))
            y += EMPTY_H
        self._layout_key = key
        self._layout = {'items': items, 'cells': cells, 'bar': bar, 'height': y + 4, 'medal': medal}
        self.order = [a.key for a, _ in cells]
        if self.cursor is not None and self.cursor >= len(self.order):
            self.cursor = len(self.order) - 1 if self.order else None
        return self._layout

    def _size(self):
        surface = pygame.display.get_surface()
        return surface.get_size()

    def max_scroll(self):
        width, height = self._size()
        return max(0, self.layout(width)['height'] - self.view_rect(width, height).height)

    def content_region(self, width, height):
        """What slides when the hall or filter changes."""
        return self.view_rect(width, height)

    def transition_key(self):
        return self.hall, self.filter

    # -- moving around ---------------------------------------------------------------------------------
    def scroll_by(self, dy):
        self.scroll = clamp(self.scroll + dy, 0, self.max_scroll())

    def set_hall(self, hall, sound=True):
        hall %= self.hall_count()
        if hall == self.hall:
            return
        width = self._size()[0]
        past_bar = self.scroll >= self.layout(width)['bar'].y > 0
        self.hall = hall
        self.cursor = None
        self.scroll = 0.0
        if past_bar:                         # stay at the hall bar instead of jumping back up to the showcase
            self.scroll = float(min(self.layout(width)['bar'].y, self.max_scroll()))
        if sound:
            self.host.sound('swoosh')

    def cycle_filter(self):
        self.filter = (self.filter + 1) % len(FILTERS)
        self.cursor = None
        self.scroll = min(self.scroll, float(self.max_scroll()))
        self.host.sound('swoosh')

    def reveal(self, index):
        """Scroll so that cell `index` is on screen, below the pinned hall bar."""
        width, height = self._size()
        cells = self.layout(width)['cells']
        if not 0 <= index < len(cells):
            return
        rect, view = cells[index][1], self.view_rect(width, height)
        top = rect.y - BAR_H - 10 - (SIGN_H + 6 if self.hall == 0 else 0)
        if self.scroll > top:
            self.scroll = float(max(0, top))
        if rect.bottom + 4 > self.scroll + view.height:
            self.scroll = float(rect.bottom + 4 - view.height)
        self.scroll = clamp(self.scroll, 0, self.max_scroll())

    def move_cursor(self, dx, dy):
        width, height = self._size()
        cells = self.layout(width)['cells']
        if not cells:
            self.scroll_by(dy * 70)
            return
        if self.cursor is None:              # first press: the first medal that can be seen
            view = self.view_rect(width, height)
            self.cursor = next((i for i, (_, r) in enumerate(cells) if r.y - self.scroll >= BAR_H
                                and r.bottom - self.scroll <= view.height), 0)
        elif dx:
            self.cursor = int(clamp(self.cursor + dx, 0, len(cells) - 1))
        else:
            here = cells[self.cursor][1]
            ahead = [(i, r) for i, (_, r) in enumerate(cells) if (r.y - here.y) * dy > 0]
            if ahead:
                row = min(abs(r.y - here.y) for _, r in ahead)
                self.cursor = min((i for i, r in ahead if abs(r.y - here.y) == row),
                                  key=lambda i: abs(cells[i][1].centerx - here.centerx))
            elif dy < 0:
                self.scroll = 0.0
                return
        self.reveal(self.cursor)

    # -- exhibit -----------------------------------------------------------------------------------------
    def inspect(self, key):
        if key not in self.host.by_key:
            return
        self.sequence = list(self.order)
        if key not in self.sequence:         # opened from the showcase while a filter hides it
            self.sequence = [a.key for code, _ in self.host.groups for a in self.host.by_group[code]]
        self.detail = key
        self.detail_at, self.turn_at, self.turn = self.host.now(), -10.0, 0
        self.host.sound('swoosh')

    def turn_to(self, step):
        if self.detail is None or len(self.sequence) < 2:
            return
        i = self.sequence.index(self.detail) if self.detail in self.sequence else 0
        self.detail = self.sequence[(i + step) % len(self.sequence)]
        self.turn, self.turn_at = step, self.host.now()
        self.host.sound('swoosh')

    def leave_exhibit(self):
        key, self.detail = self.detail, None
        if key in self.order and self.cursor is not None:
            self.cursor = self.order.index(key)
        if key in self.order:
            self.reveal(self.order.index(key))
        self.host.sound('swoosh')

    # -- input ---------------------------------------------------------------------------------------------
    def back(self):
        """One step back: exhibit or directory first, then out of the gallery."""
        if self.detail is not None:
            self.leave_exhibit()
        elif self.directory:
            self.directory = False
            self.host.sound('swoosh')
        else:
            self.host.close()

    def on_key(self, key):
        if key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            self.back()
        elif key == pygame.K_a:
            self.host.close()
        elif self.detail is not None:
            if key in (pygame.K_LEFT, pygame.K_UP):
                self.turn_to(-1)
            elif key in (pygame.K_RIGHT, pygame.K_DOWN):
                self.turn_to(1)
            elif key in K_ENTER:
                self.leave_exhibit()
        elif self.directory:
            if key in (pygame.K_UP, pygame.K_LEFT):
                self.directory_row = (self.directory_row - 1) % self.hall_count()
            elif key in (pygame.K_DOWN, pygame.K_RIGHT):
                self.directory_row = (self.directory_row + 1) % self.hall_count()
            elif key in K_ENTER:
                self.directory = False
                self.set_hall(self.directory_row)
            elif key == pygame.K_TAB:
                self.directory = False
        elif key == pygame.K_LEFT:
            self.move_cursor(-1, 0)
        elif key == pygame.K_RIGHT:
            self.move_cursor(1, 0)
        elif key == pygame.K_UP:
            self.move_cursor(0, -1)
        elif key == pygame.K_DOWN:
            self.move_cursor(0, 1)
        elif key in K_ENTER:
            if self.cursor is not None and self.cursor < len(self.order):
                self.inspect(self.order[self.cursor])
        elif key in (pygame.K_q, pygame.K_LEFTBRACKET):
            self.set_hall(self.hall - 1)
        elif key in (pygame.K_e, pygame.K_RIGHTBRACKET):
            self.set_hall(self.hall + 1)
        elif key == pygame.K_f:
            self.cycle_filter()
        elif key == pygame.K_TAB:
            self.open_directory()
        elif key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            width, height = self._size()
            page = self.view_rect(width, height).height - BAR_H - 20
            self.cursor = None
            self.scroll_by(-page if key == pygame.K_PAGEUP else page)
        elif key == pygame.K_HOME:
            self.cursor, self.scroll = None, 0.0
        elif key == pygame.K_END:
            self.cursor, self.scroll = None, float(self.max_scroll())

    def on_press(self, pos):
        if self.host.back_rect().collidepoint(pos):
            self.back()
            return
        self.drag = [pos, self.scroll, False]

    def on_drag(self, pos):
        if not self.drag or self.detail is not None or self.directory:
            return
        dy = pos[1] - self.drag[0][1]
        if self.drag[2] or abs(dy) > 6:
            self.drag[2] = True
            self.scroll = clamp(self.drag[1] - dy, 0, self.max_scroll())

    def on_release(self, pos):
        drag, self.drag = self.drag, None
        if not drag:
            return
        if self.detail is not None:          # a sideways swipe turns to the next medal
            dx = pos[0] - drag[0][0]
            if abs(dx) > 50:
                self.turn_to(-1 if dx > 0 else 1)
                return
        if drag[2]:
            return
        for rect, action, arg in reversed(self.hits):
            if rect.collidepoint(pos) and rect.collidepoint(drag[0]):
                self.activate(action, arg)
                return
        if self.directory:
            self.back()

    def activate(self, action, arg):
        if action == 'inspect':
            if arg in self.order:
                if self.cursor is not None:
                    self.cursor = self.order.index(arg)
            self.inspect(arg)
        elif action == 'turn':
            self.turn_to(arg)
        elif action == 'hall':
            self.set_hall(self.hall + arg)
        elif action == 'filter':
            self.cycle_filter()
        elif action == 'directory':
            self.open_directory()
        elif action == 'goto':
            self.directory = False
            self.set_hall(arg)

    def open_directory(self):
        self.directory, self.directory_row = True, self.hall
        self.host.sound('swoosh')

    def on_wheel(self, direction):
        """direction: -1 = wheel up, 1 = wheel down."""
        if self.detail is not None:
            self.turn_to(direction)
        elif self.directory:
            self.directory_row = int(clamp(self.directory_row + direction, 0, self.hall_count() - 1))
        else:
            self.scroll_by(direction * 64)

    # ================================================================================== drawing ==
    def text(self, surface, text, pos, scale=1, fill=WHITE, outline=INK, anchor='center', shadow=None,
             gradient=None):
        image = self.font.render(text, scale, fill=fill, outline=outline, shadow=shadow, gradient=gradient)
        surface.blit(image, image.get_rect(**{anchor: pos}))
        return image.get_width()

    def fit(self, surface, text, pos, width, scale=2, fill=WHITE, outline=INK, anchor='center'):
        """The text at the largest size that fits `width`, cut with '..' if even the smallest does not."""
        for size in range(scale, 0, -1):
            image = self.font.render(text, size, fill=fill, outline=outline)
            if image.get_width() <= width:
                break
        else:
            size = 1
        if image.get_width() > width:
            image = self.font.render(str(text)[:max(1, columns_for(width, 1) - 2)] + '..', 1, fill=fill,
                                     outline=outline)
        surface.blit(image, image.get_rect(**{anchor: pos}))
        return image.get_width()

    def draw(self, surface):
        self.art.begin_frame()
        self.hits = []
        size = surface.get_size()
        self.draw_wall(surface)
        if self.detail is not None:
            self.draw_exhibit(surface)
        else:
            self.scroll = clamp(self.scroll, 0, self.max_scroll())
            self.draw_header(surface)
            self.draw_collection(surface)
            hints = (('ARROWS', 'BROWSE'), ('ENTER', 'INSPECT'), ('Q E', 'HALL'), ('ESC', 'BACK'))
            style.key_hints(surface, self.font, hints, (size[0] // 2, size[1] - HINT_H // 2))
            if self.directory:
                self.draw_directory(surface)

    # -- scenery ------------------------------------------------------------------------------------
    def draw_wall(self, surface):
        size = surface.get_size()
        if self._wall is None or self._wall.get_size() != size:
            self._wall = self._build_wall(size)
        surface.blit(self._wall, (0, 0))

    @staticmethod
    def _build_wall(size):
        width, height = size
        strip = pygame.Surface((1, 5), 0, 32)
        for y, color in enumerate(((42, 28, 64), (56, 36, 72), (48, 30, 60), (36, 22, 46), (24, 15, 32))):
            strip.set_at((0, y), color)
        wall = pygame.transform.smoothscale(strip, size)
        panels = pygame.Surface(size, pygame.SRCALPHA)
        step = 104
        first = (width % step) // 2
        for x in range(first - step, width + step, step):             # fluted pilasters
            panels.fill((0, 0, 0, 36), (x - 8, 0, 16, height))
            panels.fill((255, 218, 170, 22), (x - 8, 0, 1, height))
            panels.fill((0, 0, 0, 52), (x + 7, 0, 1, height))
            panels.fill((255, 218, 170, 10), (x - 2, 0, 1, height))
        for row, y in enumerate(range(150, height - HINT_H, 52)):     # a quiet damask of gold diamonds
            for x in range(first - step + step // 2, width + step, step):
                cx = x + (13 if row % 2 else -13)
                pygame.draw.polygon(panels, (255, 214, 120, 17), [(cx, y - 5), (cx + 4, y), (cx, y + 5), (cx - 4, y)])
        panels.fill((18, 10, 20, 150), (0, height - HINT_H, width, HINT_H))
        panels.fill((255, 214, 84, 110), (0, height - HINT_H, width, 1))
        wall.blit(panels, (0, 0))
        light = pygame.Surface((40, 40), 0, 32)                       # the lamp over the entrance
        for y in range(40):
            for x in range(40):
                v = max(0.0, 1.0 - math.hypot(x - 19.5, y - 19.5) / 19.5)
                light.set_at((x, y), (int(58 * v * v), int(40 * v * v), int(26 * v * v)))
        light = pygame.transform.smoothscale(light, (int(width * 1.25), int(min(height, 760) * 0.7)))
        wall.blit(light, light.get_rect(center=(width // 2, 30)), special_flags=pygame.BLEND_RGB_ADD)
        return wall

    def glow(self, color, radius):
        key = (color, int(radius))
        image = self._glows.get(key)
        if image is None:
            small = pygame.Surface((32, 32), pygame.SRCALPHA)
            for y in range(32):
                for x in range(32):
                    v = max(0.0, 1.0 - math.hypot(x - 15.5, y - 15.5) / 15.5)
                    small.set_at((x, y), color + (int(170 * v ** 1.6),))
            if len(self._glows) >= 12:
                self._glows.clear()
            image = self._glows[key] = pygame.transform.smoothscale(small, (int(radius) * 2, int(radius) * 2))
        return image

    def stand(self, width):
        """The soft shadow a medal stands on."""
        image = self._stands.get(width)
        if image is None:
            image = self._stands[width] = pygame.Surface((width, max(6, width // 7)), pygame.SRCALPHA)
            pygame.draw.ellipse(image, (0, 0, 0, 55), image.get_rect())
            pygame.draw.ellipse(image, (0, 0, 0, 60), image.get_rect().inflate(-width // 4, -2))
        return image

    def laurel(self, surface, center, side):
        """A gold laurel branch curving round the title; side = -1 left, 1 right."""
        image = self._laurels.get(side)
        if image is None:
            image = self._laurels[side] = self._build_laurel(side)
        surface.blit(image, image.get_rect(center=center))

    @staticmethod
    def _build_laurel(side):
        big = pygame.Surface((104, 152), pygame.SRCALPHA)            # painted at 4x, then smoothed down
        stem = [(86 - 62 * math.sin(t * 2.25), 142 - 124 * t) for t in (i / 20.0 for i in range(21))]
        pygame.draw.lines(big, INK, False, stem, 11)
        pygame.draw.lines(big, (196, 142, 44), False, stem, 5)

        def leaf(x, y, angle, length, color):
            ux, uy = math.cos(angle), math.sin(angle)
            points = []
            for along, across in ((0, 0), (0.3, 0.27), (0.65, 0.24), (1, 0), (0.65, -0.24), (0.3, -0.27)):
                points.append((x + ux * along * length - uy * across * length,
                               y + uy * along * length + ux * across * length))
            pygame.draw.polygon(big, color, points)
            pygame.draw.polygon(big, INK, points, 4)

        for n, i in enumerate((2, 6, 10, 14, 18)):
            (x, y), (nx, ny) = stem[i], stem[i + 1]
            heading = math.atan2(ny - y, nx - x)
            length = 38 - n * 3
            leaf(x, y, heading - 0.75, length, GOLD)
            leaf(x, y, heading + 0.75, length, PALE_GOLD)
        x, y = stem[-1]
        leaf(x, y, math.atan2(y - stem[-2][1], x - stem[-2][0]), 26, PALE_GOLD)
        image = pygame.transform.smoothscale(big, (26, 38))
        return image if side < 0 else pygame.transform.flip(image, True, False)

    def glint(self, surface, image, rect, cache_key, phase):
        """One pass of light over an earned medal; `phase` runs 0..1."""
        size = rect.width
        band = pygame.Surface((size, size), pygame.SRCALPHA)
        x = -size * 0.6 + phase * size * 2.0
        for half, alpha in ((size * 0.14, 46), (size * 0.05, 96)):
            pygame.draw.polygon(band, (255, 255, 255, alpha),
                                [(x - half, 0), (x + half, 0), (x + half - size * 0.45, size),
                                 (x - half - size * 0.45, size)])
        band.blit(self.art.silhouette(image, cache_key), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        surface.blit(band, rect)

    # -- header ---------------------------------------------------------------------------------------
    def draw_header(self, surface):
        width = surface.get_width()
        cx = width // 2
        self.text(surface, 'ACHIEVEMENT', (cx, 17), 2, fill=CREAM)
        image = self.font.render('GALLERY', 4, gradient=((255, 240, 150), (240, 150, 40)), outline=INK,
                                 shadow=(16, 8, 22))
        title = image.get_rect(center=(cx, 45))
        surface.blit(image, title)
        self.laurel(surface, (title.left - 20, title.centery - 1), -1)
        self.laurel(surface, (title.right + 20, title.centery - 1), 1)

        plaque = pygame.Rect(0, 65, min(width - 16, 460), 64)
        plaque.centerx = cx
        style.plate(surface, plaque, (60, 38, 70), INK, 10)
        pygame.draw.rect(surface, (160, 118, 60), plaque.inflate(-8, -8), 1, border_radius=7)
        done, total = self.tally()
        big = self.font.render(done, 4, fill=WHITE, outline=INK)
        surface.blit(big, (plaque.x + 12, plaque.y + 8))
        small = self.font.render('/%d' % total, 2, fill=PALE_GOLD, outline=INK)
        left = plaque.x + 12 + big.get_width()
        surface.blit(small, (left, plaque.y + 20))
        left += small.get_width() + 12
        bar = pygame.Rect(left, plaque.y + 11, plaque.right - 14 - left, 12)
        self.progress_bar(surface, bar, done / float(total or 1), GOLD)
        percent = 100.0 * done / (total or 1)
        self.text(surface, '%d%%' % percent if done in (0, total) else '%.1f%%' % percent,
                  (bar.right, bar.bottom + 8), 1, fill=PALE_GOLD, anchor='midright')
        remaining = total - done
        self.text(surface, '%d TO FIND' % remaining if remaining else 'COLLECTION COMPLETE',
                  (bar.x, bar.bottom + 8), 1, fill=MUTED, anchor='midleft')
        slot = (plaque.width - 16) / 4.0
        for i, (tier, (have, all_)) in enumerate(self.tier_tally()):
            label = self.font.render('%d/%d' % (have, all_), 1, fill=lighten(TIER_COLOR[tier], 0.25), outline=INK)
            x = int(plaque.x + 8 + slot * i + (slot - 17 - label.get_width()) / 2)
            surface.blit(self.art.empty(tier, 17), (x, plaque.bottom - 21))
            surface.blit(label, label.get_rect(midleft=(x + 19, plaque.bottom - 12)))

    def progress_bar(self, surface, rect, fraction, color):
        pygame.draw.rect(surface, INK, rect, border_radius=rect.h // 2)
        pygame.draw.rect(surface, (36, 24, 48), rect.inflate(-4, -4), border_radius=rect.h // 2)
        inner = rect.inflate(-4, -4)
        if fraction > 0:
            fill = pygame.Rect(inner.x, inner.y, max(inner.h, int(round(inner.w * min(1.0, fraction)))), inner.h)
            pygame.draw.rect(surface, color, fill, border_radius=inner.h // 2)
            if fill.w > inner.h:
                surface.fill(lighten(color, 0.45), (fill.x + inner.h // 2, fill.y + 1, fill.w - inner.h, 2))

    # -- the collection --------------------------------------------------------------------------------
    def draw_collection(self, surface):
        width, height = surface.get_size()
        view = self.view_rect(width, height)
        layout = self.layout(width)
        scroll = int(self.scroll)
        now = self.host.now()
        opening = now - self.opened_at
        mouse = pygame.mouse.get_pos()
        previous = surface.get_clip()
        bar = layout['bar'].move(0, view.y - scroll)
        pinned = bar.y < view.y
        clip = view.copy()
        if pinned:
            clip.y, clip.height = view.y + BAR_H + 2, view.height - BAR_H - 2
        surface.set_clip(clip)
        for kind, obj, rect in layout['items']:
            shown = rect.move(0, view.y - scroll)
            if shown.bottom < view.y or shown.y > view.bottom:
                continue
            if kind == 'showcase':
                self.draw_showcase(surface, shown, clip)
            elif kind == 'sign':
                self.draw_sign(surface, shown, obj)
            else:
                self.draw_empty(surface, shown)
        for index, (a, rect) in enumerate(layout['cells']):
            shown = rect.move(0, view.y - scroll)
            if shown.bottom < clip.y or shown.y > clip.bottom:
                continue
            rise = 0
            if opening < OPEN_SECONDS:                            # rows settle onto their stands, top first
                row = max(0, (shown.y - view.y) // rect.height)
                rise = int(16 * (1.0 - ease_out(clamp((opening - 0.05 * row) / 0.25, 0.0, 1.0))))
            hover = shown.collidepoint(mouse) and clip.collidepoint(mouse) and not self.directory
            self.draw_cell(surface, shown.move(0, rise), a, layout['medal'],
                           selected=index == self.cursor, hover=hover)
            self.hits.append((shown.clip(clip), 'inspect', a.key))
        surface.set_clip(view)
        if pinned:
            bar.y = view.y
            surface.fill((20, 12, 28), (0, view.y, width, BAR_H + 2))
            surface.fill((140, 104, 56), (0, view.y + BAR_H + 2, width, 1))
        self.draw_hall_bar(surface, bar)
        surface.set_clip(previous)

        limit = max(0, layout['height'] - view.height)
        if limit:
            track = pygame.Rect(width - 6, view.y + 2, 3, view.height - 4)
            pygame.draw.rect(surface, INK, track, border_radius=2)
            size = max(24, int(track.h * view.height / float(layout['height'])))
            y = track.y + int((track.h - size) * self.scroll / limit)
            pygame.draw.rect(surface, GOLD, (track.x, y, 3, size), border_radius=2)

    def draw_cell(self, surface, rect, a, medal_size, selected=False, hover=False):
        unlocked = self.host.unlocked(a)
        state = EARNED if unlocked else (SEALED if self.host.is_hidden(a) else LOCKED)
        lift = 3 if (selected or hover) else 0
        box = pygame.Rect(0, 0, medal_size, medal_size)
        box.midtop = (rect.centerx, rect.y + 4 - lift)
        stand = self.stand(medal_size * 4 // 5)
        surface.blit(stand, stand.get_rect(center=(rect.centerx, rect.y + 2 + medal_size)))
        if selected or hover:
            halo = self.glow(TIER_COLOR[a.tier] if unlocked else (150, 132, 180), medal_size * 2 // 3)
            surface.blit(halo, halo.get_rect(center=box.center))
        surface.blit(self.art.medal(a.key, a.tier, state, medal_size, wait=True), box)
        if not unlocked:
            lock = self.art.padlock(20)
            surface.blit(lock, lock.get_rect(center=(box.right - 12, box.bottom - 13)))
        if selected:
            frame = rect.inflate(-4, -2).move(0, -1)
            for sx, x in ((1, frame.x), (-1, frame.right - 2)):
                for sy, y in ((1, frame.y), (-1, frame.bottom - 2)):
                    surface.fill(GOLD, (x if sx > 0 else x - 7, y, 9, 2))
                    surface.fill(GOLD, (x, y if sy > 0 else y - 7, 2, 9))
        top = rect.y + medal_size + 8
        if unlocked:
            fill = PALE_GOLD if (selected or hover) else WHITE
            for i, line in enumerate(wrap(a.name, columns_for(rect.width - 2, 1), 2)):
                self.text(surface, line, (rect.centerx, top + 5 + i * 10), 1, fill=fill)
        else:
            self.text(surface, '???', (rect.centerx, top + 5), 1, fill=MUTED)

    def draw_showcase(self, surface, rect, clip):
        style.plate(surface, rect, VELVET, INK, 12)
        pygame.draw.rect(surface, (196, 150, 70), rect.inflate(-10, -10), 1, border_radius=8)
        for x in (rect.x + 9, rect.right - 10):
            for y in (rect.y + 9, rect.bottom - 10):
                pygame.draw.circle(surface, GOLD, (x, y), 2)
        a = self.featured()
        if a is None:
            self.draw_invitation(surface, rect)
            return
        now = self.host.now()
        centre = (rect.x + 64, rect.centery - 1)
        halo = self.glow(TIER_COLOR[a.tier], 62)
        surface.set_clip(rect.inflate(-6, -6).clip(clip))
        surface.blit(halo, halo.get_rect(center=centre))
        surface.set_clip(clip)
        image = self.art.medal(a.key, a.tier, EARNED, 98)
        box = image.get_rect(center=centre)
        surface.blit(image, box)
        phase = (now % (GLINT_EVERY + 1.0)) / GLINT_SECONDS
        if phase < 1.0:
            self.glint(surface, image, box, (a.key, 98), phase)

        x = rect.x + 124
        room = rect.right - x - 12
        name = wrap(a.name, columns_for(room, 2), 2)
        desc = wrap(a.desc, columns_for(room, 1), 2)
        block = 11 + len(name) * 18 + 13 + len(desc) * 10
        y = rect.centery - block // 2
        self.text(surface, 'YOUR FINEST MEDAL', (x, y + 4), 1, fill=GOLD, anchor='midleft')
        y += 12
        for line in name:
            self.text(surface, line, (x, y + 9), 2, anchor='midleft')
            y += 18
        self.text(surface, '%s MEDAL' % TIER_NAME[a.tier], (x, y + 6), 1,
                  fill=lighten(TIER_COLOR[a.tier], 0.3), anchor='midleft')
        y += 14
        for line in desc:
            self.text(surface, line, (x, y + 5), 1, fill=CREAM, anchor='midleft')
            y += 10
        self.hits.append((rect.clip(clip), 'inspect', a.key))

    def draw_invitation(self, surface, rect):
        """Before the first medal: the four empty bodies, and how to earn the first one."""
        gap = min(76, (rect.width - 40) // 4)
        x = rect.centerx - gap * 3 // 2
        for i, tier in enumerate(TIERS):
            y = rect.y + 40 + (0 if i in (1, 2) else 5)
            image = self.art.blank(tier, 58)
            surface.blit(image, image.get_rect(center=(x + gap * i, y)))
        room = rect.width - 28
        self.fit(surface, 'YOUR COLLECTION STARTS HERE', (rect.centerx, rect.y + 84), room, 2, fill=PALE_GOLD)
        self.fit(surface, 'PASS ONE PIPE TO EARN YOUR FIRST MEDAL', (rect.centerx, rect.y + 102), room, 1,
                 fill=CREAM)

    def draw_hall_bar(self, surface, rect):
        title, members = self.hall_info()
        mouse = pygame.mouse.get_pos()

        def button(area, label, action, arg=None, scale=2):
            hover = area.collidepoint(mouse) and not self.directory
            style.plate(surface, area, lighten((96, 62, 100), 0.16) if hover else (96, 62, 100), INK, 8)
            self.text(surface, label, (area.centerx, area.centery), scale, fill=PALE_GOLD)
            self.hits.append((area, action, arg))

        body = pygame.Rect(rect.x, rect.y + 2, rect.width, rect.height - 6)
        prev = pygame.Rect(body.x, body.y, 28, body.h)
        chip = pygame.Rect(body.right - 58, body.y, 58, body.h)
        after = pygame.Rect(chip.x - 32, body.y, 28, body.h)
        name = pygame.Rect(prev.right + 4, body.y, after.x - prev.right - 8, body.h)
        button(prev, '<', 'hall', -1)
        button(after, '>', 'hall', 1)
        button(chip, FILTERS[self.filter], 'filter', scale=1)
        hover = name.collidepoint(mouse) and not self.directory
        style.plate(surface, name, (252, 240, 200) if hover else PARCHMENT, INK, 8)
        done, total = self.tally(members)
        count = self.font.render('%d/%d' % (done, total), 1, fill=BRICK)
        surface.blit(count, count.get_rect(midright=(name.right - 10, name.centery - 2)))
        room = name.width - count.get_width() - 26
        self.fit(surface, title, (name.x + 9, name.centery - 2), room, 2, fill=DARK, outline=None, anchor='midleft')
        track = pygame.Rect(name.x + 9, name.bottom - 8, name.width - 18, 3)
        surface.fill(PARCHMENT_LINE, track)
        if done:
            surface.fill(ORANGE, (track.x, track.y, max(2, int(track.w * done / float(total))), track.h))
        self.hits.append((name, 'directory', None))

    def draw_sign(self, surface, rect, code):
        """The room sign over each hall in the ALL HALLS walk."""
        title = dict(self.host.groups)[code]
        done, total = self.tally(self.host.by_group[code])
        style.plate(surface, rect.inflate(-4, -2), (58, 36, 70), INK, 7)
        for x in (rect.x + 12, rect.right - 13):
            pygame.draw.polygon(surface, GOLD, [(x, rect.centery - 4), (x + 3, rect.centery), (x, rect.centery + 4),
                                                (x - 3, rect.centery)])
        right = rect.right - 22
        right -= self.text(surface, '%d/%d' % (done, total), (right, rect.centery), 1,
                           fill=GOLD if done == total else PALE_GOLD, anchor='midright')
        self.fit(surface, title, (rect.x + 22, rect.centery), right - rect.x - 32, 2, fill=CREAM, anchor='midleft')

    def draw_empty(self, surface, rect):
        style.plate(surface, rect.inflate(-4, -10), (52, 34, 66), INK, 10)
        first, second = (('NO MEDALS HERE YET', 'SWITCH THE FILTER TO SEE WHAT AWAITS') if self.filter == 1
                         else ('NOTHING IS MISSING', 'EVERY MEDAL IN THIS HALL IS YOURS'))
        self.fit(surface, first, (rect.centerx, rect.centery - 10), rect.width - 24, 2, fill=PALE_GOLD)
        self.fit(surface, second, (rect.centerx, rect.centery + 14), rect.width - 24, 1, fill=CREAM)

    # -- directory ---------------------------------------------------------------------------------------
    def draw_directory(self, surface):
        width, height = surface.get_size()
        style.backdrop(surface, 190)
        rows = self.hall_count()
        row_h = int(clamp((height - 120) // rows, 20, 28))
        panel = pygame.Rect(0, 0, min(width - 24, 400), 40 + rows * row_h + 10)
        panel.center = (width // 2, (height + 44) // 2)
        style.plate(surface, panel, (54, 34, 66), INK, 12)
        pygame.draw.rect(surface, (160, 118, 60), panel.inflate(-8, -8), 1, border_radius=9)
        self.text(surface, 'HALLS OF THE GALLERY', (panel.centerx, panel.y + 21), 2, fill=PALE_GOLD)
        self.hits = []
        mouse = pygame.mouse.get_pos()
        for hall in range(rows):
            title, members = self.hall_info(hall)
            done, total = self.tally(members)
            row = pygame.Rect(panel.x + 10, panel.y + 40 + hall * row_h, panel.width - 20, row_h - 2)
            if row.collidepoint(mouse):
                self.directory_row = hall
            chosen = hall == self.directory_row
            pygame.draw.rect(surface, (110, 70, 112) if chosen else (42, 26, 54), row, border_radius=5)
            if chosen:
                pygame.draw.rect(surface, GOLD, row, 1, border_radius=5)
            count = pygame.Rect(row.right - 48, row.y, 44, row.h)
            track = pygame.Rect(count.x - 58, row.centery - 3, 52, 6)
            self.text(surface, '%d/%d' % (done, total), (count.right - 2, row.centery), 1,
                      fill=GOLD if done == total else CREAM, anchor='midright')
            pygame.draw.rect(surface, INK, track, border_radius=3)
            if done:
                pygame.draw.rect(surface, GOLD, (track.x, track.y, max(4, int(track.w * done / float(total))),
                                                 track.h), border_radius=3)
            self.fit(surface, title, (row.x + 8, row.centery), track.x - row.x - 14, 1,
                     fill=PALE_GOLD if hall == self.hall else WHITE, anchor='midleft')
            self.hits.append((row, 'goto', hall))

    # -- exhibit -----------------------------------------------------------------------------------------
    def placard(self, a, width):
        """Measure the words that go with a medal before anything is placed."""
        unlocked = self.host.unlocked(a)
        hidden = self.host.is_hidden(a)
        name = a.name if unlocked else '???'
        scale = 3
        lines = wrap(name, columns_for(width, scale))
        if len(lines) > 2:
            scale = 2
            lines = wrap(name, columns_for(width, scale), 2)
        story = wrap(a.desc if unlocked else a.hint, columns_for(width - 24, 2), 3)
        progress = None if unlocked else self.host.progress(a)
        if progress and hidden and progress[0] <= 0:
            progress = None                  # a sealed exhibit gives nothing away before it has begun
        head = len(lines) * (8 * scale + 2) + 4 + 27
        card = 22 + len(story) * 18 + 30 + (36 if progress else 0) + 22
        return {'unlocked': unlocked, 'hidden': hidden, 'scale': scale, 'lines': lines, 'story': story,
                'progress': progress, 'head': head, 'card': card}

    def exhibit_layout(self, width, height, words=None):
        """Where the medal, the words and the rank strip go; the whole composition is centred."""
        top, bottom = 54, height - HINT_H - self.host.bottom_inset()
        wide = width >= 640 and width >= height * 1.1
        if wide:
            stage_w = width * 46 // 100
            medal = int(clamp(min(stage_w - 110, height - 200), 130, 256))
            info_w = min(440, width - stage_w - 28)
            words = words or self.placard(self.host.by_key[self.detail], info_w)
            block = words['head'] + words['card']
            rank = top + block + RANK_H <= bottom
            block += RANK_H if rank else 0
            info = pygame.Rect(stage_w + 12, top + max(0, (bottom - top - block) // 2), info_w, words['head']
                               + words['card'])
            centre = (stage_w // 2 + 8, (top + bottom) // 2 - 6)
        else:
            info_w = min(width - 20, 440)
            words = words or self.placard(self.host.by_key[self.detail], info_w)
            block = words['head'] + words['card']
            room = bottom - top - block - 26                          # what is left for the medal
            medal = int(clamp(min(width - 140, room - RANK_H, 256), 120, 256))
            if room - medal < RANK_H:                                 # a short window: drop the strip, not the medal
                medal = int(clamp(min(width - 140, room, 256), 112, 256))
            rank = room - medal >= RANK_H
            spare = max(0, room - medal - (RANK_H if rank else 0))
            # centred on a typical card height, so the medal does not jump while paging
            steady = max(0, room - medal - (RANK_H if rank else 0) + block - max(block, 210))
            start = top + min(steady // 2, spare)
            centre = (width // 2, start + medal // 2 + 2)
            info = pygame.Rect((width - info_w) // 2, start + medal + 26, info_w, words['head'] + words['card'])
        return {'wide': wide, 'medal': medal, 'centre': centre, 'info': info, 'rank': rank, 'words': words}

    def draw_exhibit(self, surface):
        width, height = surface.get_size()
        a = self.host.by_key[self.detail]
        lay = self.exhibit_layout(width, height)
        words = lay['words']
        unlocked, hidden = words['unlocked'], words['hidden']
        state = EARNED if unlocked else (SEALED if hidden else LOCKED)
        now = self.host.now()
        size, (cx, cy) = lay['medal'], lay['centre']
        style.backdrop(surface, 120)

        hall = dict(self.host.groups)[a.group]
        self.fit(surface, hall, (width // 2, 19), width - 100, 2, fill=PALE_GOLD)
        if a.key in self.sequence:
            self.text(surface, 'EXHIBIT %d OF %d' % (self.sequence.index(a.key) + 1, len(self.sequence)),
                      (width // 2, 38), 1, fill=MUTED)

        halo = self.glow(TIER_COLOR[a.tier] if unlocked else (120, 106, 160), size * 3 // 4)
        surface.blit(halo, halo.get_rect(center=(cx, cy)))
        self.draw_pedestal(surface, cx, cy + size // 2 - 1, size * 7 // 10, a.tier if unlocked else None)

        image = self.art.medal(a.key, a.tier, state, size)
        enter = clamp((now - self.detail_at) / 0.28, 0.0, 1.0)
        turn = clamp((now - self.turn_at) / 0.18, 0.0, 1.0)
        shift = int(self.turn * 46 * (1.0 - ease_out(turn)))
        bob = int(round(2.4 * math.sin(now * 1.7))) if unlocked else 0
        if enter < 1.0:
            scale = max(0.05, 0.7 + 0.3 * ease_out_back(enter))
            grown = pygame.transform.smoothscale(image, (int(size * scale), int(size * scale)))
            surface.blit(grown, grown.get_rect(center=(cx, cy - 4)))
        else:
            if turn < 1.0:
                image = image.copy()
                image.set_alpha(int(80 + 175 * turn))
            box = image.get_rect(center=(cx + shift, cy - 4 + bob))
            surface.blit(image, box)
            if unlocked and turn >= 1.0:
                phase = ((now - self.detail_at - 0.35) % GLINT_EVERY) / GLINT_SECONDS
                if phase < 1.0:
                    self.glint(surface, image, box, (a.key, size), phase)
        if not unlocked:
            lock = self.art.padlock(max(30, size // 5))
            surface.blit(lock, lock.get_rect(center=(cx + size * 31 // 100, cy + size * 30 // 100)))

        if len(self.sequence) > 1:
            mouse = pygame.mouse.get_pos()
            for step, x in ((-1, cx - size // 2 - 40), (1, cx + size // 2 + 8)):
                area = pygame.Rect(clamp(x, 6, width - 38), cy - 24, 32, 48)
                hover = area.collidepoint(mouse)
                style.plate(surface, area, lighten((96, 62, 100), 0.2) if hover else (96, 62, 100), INK, 9)
                self.text(surface, '<' if step < 0 else '>', area.center, 3, fill=PALE_GOLD)
                self.hits.append((area, 'turn', step))

        rise = int(14 * (1.0 - ease_out(enter)))
        info = lay['info'].move(0, rise)
        bottom = self.draw_placard(surface, info, a, words)
        if lay['rank'] and bottom + RANK_H <= height - HINT_H - self.host.bottom_inset():
            self.draw_rank(surface, info.centerx, bottom + 10, a.tier)
        hints = (('< >', 'NEXT MEDAL'), ('ESC', 'BACK'))
        style.key_hints(surface, self.font, hints, (width // 2, height - HINT_H // 2))

    def draw_pedestal(self, surface, cx, top, width, tier):
        """A short stone drum with a rim in the medal's metal."""
        rim = TIER_COLOR[tier] if tier else (132, 120, 156)
        face = pygame.Rect(0, 0, width, 13)
        face.midtop = (cx, top)
        pygame.draw.ellipse(surface, (10, 6, 16), face.move(0, 12).inflate(12, 2))
        pygame.draw.ellipse(surface, (54, 34, 62), face.move(0, 9))
        pygame.draw.rect(surface, (54, 34, 62), (face.x, face.centery, face.w, 9))
        pygame.draw.line(surface, INK, (face.x, face.centery), (face.x, face.centery + 9), 2)
        pygame.draw.line(surface, INK, (face.right - 1, face.centery), (face.right - 1, face.centery + 9), 2)
        pygame.draw.ellipse(surface, INK, face)
        pygame.draw.ellipse(surface, rim, face.inflate(-4, -2))
        pygame.draw.ellipse(surface, (96, 66, 100), face.inflate(-14, -6))

    def draw_rank(self, surface, cx, y, tier):
        """The four medal bodies side by side, the one in front of you lit."""
        spot = 68
        for i, other in enumerate(TIERS):
            x = cx + int((i - 1.5) * spot)
            here = other == tier
            if here:
                halo = self.glow(TIER_COLOR[tier], 30)
                surface.blit(halo, halo.get_rect(center=(x, y + 18)))
            image = self.art.empty(other, 38) if here else self.art.blank(other, 30)
            surface.blit(image, image.get_rect(center=(x, y + 18)))
            self.text(surface, TIER_NAME[other], (x, y + 44), 1,
                      fill=lighten(TIER_COLOR[other], 0.3) if here else MUTED)

    def draw_placard(self, surface, area, a, words):
        """Name, tier, status and the card of facts; returns where the card ends."""
        unlocked, hidden, scale = words['unlocked'], words['hidden'], words['scale']
        y = area.y
        for line in words['lines']:
            self.text(surface, line, (area.centerx, y + 4 * scale), scale, fill=WHITE if unlocked else MUTED)
            y += 8 * scale + 2
        y += 4

        tier = self.font.render('%s MEDAL' % TIER_NAME[a.tier], 1, fill=WHITE, outline=INK)
        status = self.font.render('UNLOCKED' if unlocked else 'LOCKED', 1, fill=WHITE, outline=INK)
        tier_box = pygame.Rect(0, y, tier.get_width() + 20, 19)
        status_box = pygame.Rect(0, y, status.get_width() + 20, 19)
        tier_box.x = area.centerx - (tier_box.w + status_box.w + 8) // 2
        status_box.x = tier_box.right + 8
        for box, image, color in ((tier_box, tier, TIER_DEEP[a.tier]),
                                  (status_box, status, EARNED_GREEN if unlocked else LOCKED_SLATE)):
            pygame.draw.rect(surface, INK, box, border_radius=9)
            pygame.draw.rect(surface, color, box.inflate(-2, -2), border_radius=8)
            surface.blit(image, image.get_rect(center=box.center))
        pygame.draw.rect(surface, TIER_COLOR[a.tier], tier_box.inflate(-2, -2), 1, border_radius=8)
        y += 27

        story, progress = words['story'], words['progress']
        card = pygame.Rect(area.x, y, area.width, words['card'])
        style.plate(surface, card, PARCHMENT, INK, 10)
        x, right = card.x + 12, card.right - 12
        y = card.y + 10
        self.text(surface, 'THE FEAT' if unlocked else 'CLUE', (x, y + 3), 1, fill=BRICK, outline=None,
                  anchor='midleft')
        if not unlocked and hidden:
            self.text(surface, 'SEALED EXHIBIT', (right, y + 3), 1, fill=LOCKED_SLATE, outline=None,
                      anchor='midright')
        y += 12
        for line in story:
            self.text(surface, line, (card.centerx, y + 9), 2, fill=DARK, outline=None)
            y += 18
        y += 4
        surface.fill(PARCHMENT_LINE, (x, y, right - x, 2))
        y += 11
        if unlocked:
            stamp = self.host.unlock_stamp(a.key)
            label, value = 'EARNED', date_text(stamp) if stamp else 'DATE NOT RECORDED'
        else:
            label, value = 'STATUS', 'NOT YET EARNED'
        self.text(surface, label, (x, y + 3), 1, fill=BRICK, outline=None, anchor='midleft')
        self.text(surface, value, (right, y + 3), 1, fill=DARK, outline=None, anchor='midright')
        y += 15
        if progress:
            current, target, unit = progress
            shown = min(current, target)
            fraction = shown / float(target or 1)
            title = 'SOMETHING IS STIRRING' if hidden else 'PROGRESS'
            amount = '%d%%' % int(fraction * 100) if hidden else '%d / %d %s' % (shown, target, unit)
            self.text(surface, title, (x, y + 5), 1, fill=BRICK, outline=None, anchor='midleft')
            self.text(surface, amount, (right, y + 5), 1, fill=DARK, outline=None, anchor='midright')
            self.progress_bar(surface, pygame.Rect(x, y + 13, right - x, 12), fraction, ORANGE)
            y += 34
        self.text(surface, 'SECRET' if a.secret and unlocked else 'REWARD', (x, y + 6), 1, fill=BRICK,
                  outline=None, anchor='midleft')
        self.text(surface, '%d PROFILE XP' % self.host.reward_xp(a), (right, y + 6), 1, fill=DARK,
                  outline=None, anchor='midright')
        return card.bottom
