"""The confirmation dialog for buying an item, a bundle or crafting from fragments.

Flow: confirm -> (the Purchase Manager runs the validated transaction) -> done / failed.
A request id is created when the dialog opens and is sent with the purchase, so a double click can never pay
twice: the second attempt comes back as "duplicate" and nothing changes.
"""
import math

import pygame

from systems.common.util import format_amount
from systems.ui import shopfront
from systems.ui.style import backdrop, ornament, plate
from systems.ui.theme import CREAM, DARK, GOLD, ORANGE, RED, SAND, WHITE, darken, lighten

CELEBRATE_SECONDS = 1.2


class PurchaseDialog(object):
    def __init__(self, screen, entry):
        self.screen = screen
        self.shop = screen.shop
        self.entry = entry
        self.kind = entry.kind
        self.target = entry.target
        self.qty = 1
        self.request_id = self.shop.purchases.new_request_id()
        self.state = 'confirm'          # confirm | done | failed
        self.result = None
        self.message = ''
        self.since = screen.t           # when the current state began (for the pop and the shake)
        self.crafting = entry.kind == 'item' and entry.target.acquisition == 'fragment'

    # -- data ----------------------------------------------------------------------------------------------------
    def quote(self):
        p = self.shop.purchases
        return p.quote_item(self.target.id, self.qty) if self.kind == 'item' else p.quote_bundle(self.target.id)

    def title(self):
        if self.state == 'done':
            return 'CRAFTED!' if self.crafting else 'PURCHASED!'
        if self.state == 'failed':
            return 'NOT COMPLETED'
        return 'CRAFT' if self.crafting else 'BUY BUNDLE' if self.kind == 'bundle' else 'BUY ITEM'

    def confirm(self):
        if self.state != 'confirm':
            return
        p = self.shop.purchases
        if self.kind == 'item':
            res = p.buy_item(self.target.id, self.qty, self.request_id)
        else:
            res = p.buy_bundle(self.target.id, self.request_id)
        self.result = res
        self.message = res.message
        self.since = self.screen.t
        if res.ok:
            self.state = 'done'
            self.screen.after_purchase(self)
        else:
            self.state = 'failed'
            self.screen.gfx.play('deny')

    def adjust(self, delta):
        if self.kind != 'item' or self.state != 'confirm':
            return
        q = self.shop.purchases.quote_item(self.target.id, 1)
        top = max(1, q.max_qty)
        self.qty = max(1, min(top, self.qty + delta))
        self.request_id = self.shop.purchases.new_request_id()
        self.screen.gfx.play('click')

    # -- drawing -------------------------------------------------------------------------------------------------
    def draw(self, surface, mouse):
        s = self.screen
        gfx, cfg = s.gfx, self.shop.config
        W, H = s.usable(surface)
        q = self.quote()
        have = self.shop.currency.balances()
        price = q.price or {}
        age = s.t - self.since
        pw = min(W - 16, 356)
        inner = pw - 24
        name_lines, name_scale = shopfront.title_lines(gfx, self.target.name, inner, 2, 2)
        msg = self.message or (q.message if (self.state == 'confirm' and not q.ok) else '')
        msg_lines, msg_scale = (shopfront.title_lines(gfx, msg, inner, 2, 4) if msg else ([], 2))
        stack = self.kind == 'item' and self.target.stackable and self.state == 'confirm'
        lines = q.bundle_quote.lines if (self.kind == 'bundle' and q.bundle_quote) else ()
        savings = q.bundle_quote.savings_percent if lines else 0
        costs = [(cfg.currency(c), n, c) for c, n in price.items() if cfg.currency(c) is not None]
        table = self.state != 'done'
        other = (52 + 8 + len(name_lines) * (7 * name_scale + 4) + 26 + (56 if stack else 0) + len(lines) * 20
                 + (20 if savings else 0) + (30 + 22 * len(costs) if table else 26)
                 + len(msg_lines) * (7 * msg_scale + 4) + (4 if msg_lines else 0) + 52)
        art_h = max(56, min(104, H - 16 - other))
        r = pygame.Rect((W - pw) // 2, max(8, (H - other - art_h) // 2), pw, min(H - 16, other + art_h))
        if self.state == 'failed' and age < 0.35:                       # a short shake says "no"
            r.x += int(math.sin(age * 55) * 7 * (1.0 - age / 0.35))
        backdrop(surface, 205)
        plate(surface, r, SAND, DARK, 12)
        title = self.title()
        gfx.text(surface, title, r.centerx, r.y + 12, shopfront.fit_scale(gfx, title, inner, 3), WHITE, outline=DARK,
                 anchor='tc', gradient=((255, 226, 92), (244, 128, 36)))
        ornament(surface, r.centerx, r.y + 45, pw // 2 - 24)
        stage = pygame.Rect(r.x + 12, r.y + 52, inner, art_h)
        self._draw_art(surface, stage, age)
        y = stage.bottom + 8
        for line in name_lines:
            gfx.text(surface, line, r.centerx, y, name_scale, shopfront.INK, anchor='tc')
            y += 7 * name_scale + 4
        rar = cfg.rarity_by_id.get(self.target.rarity, {})
        label = rar.get('label', '')
        if label:
            width = gfx.width(label, 2) + 12
            shopfront.ribbon(gfx, surface, r.centerx - width // 2, y, label,
                             darken(tuple(rar.get('color', (150, 150, 150))), 0.18))
        y += 26
        if stack:
            minus = pygame.Rect(r.x + 12, y, 44, 32)
            plus = pygame.Rect(r.right - 56, y, 44, 32)
            gfx.button(surface, minus, '-', mouse, 'secondary', scale=2)
            gfx.button(surface, plus, '+', mouse, 'secondary', scale=2)
            gfx.text(surface, 'AMOUNT %d' % self.qty, r.centerx, minus.centery, 2, shopfront.INK, anchor='mc')
            s.hit(minus, lambda: self.adjust(-1), modal=True)
            s.hit(plus, lambda: self.adjust(1), modal=True)
            own = 'YOU HAVE %d OF %d' % (self.shop.inventory.qty(self.target.id), self.target.max_stack)
            gfx.text(surface, own, r.centerx, y + 38, shopfront.fit_scale(gfx, own, inner), shopfront.MUTED, anchor='tc')
            y += 56
        for item, qty, owned, ip in lines:
            right = r.right - 14
            if owned:
                used = gfx.width('OWNED', 2)
                gfx.text(surface, 'OWNED', right, y, 2, (56, 126, 52), anchor='tr')
            else:
                used = gfx.price_line(surface, right, y + 7, ip, cfg, None, 2, 'r')
            name = item.name + (' X%d' % qty if qty > 1 else '')
            room = inner - used - 14
            scale = shopfront.fit_scale(gfx, name, room)
            gfx.text(surface, gfx.fit(name, room, scale), r.x + 14, y + 7, scale,
                     shopfront.MUTED if owned else shopfront.INK, anchor='ml')
            y += 20
        if savings:
            gfx.text(surface, 'YOU SAVE %d%%' % savings, r.centerx, y + 2, 2, (56, 126, 52), anchor='tc')
            y += 20
        if table:
            box = pygame.Rect(r.x + 12, y + 2, inner, 24 + 22 * len(costs))
            pygame.draw.rect(surface, CREAM, box, border_radius=8)
            pygame.draw.rect(surface, darken(SAND, 0.2), box, 2, border_radius=8)
            columns = [box.x + box.w // 6, box.centerx, box.right - box.w // 6]
            for x, head in zip(columns, ('COST', 'HAVE', 'AFTER')):
                gfx.text(surface, head, x, box.y + 6, 2, shopfront.MUTED, anchor='tc')
            y = box.y + 34
            for cur, amount, cid in costs:
                owned = have.get(cid, 0)
                ok = owned >= amount
                after = format_amount(max(0, owned - amount)) if ok else 'NEED %s' % format_amount(amount - owned)
                for x, text, color, icon in ((columns[0], format_amount(amount), shopfront.INK if ok else RED,
                                              gfx.currency_icon(cur)),
                                             (columns[1], format_amount(owned), shopfront.INK, None),
                                             (columns[2], after, shopfront.INK if ok else RED, None)):
                    extra = icon.get_width() + 3 if icon is not None else 0
                    scale = shopfront.fit_scale(gfx, text, box.w // 3 - 6 - extra)
                    left = x - (gfx.width(text, scale) + extra) // 2
                    if icon is not None:
                        surface.blit(icon, (left, y - icon.get_height() // 2))
                    gfx.text(surface, text, left + extra, y, scale, color, anchor='ml')
                y += 22
            y = box.bottom + 4
        else:
            added = 'ADDED TO YOUR INVENTORY'
            gfx.text(surface, added, r.centerx, y + 4, shopfront.fit_scale(gfx, added, inner), (56, 126, 52), anchor='tc')
            y += 26
        for line in msg_lines:
            gfx.text(surface, line, r.centerx, y + 2, msg_scale, (56, 126, 52) if self.state == 'done' else RED, anchor='tc')
            y += 7 * msg_scale + 4
        by = r.bottom - 48
        half = (pw - 32) // 2
        left = pygame.Rect(r.x + 12, by, half, 36)
        right = pygame.Rect(left.right + 8, by, pw - 32 - half, 36)
        full = pygame.Rect(r.x + 12, by, inner, 36)
        if self.state == 'confirm':
            gfx.button(surface, left, 'CRAFT' if self.crafting else 'BUY', mouse, 'primary', enabled=q.ok, scale=2)
            s.hit(left, self.confirm_or_deny(q), modal=True)
            gfx.button(surface, right, 'CANCEL', mouse, 'secondary', scale=2)
            s.hit(right, s.close_modal, modal=True)
        else:
            ok = full
            equip_item = self.target if (self.state == 'done' and self.kind == 'item' and self.target.equippable
                                         and not self.shop.equipment.is_equipped(self.target.id)) else None
            if equip_item is not None:
                label = 'EQUIP NOW'
                gfx.button(surface, left, label, mouse, 'good', scale=shopfront.fit_scale(gfx, label, left.w - 12))
                s.hit(left, lambda: (s.equip_toggle(equip_item.id), s.close_modal()), modal=True)
                ok = right
            gfx.button(surface, ok, 'OK', mouse, 'primary', scale=2)
            s.hit(ok, s.close_modal, modal=True)
        if self.state == 'done' and age < CELEBRATE_SECONDS:
            self._draw_burst(surface, stage.center, age)

    def _draw_art(self, surface, stage, age):
        """The item on its rarity stage; it pops once when it becomes yours."""
        s, cfg = self.screen, self.shop.config
        color = cfg.rarity_color(self.target.rarity)
        surface.blit(shopfront.stage(stage.size, color, max(3, cfg.rarity_tier(self.target.rarity)), 8), stage)
        pygame.draw.rect(surface, color, stage, 2, border_radius=8)
        pop = 1.0
        if self.state == 'done' and age < 0.4:
            pop = 1.0 + 0.35 * math.sin(math.pi * age / 0.4)
        if self.kind == 'item':
            images = [s.icons.icon(self.target, 2)]
        else:
            found = [self.shop.items.get(i) for i in self.target.item_ids]
            images = [pygame.transform.scale(s.icons.icon(it), (56, 56)) for it in found if it is not None][:3]
        x = stage.centerx - 46 * (len(images) - 1) // 2 * 1
        for image in images:
            if pop != 1.0:
                image = pygame.transform.scale(image, (int(image.get_width() * pop), int(image.get_height() * pop)))
            if image.get_height() > stage.h - 4:
                side = stage.h - 4
                image = pygame.transform.scale(image, (side, side))
            surface.blit(image, image.get_rect(center=(x, stage.centery)))
            x += 46

    def _draw_burst(self, surface, origin, age):
        """One burst of confetti from the art. Positions follow from the age alone, so nothing is stored."""
        color = self.shop.config.rarity_color(self.target.rarity)
        colors = (GOLD, lighten(color, 0.25), WHITE, ORANGE)
        for i in range(44):
            angle = i * 2.39996                      # golden angle: an even spread without randomness
            speed = 70 + (i * 53) % 150
            x = origin[0] + math.cos(angle) * speed * age
            y = origin[1] + math.sin(angle) * speed * age - 40 * age + 190 * age * age
            size = 3 + i % 3 * 2
            if age > CELEBRATE_SECONDS * 0.7:
                size = max(1, int(size * (CELEBRATE_SECONDS - age) / (CELEBRATE_SECONDS * 0.3)))
            flip = max(1, int(size * abs(math.cos(age * 9 + i))))        # tumbling paper
            surface.fill(colors[i % len(colors)], (int(x), int(y), size, flip + 1))

    def confirm_or_deny(self, q):
        def run():
            if q.ok:
                self.confirm()
            else:
                self.screen.toasts.add(q.message or 'CANNOT BUY THIS', 'bad')
                self.screen.gfx.play('deny')
        return run
