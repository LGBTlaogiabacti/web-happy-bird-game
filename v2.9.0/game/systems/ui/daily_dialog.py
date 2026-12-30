"""The Daily Reward window: a 7-day cycle (data/rewards/daily_rewards.json), one claim per day."""
import math

import pygame

from systems.common.util import short_amount
from systems.ui import shopfront
from systems.ui.style import backdrop, ornament, plate
from systems.ui.theme import CREAM, DARK, GOLD, GREEN, ORANGE, PLUM, RED, SAND, WHITE, lighten


class DailyDialog(object):
    def __init__(self, screen):
        self.screen = screen
        self.shop = screen.shop
        self.age = 0.0
        self.last_result = None
        self.message = ''

    def claim(self):
        s = self.screen
        res = self.shop.daily.claim()
        self.last_result = res
        if res.ok:
            parts = ['%s %s' % (short_amount(a), (self.shop.config.currency(c) or {}).get('short', c))
                     for c, a in res.credited.items()]
            parts += [self.shop.items.get(i).name.upper() for i, _q in res.granted if self.shop.items.get(i)]
            self.message = 'YOU GOT: ' + ', '.join(parts) if parts else 'REWARD CLAIMED'
            s.gfx.play('jackpot' if getattr(res, 'day', 0) == self.shop.daily.length() else 'reward')
            s.toasts.add('DAILY REWARD CLAIMED', 'good')
        else:
            self.message = res.message
            s.gfx.play('deny')

    def _grants(self, grants, cfg):
        """[(icon, label)] of one day's reward."""
        gfx = self.screen.gfx
        lines = []
        for g in grants:
            if g['type'] == 'currency':
                cur = cfg.currency(g['id'])
                if cur:
                    lines.append((gfx.currency_icon(cur), '%s' % short_amount(g['amount'])))
            else:
                item = self.shop.items.get(g['id'])
                if item:
                    icon = pygame.transform.scale(self.screen.icons.icon(item), (28, 28))
                    lines.append((icon, 'X%d' % g['qty'] if g['qty'] > 1 else ''))
        return lines[:3]

    def _draw_tile(self, surface, tile, row, can, cfg):
        gfx = self.screen.gfx
        state = row['state']
        today = state == 'today' and can
        last = row['day'] == self.shop.daily.length()
        if today:                                    # the one to take now breathes gold
            grow = 4 + int((1 + math.sin(self.age * 5)) * 1.6)
            pygame.draw.rect(surface, ORANGE, tile.inflate(grow, grow), border_radius=10)
        fill = {'claimed': (196, 214, 160), 'today': lighten(GOLD, 0.45), 'upcoming': CREAM}[state]
        if last and state == 'upcoming':
            fill = (232, 214, 248)
        pygame.draw.rect(surface, DARK, tile, border_radius=8)
        pygame.draw.rect(surface, fill, tile.inflate(-4, -4), border_radius=6)
        head = pygame.Rect(tile.x + 2, tile.y + 2, tile.w - 4, 22)
        pygame.draw.rect(surface, ORANGE if today else PLUM if last else (128, 104, 122), head,
                         border_top_left_radius=6, border_top_right_radius=6)
        label = 'DAY %d' % row['day']
        gfx.text(surface, label, head.centerx, head.centery, shopfront.fit_scale(gfx, label, tile.w - 6), WHITE,
                 shadow=(0, 0, 0, 80), anchor='mc')
        lines = self._grants(row['grants'], cfg)
        step = (tile.h - 26) // max(1, len(lines))
        y = head.bottom + step // 2
        for icon, text in lines:
            scale = shopfront.fit_scale(gfx, text, tile.w - icon.get_width() - 8) if text else 2
            w = icon.get_width() + (3 + gfx.width(text, scale) if text else 0)
            x = tile.centerx - w // 2
            surface.blit(icon, (x, y - icon.get_height() // 2))
            if text:
                gfx.text(surface, text, x + icon.get_width() + 3, y, scale, shopfront.INK, anchor='ml')
            y += step
        if state == 'claimed':
            center = (tile.right - 9, tile.bottom - 9)
            pygame.draw.circle(surface, DARK, center, 12)
            pygame.draw.circle(surface, GREEN, center, 10)
            check = shopfront.glyph('check', WHITE)
            surface.blit(check, check.get_rect(center=center))

    def draw(self, surface, mouse, dt):
        s = self.screen
        gfx, cfg = s.gfx, self.shop.config
        self.age += dt
        W, H = s.usable(surface)
        rows = self.shop.daily.preview()
        pw = min(W - 16, 372)
        groups = [g for g in (rows[:4], rows[4:]) if g]
        gap = 6
        th = max(70, min(92, (H - 16 - 156) // max(1, len(groups))))
        ph = min(H - 16, 156 + len(groups) * (th + gap))
        r = pygame.Rect((W - pw) // 2, (H - ph) // 2, pw, ph)
        backdrop(surface, 205)
        plate(surface, r, SAND, DARK, 12)
        head = 'DAILY REWARD'
        gfx.text(surface, head, r.centerx, r.y + 12, shopfront.fit_scale(gfx, head, pw - 24, 3), WHITE, outline=DARK,
                 anchor='tc', gradient=((255, 226, 92), (244, 128, 36)))
        ornament(surface, r.centerx, r.y + 45, pw // 2 - 24)
        if not rows:
            gfx.text(surface, 'NO REWARDS RIGHT NOW', r.centerx, r.centery, 2, shopfront.INK, anchor='mc')
        can = self.shop.daily.can_claim()
        top = r.y + 56
        inner_w = r.w - 24
        for row_index, group in enumerate(groups):
            tw = (inner_w - gap * (len(group) - 1)) // len(group)
            for i, row in enumerate(group):
                tile = pygame.Rect(r.x + 12 + i * (tw + gap), top + row_index * (th + gap), tw, th)
                self._draw_tile(surface, tile, row, can, cfg)
        y = top + len(groups) * (th + gap) + 4
        message, color = self.message, (56, 126, 52) if (self.last_result and self.last_result.ok) else RED
        if not message and not can:
            message, color = 'NEXT REWARD IN ' + self.shop.rotation.countdown_text('daily'), shopfront.INK
        if message:
            lines, scale = shopfront.title_lines(gfx, message, r.w - 24, 2, 2)
            for line in lines:
                gfx.text(surface, line, r.centerx, y, scale, color, anchor='tc')
                y += 7 * scale + 4
        half = (r.w - 32) // 2
        btn = pygame.Rect(r.x + 12, r.bottom - 48, half, 36)
        label = 'CLAIM' if can else 'CLAIMED'
        gfx.button(surface, btn, label, mouse, 'primary' if can else 'secondary', enabled=can, scale=2)
        s.hit(btn, self.claim if can else (lambda: s.toasts.add('COME BACK TOMORROW', 'info')), modal=True)
        close = pygame.Rect(btn.right + 8, btn.y, r.w - 32 - half, 36)
        gfx.button(surface, close, 'CLOSE', mouse, 'secondary', scale=2)
        s.hit(close, s.close_modal, modal=True)
