"""How the Magnet power-up looks (v2.9.0). Presentation only.

Nothing here moves an item, picks one up, keeps time for the power-up or draws a random number: the mode tells
it what is happening and it paints that.

    field      a ring of beads at the REAL pull radius, "(( ))" waves closing on the bird, sparks spiralling in
    links      drawn only to items the magnet is pulling right now: two bowed field lines, chevrons pointing at
               the bird, a ring round the item and speed lines behind it
    badge      a horseshoe magnet over the bird's head
    moments    switch-on (the field opens out), refill pulse, catch (a ring closes on the bird), last two
               seconds (badge and ring blink), switch-off (everything falls back into the bird)

Every moving part is a function of time, so nothing is created per frame and nothing can pile up. Sprites are
made once, on first use, and there is a fixed number of them.
"""
import math

import pygame

PINK = (255, 96, 140)
ROSE = (255, 176, 202)
WHITE = (255, 255, 255)
EDGE = (92, 28, 62)          # dark rim: keeps the pink readable on a day sky, a night sky and pink blossom alike

ON_TIME = 0.45
OFF_TIME = 0.40
PULSE_TIME = 0.35
ABSORB_TIME = 0.28
WARN_TIME = 2.0              # the last seconds blink

BEADS = 30
WAVES = 3
WAVE_STEPS = 12              # cached bracket sizes
WAVE_FAR, WAVE_NEAR = 0.94, 0.27          # a wave travels between these fractions of the radius
WAVE_ARC = 36                # degrees above and below the horizontal
HEADINGS = 32                # cached chevron directions

_BADGE = ('.ww.....ww.',
          '.ww.....ww.',
          '.##.....##.',
          '.##.....##.',
          '.##.....##.',
          '.###...###.',
          '..#######..',
          '...#####...')


def _ease_out_cubic(t):
    t = min(1.0, max(0.0, t))
    return 1.0 - (1.0 - t) ** 3


def _ease_out_back(t):
    t = min(1.0, max(0.0, t)) - 1.0
    return 1.0 + 2.70158 * t * t * t + 1.70158 * t * t


class MagnetFx(object):
    def __init__(self, radius):
        self.radius = int(radius)
        self._aura = None
        self._dots = None
        self._badge = None
        self._waves = {}
        self._chevrons = {}
        self.reset()

    # -- state ----------------------------------------------------------------------------------------------------
    def reset(self):
        self.on = False
        self.age = 0.0
        self.off_t = 0.0
        self.pulse_t = 0.0
        self.absorb_t = 0.0

    def activate(self):
        """Picked up. Taking another one while it runs only sends a pulse through the field."""
        if self.on:
            self.pulse_t = PULSE_TIME
            return
        self.on = True
        self.age = 0.0
        self.off_t = self.pulse_t = 0.0

    def release(self):
        """The power-up ran out (or the run ended): collapse into the bird."""
        if self.on:
            self.on = False
            self.pulse_t = 0.0
            self.off_t = OFF_TIME

    def absorb(self):
        """A pulled item reached the bird."""
        self.absorb_t = ABSORB_TIME

    def update(self, dt):
        if self.on or self.off_t > 0:
            self.age += dt
        self.off_t = max(0.0, self.off_t - dt)
        self.pulse_t = max(0.0, self.pulse_t - dt)
        self.absorb_t = max(0.0, self.absorb_t - dt)

    @property
    def visible(self):
        return self.on or self.off_t > 0 or self.absorb_t > 0

    def envelope(self):
        """(presence 0..1, size factor of the field)."""
        if self.on:
            k = min(1.0, self.age / ON_TIME)
            return k, _ease_out_back(k)
        if self.off_t > 0:
            k = self.off_t / OFF_TIME
            return k, k * k
        return 0.0, 0.0

    def blink_dim(self, remaining):
        """True on the dim half of the warning blink."""
        if not self.on or remaining <= 0 or remaining > WARN_TIME:
            return False
        period = 0.26 if remaining > 0.9 else 0.14
        return int(remaining / period) % 2 == 0

    # -- cached sprites -------------------------------------------------------------------------------------------
    def aura(self):
        """A very soft pink glow that gathers toward the edge of the range."""
        if self._aura is None:
            r = self.radius
            surf = pygame.Surface((2 * r + 2, 2 * r + 2), pygame.SRCALPHA)
            for i in range(r, 0, -3):
                k = i / float(r)
                pygame.draw.circle(surf, PINK + (int(3 + 30 * k ** 5),), (r + 1, r + 1), i)
            self._aura = surf
        return self._aura

    def dots(self):
        """(large bead, small bead, spark): tiny square pixels with a dark rim."""
        if self._dots is None:
            def bead(size, core):
                s = pygame.Surface((size + 2, size + 2), pygame.SRCALPHA)
                s.fill(EDGE, (1, 0, size, size + 2))
                s.fill(EDGE, (0, 1, size + 2, size))
                s.fill(core, (1, 1, size, size))
                if size >= 4:
                    s.fill(WHITE, (1, 1, 2, 2))
                return s
            self._dots = (bead(5, PINK), bead(3, ROSE), bead(2, WHITE))
        return self._dots

    def wave(self, step, side):
        """One bracket of a wave: (surface, offset from the bird's centre). side is +1 right, -1 left."""
        cached = self._waves.get((step, side))
        if cached is None:
            r = self.radius * (WAVE_FAR - (WAVE_FAR - WAVE_NEAR) * (step + 0.5) / WAVE_STEPS)
            points = []
            for i in range(11):
                a = math.radians(-WAVE_ARC + 2 * WAVE_ARC * i / 10.0)
                points.append((side * r * math.cos(a), r * math.sin(a)))
            left = int(min(p[0] for p in points)) - 5
            top = int(min(p[1] for p in points)) - 5
            width = int(max(p[0] for p in points)) - left + 6
            height = int(max(p[1] for p in points)) - top + 6
            surf = pygame.Surface((width, height), pygame.SRCALPHA)
            local = [(x - left, y - top) for x, y in points]
            for color, thick in ((EDGE, 7), (PINK, 4), (ROSE, 2)):
                pygame.draw.lines(surf, color, False, local, thick)
                for end in (local[0], local[-1]):
                    pygame.draw.circle(surf, color, (int(end[0]), int(end[1])), thick // 2)
            cached = self._waves[(step, side)] = (surf, (left, top))
        return cached

    def chevron(self, angle):
        """An arrow head pointing along `angle` (radians, screen coordinates)."""
        index = int(round(angle / (2 * math.pi) * HEADINGS)) % HEADINGS
        image = self._chevrons.get(index)
        if image is None:
            a = index * 2 * math.pi / HEADINGS
            ca, sa = math.cos(a), math.sin(a)
            image = pygame.Surface((18, 18), pygame.SRCALPHA)

            def at(x, y):
                return (9 + x * ca - y * sa, 9 + x * sa + y * ca)
            points = [at(-3, -5), at(3, 0), at(-3, 5)]
            for color, thick in ((EDGE, 5), (WHITE, 2)):
                pygame.draw.lines(image, color, False, points, thick)
            self._chevrons[index] = image
        return image

    def badge(self):
        """The horseshoe magnet: the same shape and colour as the pick-up."""
        if self._badge is None:
            w, h = len(_BADGE[0]) + 2, len(_BADGE) + 2
            small = pygame.Surface((w, h), pygame.SRCALPHA)
            cells = [(x + 1, y + 1, c) for y, row in enumerate(_BADGE) for x, c in enumerate(row) if c != '.']
            for x, y, _ in cells:
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        small.set_at((x + dx, y + dy), EDGE)
            for x, y, c in cells:
                small.set_at((x, y), WHITE if c == 'w' else PINK)
            for x, y, c in cells:                                  # a highlight down the left arm
                if c == '#' and x == 2:
                    small.set_at((x, y), ROSE)
            self._badge = pygame.transform.scale(small, (w * 2, h * 2))
        return self._badge

    # -- drawing --------------------------------------------------------------------------------------------------
    def draw_field(self, surface, center, remaining, busy=False):
        """Behind the items and the bird. `busy`: pull lines are on screen, so the waves step back."""
        presence, size = self.envelope()
        if presence <= 0:
            return
        cx, cy = center
        radius = self.radius
        dim = self.blink_dim(remaining)

        aura = self.aura()
        aura.set_alpha(int(255 * presence * (0.55 if dim else 1.0)))
        surface.blit(aura, (round(cx) - radius - 1, round(cy) - radius - 1))

        big, small, spark = self.dots()
        reach = radius * size
        alpha = int(255 * presence * (0.35 if dim else 1.0))
        big.set_alpha(alpha)
        small.set_alpha(alpha)
        turn = self.age * 0.55
        for i in range(BEADS):
            a = turn + i * 2 * math.pi / BEADS
            image = big if i % 3 == 0 else small
            surface.blit(image, (round(cx + reach * math.cos(a)) - image.get_width() // 2,
                                 round(cy + reach * math.sin(a)) - image.get_height() // 2))

        for j in range(WAVES):                                     # "((  ))" closing in: this is a pull
            u = (self.age * 1.1 + j / float(WAVES)) % 1.0
            frac = (WAVE_FAR - (WAVE_FAR - WAVE_NEAR) * u) * size
            step = int((WAVE_FAR - frac) / (WAVE_FAR - WAVE_NEAR) * WAVE_STEPS)
            if step >= WAVE_STEPS:
                continue
            fade = math.sin(math.pi * min(0.97, max(0.03, u))) ** 0.7
            for side in (1, -1):
                image, (ox, oy) = self.wave(max(0, step), side)
                image.set_alpha(int((120 if busy else 215) * fade * presence))
                surface.blit(image, (round(cx) + ox, round(cy) + oy))

        spark.set_alpha(int(230 * presence))
        for i in range(4):
            u = (self.age * 0.75 + i / 4.0) % 1.0
            r = 20 + (reach - 20) * (1.0 - u) ** 1.4
            a = i * 2.39 + u * 2.6
            surface.blit(spark, (round(cx + r * math.cos(a)) - 2, round(cy + r * math.sin(a)) - 2))

    def draw_links(self, surface, center, targets):
        """`targets`: (x, y, strength 0..1) for every item the magnet is pulling in this frame."""
        if not self.on or not targets:
            return
        cx, cy = center
        big, small, spark = self.dots()
        for x, y, strength in targets:
            dx, dy = cx - x, cy - y
            dist = math.hypot(dx, dy)
            if dist < 4:
                continue
            ux, uy = dx / dist, dy / dist
            bow = min(24.0, dist * 0.24)
            lead, stop = min(24.0, dist * 0.35), min(17.0, dist * 0.25)
            u0, u1 = lead / dist, 1.0 - stop / dist                # from the item's ring to just short of the bird

            def on_line(u, side):
                off = math.sin(math.pi * u) * bow * side
                return (x + dx * u - uy * off, y + dy * u + ux * off)

            for side in (-1, 1):                                   # two field lines, with light running item -> bird
                points = [on_line(u0 + (u1 - u0) * i / 9.0, side) for i in range(10)]
                pygame.draw.lines(surface, EDGE, False, points, 4)
                pygame.draw.lines(surface, PINK, False, points, 2)
                for i in range(3):
                    u = (self.age * 1.5 + i / 3.0 + (0.16 if side > 0 else 0.0)) % 1.0
                    image = big if u < 0.5 else small
                    image.set_alpha(255)
                    px, py = on_line(u0 + (u1 - u0) * u, side)
                    surface.blit(image, (round(px) - image.get_width() // 2, round(py) - image.get_height() // 2))
            arrow = self.chevron(math.atan2(dy, dx))
            for i in range(3):
                u = (self.age * 1.9 + i / 3.0) % 1.0
                if u * dist < 26 or (1.0 - u) * dist < 22:         # keep the item and the bird clear
                    continue
                arrow.set_alpha(int(255 * min(1.0, math.sin(math.pi * u) + 0.35)))
                surface.blit(arrow, (round(x + dx * u) - 9, round(y + dy * u) - 9))
            length = 8 + 12 * strength                             # speed lines on the far side of the item
            flicker = (self.age * 9.0) % 1.0
            for offset, extra in ((-9, 0.0), (0, 7.0), (9, 0.0)):
                start = 27 + 3 * flicker
                ax, ay = x - ux * start - uy * offset, y - uy * start + ux * offset
                bx, by = ax - ux * (length + extra), ay - uy * (length + extra)
                pygame.draw.line(surface, EDGE, (ax, ay), (bx, by), 4)
                pygame.draw.line(surface, WHITE, (ax, ay), (bx, by), 2)
            k = (self.age * 2.6) % 1.0                             # a ring tightening on the item
            ring = int(round(29 - 6 * k))
            pos = (int(round(x)), int(round(y)))
            pygame.draw.circle(surface, EDGE, pos, ring + 1, 1)
            pygame.draw.circle(surface, PINK if k < 0.6 else ROSE, pos, ring, 2)

    def draw_front(self, surface, center, remaining, lift=30):
        """Over the bird: switch-on flash, refill and catch rings, and the magnet badge."""
        if not self.visible:
            return
        cx, cy = int(round(center[0])), int(round(center[1]))
        if self.on and self.age < ON_TIME:
            k = _ease_out_cubic(self.age / ON_TIME)
            r = int(18 + (self.radius - 18) * k)
            thick = max(1, int(round(6 * (1.0 - k))))
            pygame.draw.circle(surface, EDGE, (cx, cy), r + 1, thick + 2)
            pygame.draw.circle(surface, WHITE, (cx, cy), r, thick)
        if self.pulse_t > 0:
            k = 1.0 - self.pulse_t / PULSE_TIME
            r = int(self.radius + (30 - self.radius) * _ease_out_cubic(k))
            pygame.draw.circle(surface, PINK, (cx, cy), r, max(1, int(round(4 * (1.0 - k)))))
        if self.absorb_t > 0:
            k = self.absorb_t / ABSORB_TIME                        # 1 -> 0: the ring closes on the bird
            r = int(14 + 26 * k)
            pygame.draw.circle(surface, PINK, (cx, cy), r + 2, 2)
            pygame.draw.circle(surface, WHITE, (cx, cy), r, max(1, int(round(3 * k))))

        presence, _size = self.envelope()
        if presence <= 0 or self.blink_dim(remaining):
            return
        image = self.badge()
        scale = _ease_out_back(min(1.0, self.age / ON_TIME)) if self.on else presence
        if scale <= 0.1:
            return
        if abs(scale - 1.0) > 0.02:
            image = pygame.transform.scale(image, (max(1, int(image.get_width() * scale)),
                                                   max(1, int(image.get_height() * scale))))
        above = cy - lift
        y = above if above - 12 > 0 else cy + lift                 # at the very top of the window: go below
        y += int(round(2 * math.sin(self.age * 4.5)))
        surface.blit(image, image.get_rect(center=(cx, y)))
        if self.on and int(self.age * 7) % 2 == 0:                 # a little arc jumping between the poles
            top = y - image.get_height() // 2 + 1
            pygame.draw.lines(surface, WHITE, False,
                              ((cx - 5, top + 2), (cx - 2, top - 2), (cx + 1, top + 3), (cx + 5, top)), 1)
