"""The confirmation dialog for buying an item, a bundle or crafting from fragments.

Flow: confirm -> (the Purchase Manager runs the validated transaction) -> done / failed.
A request id is created when the dialog opens and is sent with the purchase, so a double click can never pay
twice: the second attempt comes back as "duplicate" and nothing changes.
"""
import pygame

from systems.common.util import format_amount
from systems.ui.style import backdrop, ornament
from systems.ui.theme import CREAM, DARK, GOLD, GREEN, GREEN_LIGHT, ORANGE, PLUM, RED, SAND, WHITE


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
        W, H = surface.get_size()
        q = self.quote()
        have = self.shop.currency.balances()
        price = q.price or {}
        pw = min(W - 16, 330)
        rows = len(price) + (len(q.bundle_quote.lines) if (self.kind == 'bundle' and q.bundle_quote) else 0)
        ph = 150 + len(price) * 18 + (16 if self.kind == 'item' and self.target.stackable else 0) * 2
        if self.kind == 'bundle' and q.bundle_quote:
            ph += len(q.bundle_quote.lines) * 14 + 18
        ph += 14 * len(gfx.wrap(self.message or q.message, pw - 28, 1, 3)) if (self.message or (q.message and not q.ok)) else 0
        ph = min(ph, H - 16)
        r = pygame.Rect((W - pw) // 2, (H - ph) // 2, pw, ph)
        backdrop(surface, 200)
        gfx.shadowed_panel(surface, r)
        gfx.text(surface, self.title(), r.centerx, r.y + 10, 2, WHITE, outline=DARK, anchor='tc',
                 gradient=((255, 226, 92), (244, 128, 36)))
        ornament(surface, r.centerx, r.y + 36, pw // 2 - 24)
        y = r.y + 46
        # item row
        icon_item = self.target if self.kind == 'item' else None
        if icon_item is not None:
            surface.blit(s.icons.icon(icon_item), (r.x + 14, y))
        else:
            for i, it in enumerate([self.shop.items.get(i) for i in self.target.item_ids][:3]):
                if it is None:
                    continue
                small = pygame.transform.scale(s.icons.icon(it), (28, 28))
                surface.blit(small, (r.x + 14 + i * 18, y + 6))
        tx = r.x + 62 + (24 if self.kind == 'bundle' else 0)
        gfx.text(surface, gfx.fit(self.target.name, r.right - tx - 12, 1), tx, y + 6, 1, DARK)
        rar = cfg.rarity_by_id.get(self.target.rarity, {})
        gfx.pill(surface, tx, y + 20, rar.get('label', ''), tuple(rar.get('color', (150, 150, 150))), WHITE, 1, 3)
        y += 46
        if self.kind == 'item' and self.target.stackable and self.state == 'confirm':
            gfx.text(surface, 'AMOUNT', r.x + 14, y + 8, 1, DARK, anchor='ml')
            minus = pygame.Rect(r.right - 118, y, 24, 18)
            plus = pygame.Rect(r.right - 38, y, 24, 18)
            gfx.button(surface, minus, '-', mouse, 'secondary')
            gfx.button(surface, plus, '+', mouse, 'secondary')
            gfx.text(surface, str(self.qty), (minus.right + plus.left) // 2, y + 9, 1, DARK, anchor='mc')
            s.hit(minus, lambda: self.adjust(-1), modal=True)
            s.hit(plus, lambda: self.adjust(1), modal=True)
            y += 24
            own = self.shop.inventory.qty(self.target.id)
            gfx.text(surface, 'YOU HAVE %d OF %d' % (own, self.target.max_stack), r.x + 14, y, 1, (120, 100, 110))
            y += 14
        if self.kind == 'bundle' and q.bundle_quote:
            bq = q.bundle_quote
            for item, qty, owned, ip in bq.lines:
                label = gfx.fit(item.name + (' X%d' % qty if qty > 1 else ''), r.w - 130)
                gfx.text(surface, label, r.x + 14, y, 1, (120, 100, 110) if owned else DARK)
                if owned:
                    gfx.text(surface, 'OWNED', r.right - 14, y, 1, GREEN, anchor='tr')
                else:
                    gfx.price_line(surface, r.right - 14, y + 4, ip, cfg, None, 1, 'r')
                y += 14
            if bq.savings_percent:
                y += 2
                gfx.text(surface, 'YOU SAVE %d%%' % bq.savings_percent, r.x + 14, y, 1, GREEN)
                y += 14
            y += 4
        # cost table
        if self.state == 'confirm' or self.state == 'failed':
            gfx.text(surface, 'COST', r.x + 14, y, 1, (120, 100, 110))
            gfx.text(surface, 'YOU HAVE', r.centerx + 10, y, 1, (120, 100, 110))
            gfx.text(surface, 'AFTER', r.right - 14, y, 1, (120, 100, 110), anchor='tr')
            y += 12
            for cid, amount in price.items():
                cur = cfg.currency(cid)
                if cur is None:
                    continue
                owned = have.get(cid, 0)
                ok = owned >= amount
                surface.blit(gfx.currency_icon(cur), (r.x + 14, y - 2))
                gfx.text(surface, format_amount(amount), r.x + 36, y + 2, 1, DARK if ok else RED)
                gfx.text(surface, format_amount(owned), r.centerx + 10, y + 2, 1, DARK)
                gfx.text(surface, format_amount(max(0, owned - amount)) if ok else 'NEED %s' % format_amount(amount - owned),
                         r.right - 14, y + 2, 1, DARK if ok else RED, anchor='tr')
                y += 18
        else:
            gfx.text(surface, 'ADDED TO YOUR INVENTORY', r.centerx, y + 4, 1, GREEN, anchor='tc')
            y += 18
        msg = self.message or (q.message if (self.state == 'confirm' and not q.ok) else '')
        if msg:
            color = GREEN if self.state == 'done' else RED
            for line in gfx.wrap(msg, r.w - 28, 1, 3):
                gfx.text(surface, line, r.centerx, y + 4, 1, color, anchor='tc')
                y += 12
        # buttons
        by = r.bottom - 36
        if self.state == 'confirm':
            label = 'CRAFT' if self.crafting else 'BUY'
            gfx.button(surface, (r.x + 14, by, (r.w - 36) // 2, 26), label, mouse, 'primary', enabled=q.ok, scale=1)
            s.hit((r.x + 14, by, (r.w - 36) // 2, 26), self.confirm_or_deny(q), modal=True)
            cancel = pygame.Rect(r.centerx + 4, by, (r.w - 36) // 2, 26)
            gfx.button(surface, cancel, 'CANCEL', mouse, 'secondary')
            s.hit(cancel, s.close_modal, modal=True)
        else:
            ok = pygame.Rect(r.x + 14, by, r.w - 28, 26)
            equip_item = self.target if (self.state == 'done' and self.kind == 'item' and self.target.equippable
                                         and not self.shop.equipment.is_equipped(self.target.id)) else None
            if equip_item is not None:
                half = (r.w - 36) // 2
                gfx.button(surface, (r.x + 14, by, half, 26), 'EQUIP NOW', mouse, 'good')
                s.hit((r.x + 14, by, half, 26), lambda: (s.equip_toggle(equip_item.id), s.close_modal()), modal=True)
                ok = pygame.Rect(r.centerx + 4, by, half, 26)
            gfx.button(surface, ok, 'OK', mouse, 'primary')
            s.hit(ok, s.close_modal, modal=True)

    def confirm_or_deny(self, q):
        def run():
            if q.ok:
                self.confirm()
            else:
                self.screen.toasts.add(q.message or 'CANNOT BUY THIS', 'bad')
                self.screen.gfx.play('deny')
        return run
