"""The Daily Reward window: a 7-day cycle (data/rewards/daily_rewards.json), one claim per day."""
import pygame

from systems.common.util import short_amount
from systems.ui.style import backdrop, ornament
from systems.ui.theme import CREAM, DARK, GOLD, GREEN, GREEN_LIGHT, GREY, ORANGE, PLUM, RED, SAND, WHITE, lighten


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

    def _grant_chips(self, surface, tile, grants, cfg):
        gfx = self.screen.gfx
        lines = []
        for g in grants:
            if g['type'] == 'currency':
                cur = cfg.currency(g['id'])
                if cur:
                    lines.append(('cur', cur, '%s' % short_amount(g['amount'])))
            else:
                item = self.shop.items.get(g['id'])
                if item:
                    lines.append(('item', item, 'X%d' % g['qty'] if g['qty'] > 1 else ''))
        y = tile.y + 22
        step = min(18, max(12, (tile.h - 34) // max(1, len(lines))))
        for kind, obj, label in lines[:3]:
            if kind == 'cur':
                icon = gfx.currency_icon(obj)
            else:
                icon = pygame.transform.scale(self.screen.icons.icon(obj), (20, 20))
            w = icon.get_width() + 3 + gfx.width(label, 1)
            x = tile.centerx - w // 2
            surface.blit(icon, (x, y))
            if label:
                gfx.text(surface, label, x + icon.get_width() + 3, y + icon.get_height() // 2, 1, DARK, anchor='ml')
            y += max(step, icon.get_height() + 1)

    def draw(self, surface, mouse, dt):
        s = self.screen
        gfx, cfg = s.gfx, self.shop.config
        self.age += dt
        W, H = surface.get_size()
        rows = self.shop.daily.preview()
        pw = min(W - 16, 360)
        ph = min(H - 16, 296)
        r = pygame.Rect((W - pw) // 2, (H - ph) // 2, pw, ph)
        backdrop(surface, 200)
        gfx.shadowed_panel(surface, r)
        gfx.text(surface, 'DAILY REWARD', r.centerx, r.y + 10, 2, WHITE, outline=DARK, anchor='tc',
                 gradient=((255, 226, 92), (244, 128, 36)))
        ornament(surface, r.centerx, r.y + 36, pw // 2 - 24)
        if not rows:
            gfx.text(surface, 'NO REWARDS RIGHT NOW', r.centerx, r.centery, 1, DARK, anchor='mc')
        can = self.shop.daily.can_claim()
        top = r.y + 46
        inner_w = r.w - 24
        gap = 6
        first = rows[:4]
        second = rows[4:]
        th = 74
        for row_index, group in enumerate((first, second)):
            if not group:
                continue
            tw = (inner_w - gap * (len(group) - 1)) // len(group)
            for i, row in enumerate(group):
                tile = pygame.Rect(r.x + 12 + i * (tw + gap), top + row_index * (th + gap), tw, th)
                state = row['state']
                fill = {'claimed': (196, 214, 160), 'today': lighten(GOLD, 0.45), 'upcoming': CREAM}[state]
                border = ORANGE if state == 'today' and can else DARK
                if state == 'today' and can:
                    pulse = 2 + int((1 + __import__('math').sin(self.age * 5)) * 1.2)
                    pygame.draw.rect(surface, ORANGE, tile.inflate(pulse, pulse), border_radius=7)
                pygame.draw.rect(surface, DARK, tile, border_radius=6)
                pygame.draw.rect(surface, fill, tile.inflate(-4, -4), border_radius=5)
                gfx.text(surface, 'DAY %d' % row['day'], tile.centerx, tile.y + 8, 1, DARK, anchor='tc')
                self._grant_chips(surface, tile, row['grants'], cfg)
                if state == 'claimed':
                    pygame.draw.line(surface, GREEN, (tile.right - 18, tile.bottom - 11), (tile.right - 14, tile.bottom - 7), 3)
                    pygame.draw.line(surface, GREEN, (tile.right - 14, tile.bottom - 7), (tile.right - 7, tile.bottom - 16), 3)
        y = top + 2 * th + gap + 8
        if self.message:
            for line in gfx.wrap(self.message, r.w - 24, 1, 2):
                gfx.text(surface, line, r.centerx, y, 1, GREEN if (self.last_result and self.last_result.ok) else RED, anchor='tc')
                y += 12
        elif not can:
            gfx.text(surface, 'NEXT REWARD IN ' + self.shop.rotation.countdown_text('daily'), r.centerx, y, 1, DARK, anchor='tc')
        btn = pygame.Rect(r.x + 12, r.bottom - 38, (r.w - 36) // 2, 28)
        gfx.button(surface, btn, 'CLAIM' if can else 'CLAIMED', mouse, 'primary' if can else 'secondary', enabled=can)
        s.hit(btn, self.claim if can else (lambda: s.toasts.add('COME BACK TOMORROW', 'info')), modal=True)
        close = pygame.Rect(r.centerx + 6, r.bottom - 38, (r.w - 36) // 2, 28)
        gfx.button(surface, close, 'CLOSE', mouse, 'secondary')
        s.hit(close, s.close_modal, modal=True)
