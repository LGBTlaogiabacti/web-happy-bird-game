"""The Shop screen: categories, search, filters, sorting, item cards, detail panel with live preview, purchases."""
import pygame

from systems.ui.browser import BrowserScreen, DetailView
from systems.ui.item_card import CardView
from systems.ui.purchase_dialog import PurchaseDialog
from systems.ui.theme import DARK, GREEN, GREY, ORANGE, PLUM, RED, WHITE

SORTS = (('default', 'DEFAULT'), ('price_asc', 'PRICE+'), ('price_desc', 'PRICE-'), ('rarity_desc', 'RARITY'),
         ('name', 'A-Z'), ('newest', 'NEWEST'))
STATUS_TEXT = {'owned': ('OWNED', GREEN), 'locked': ('LOCKED', RED), 'unavailable': ('NOT ON SALE', RED),
               'earn_only': ('EARNED ONLY', PLUM), 'mystery': ('SECRET', (120, 80, 160)),
               'complete': ('COMPLETE', GREEN), 'maxed': ('MAX OWNED', GREEN)}


class ShopScreen(BrowserScreen):
    TITLE = 'SHOP'
    SWITCH_LABEL = 'BAG'

    def __init__(self, ctx):
        BrowserScreen.__init__(self, ctx)
        self.sort_i = 0
        self.band_i = 0
        self.hide_owned = False
        self.affordable = False
        self._new_rev = -1
        self._new_flags = {}
        self.search_rect = None

    # -- data ------------------------------------------------------------------------------------------------
    def categories(self):
        return self.shop.catalog.categories()

    def revision(self):
        return self.shop.catalog.revision

    def filter_state(self):
        return (self.sort_i, self.band_i, self.hide_owned, self.affordable)

    def entries(self):
        bands = self.shop.config.price_bands
        band = bands[self.band_i % len(bands)].get('id', 'any')
        return self.shop.catalog.entries(self.cat, self.search.text, self.rarity, band, SORTS[self.sort_i][0],
                                         self.hide_owned, self.affordable)

    def category_badge(self, cat_id):
        rev = self.shop.catalog.revision
        if rev != self._new_rev:
            self._new_rev = rev
            self._new_flags = {}
        if cat_id not in self._new_flags:
            self._new_flags[cat_id] = cat_id not in ('all', 'bundles') and self.shop.catalog.has_new(cat_id)
        return self._new_flags[cat_id]

    def on_open(self):
        self.shop.rotation.refresh()
        self.shop.catalog.invalidate()

    def on_select(self, entry):
        if self.shop.catalog.mark_seen(entry):
            self.shop.store.commit(durable=False)

    def entry_key(self, entry):
        return (entry.kind, entry.id)

    def empty_message(self):
        if self.cat == 'secret':
            left, total = self.shop.catalog.secrets_remaining()
            return 'NO SECRETS FOUND YET. %d OF %d STILL HIDDEN. EXPLORE THE GAME TO FIND THEM' % (left, total)
        if self.cat == 'event':
            return 'NO EVENT ITEMS RIGHT NOW. CHECK BACK DURING A SEASONAL EVENT'
        if self.search.text or self.rarity != 'any' or self.hide_owned or self.affordable or self.band_i:
            return 'NO ITEMS MATCH YOUR FILTERS'
        return 'NOTHING IN THIS CATEGORY YET'

    # -- cards -----------------------------------------------------------------------------------------------
    def card_view(self, e):
        cv = CardView(self.entry_key(e), e.name, e.rarity)
        cv.mystery = e.mystery
        cv.tags = list(e.tags)
        cv.qty = e.qty if e.kind == 'item' and e.target.stackable else 0
        cv.equipped = e.equipped or e.armed
        cv.is_new = e.is_new and not e.owned
        cv.have = self.shop.currency.balances()
        if e.kind == 'bundle':
            cv.bundle_items = [self.shop.items.get(i) for i in e.target.item_ids if self.shop.items.get(i)]
        else:
            cv.item = e.target
        if e.status in STATUS_TEXT and not (e.status == 'owned' and e.target.stackable):
            cv.status, cv.status_color = STATUS_TEXT[e.status]
        if e.status == 'locked' and e.rotation == ():
            cv.status, cv.status_color = STATUS_TEXT['locked']
        if not cv.status:
            cv.price = e.price
        cv.dim = e.status in ('locked', 'unavailable', 'earn_only', 'mystery')
        return cv

    # -- detail ----------------------------------------------------------------------------------------------
    def detail_view(self, e):
        cfg = self.shop.config
        dv = DetailView(e.name, e.rarity)
        dv.mystery = e.mystery
        dv.tags = list(e.tags)
        dv.have = self.shop.currency.balances()
        t = e.target
        dv.availability = e.availability_text
        dv.availability_ok = e.available
        dv.conditions = [(r.text, r.met) for r in e.lock_lines] if (e.locked and not e.mystery) else []   # secrets: hint only
        if e.kind == 'item':
            dv.kind_label = cfg.item_categories.get(t.category, {}).get('label', '')
            dv.description = t.description
            dv.hint = t.hint
            if t.effect:
                from systems.items.item_effects import describe_effect
                dv.effect = describe_effect(t.effect)
            dv.extra_ids = (t.id,) if t.is_cosmetic else ()
            dv.demo = t if t.is_gameplay else None
            if e.progress and e.status not in ('owned',):
                names = [cfg.currency(c)['short'] for c in t.price if cfg.currency(c) and cfg.currency(c).get('kind') == 'fragment']
                dv.progress = ((names[0] + ' FRAGMENTS') if names else 'FRAGMENTS', e.progress[0], e.progress[1])
            if e.owned and t.stackable:
                dv.facts.append(('YOU HAVE', '%d OF %d' % (e.qty, t.max_stack)))
            elif e.owned:
                dv.facts.append(('STATUS', 'WORN' if e.equipped else 'OWNED'))
            if e.mystery:
                dv.price = None
            elif not e.owned or t.stackable:
                dv.price, dv.base_price, dv.discount = e.price, e.base_price, e.discount
            dv.icon_item = t
        else:
            dv.kind_label = 'BUNDLE'
            dv.description = t.description
            q = self.shop.purchases.quote_bundle(t.id)
            bq = q.bundle_quote
            if bq is not None:
                dv.includes = [(item, qty, owned, ip) for item, qty, owned, ip in bq.lines]
                if bq.savings_percent:
                    dv.savings = 'YOU SAVE %d%%' % bq.savings_percent
                if bq.owned_count and not bq.complete:
                    dv.facts.append(('ALREADY OWNED', '%d ITEMS NOT CHARGED' % bq.owned_count))
            dv.extra_ids = tuple(i for i in t.item_ids if self.shop.items.get(i) and self.shop.items.get(i).is_cosmetic)
            dv.price = None if e.owned or e.mystery else e.price
            dv.base_price = e.base_price
            dv.have = self.shop.currency.balances()
        dv.buttons = self.buttons_for(e)
        return dv

    def buttons_for(self, e):
        out = []
        t = e.target
        crafting = e.kind == 'item' and t.acquisition == 'fragment'
        buy_label = 'CRAFT' if crafting else 'BUY BUNDLE' if e.kind == 'bundle' else ('BUY MORE' if e.owned else 'BUY')
        if e.kind == 'item' and e.owned and t.equippable:
            worn = e.equipped
            out.append(('UNEQUIP' if worn else 'EQUIP', 'secondary' if worn else 'good', True, lambda: self.equip_toggle(t.id)))
        elif e.kind == 'item' and e.owned and not t.stackable:
            out.append(('OWNED', 'secondary', False, lambda: None))
        if e.status in ('buy', 'poor') or (e.kind == 'item' and t.stackable and e.status == 'buy'):
            enabled = True
            out.insert(0, (buy_label, 'primary' if e.status == 'buy' else 'secondary', enabled, lambda: self.try_buy(e)))
        elif e.status == 'maxed':
            out.insert(0, ('MAX OWNED', 'secondary', False, lambda: None))
        elif e.status in ('locked', 'unavailable', 'earn_only', 'mystery', 'complete') and not (e.owned and t.equippable if e.kind == 'item' else False):
            label = {'locked': 'LOCKED', 'unavailable': 'NOT ON SALE', 'earn_only': 'EARNED ONLY', 'mystery': '???',
                     'complete': 'COMPLETE'}[e.status]
            out.insert(0, (label, 'secondary', False, lambda: self.toasts.add(e.availability_text or label, 'bad')))
        cosmetic_ids = [i for i in (self._pin_ids(e)) if self.shop.items.get(i)]
        if cosmetic_ids and not e.mystery:
            pinned = all(i in self.preview.pinned for i in cosmetic_ids)
            out.append(('UNPIN' if pinned else 'PIN', 'chip', True, lambda: self.toggle_pin(cosmetic_ids)))
            out.append(('CLEAR', 'chip', bool(self.preview.pinned), self.clear_pins))
        return out[:3] if len(out) > 3 else out

    def _pin_ids(self, e):
        if e.kind == 'item':
            return [e.id] if e.target.is_cosmetic else []
        return [i for i in e.target.item_ids if self.shop.items.get(i) and self.shop.items.get(i).is_cosmetic]

    def toggle_pin(self, ids):
        if all(i in self.preview.pinned for i in ids):
            for i in ids:
                self.preview.toggle_pin(i)
        else:
            for i in ids:
                if i not in self.preview.pinned:
                    self.preview.toggle_pin(i)
        self._detail_key = None
        self.gfx.play('click')

    def clear_pins(self):
        self.preview.clear()
        self._detail_key = None
        self.gfx.play('click')

    # -- buying ----------------------------------------------------------------------------------------------
    def try_buy(self, e):
        q = (self.shop.purchases.quote_item(e.id, 1) if e.kind == 'item' else self.shop.purchases.quote_bundle(e.id))
        if q.code in ('insufficient',):
            need = ', '.join('%d MORE %s' % (n, (self.shop.config.currency(c) or {}).get('short', c)) for c, n in q.missing.items())
            self.toasts.add('NEED ' + need, 'bad')
            self.gfx.play('deny')
            return
        if not q.ok:
            self.toasts.add(q.message or 'CANNOT BUY THIS', 'bad')
            self.gfx.play('deny')
            return
        self.modal = PurchaseDialog(self, e)
        self.gfx.play('click')

    def after_purchase(self, dialog):
        t = dialog.target
        rare = self.shop.config.rarity_tier(t.rarity) >= 4
        self.gfx.play('unlock' if rare else 'buy')
        self.toasts.add(('CRAFTED ' if dialog.crafting else 'BOUGHT ') + t.name.upper(), 'good')
        self._cache_key = None
        self._detail_key = None
        self.ctx.after_shop_change()

    # -- filters ---------------------------------------------------------------------------------------------
    def draw_filters(self, surface, rect, mouse, compact):
        gfx = self.gfx
        cfg = self.shop.config
        bands = cfg.price_bands
        rar_ids = ['any'] + cfg.rarity_order
        if compact:
            s_rect = pygame.Rect(rect.x, rect.y, 124, 20)
            bw = (rect.w - 124 - 3 * 4) // 3
            b1 = pygame.Rect(s_rect.right + 4, rect.y, bw, 20)
            b2 = pygame.Rect(b1.right + 4, rect.y, bw, 20)
            b3 = pygame.Rect(b2.right + 4, rect.y, rect.right - b2.right - 4, 20)
            h1 = pygame.Rect(rect.x, rect.y + 24, (rect.w - 4) // 2, 20)
            h2 = pygame.Rect(h1.right + 4, rect.y + 24, rect.right - h1.right - 4, 20)
        else:
            s_rect = pygame.Rect(rect.x, rect.y, rect.w, 20)
            b1 = pygame.Rect(rect.x, rect.y + 24, rect.w, 20)
            b2 = pygame.Rect(rect.x, rect.y + 48, rect.w, 20)
            b3 = pygame.Rect(rect.x, rect.y + 72, rect.w, 20)
            h1 = pygame.Rect(rect.x, rect.y + 96, rect.w, 20)
            h2 = pygame.Rect(rect.x, rect.y + 120, rect.w, 20)
            if rect.h < 140:
                h2 = None
        self.search_rect = s_rect
        self.search.draw(gfx, surface, s_rect, mouse)
        self.hit(s_rect, self._focus_search)
        gfx.button(surface, b1, 'SORT ' + SORTS[self.sort_i][1], mouse, 'chip')
        self.hit(b1, self.cycle_sort)
        rl = 'ANY' if self.rarity == 'any' else cfg.rarity_by_id.get(self.rarity, {}).get('label', '?')
        gfx.button(surface, b2, 'RARITY ' + rl if compact else 'RARITY: ' + rl, mouse, 'chip')
        self.hit(b2, self.cycle_rarity)
        band = bands[self.band_i % len(bands)]
        blabel = 'ANY' if band.get('id', 'any') == 'any' else band.get('label', '')
        gfx.button(surface, b3, ('PRICE ' + blabel) if compact else 'PRICE: ' + blabel, mouse, 'chip')
        self.hit(b3, self.cycle_band)
        gfx.button(surface, h1, 'HIDE OWNED', mouse, 'primary' if self.hide_owned else 'chip')
        self.hit(h1, self.toggle_hide)
        if h2 is not None:
            gfx.button(surface, h2, 'CAN AFFORD', mouse, 'primary' if self.affordable else 'chip')
            self.hit(h2, self.toggle_afford)

    def _focus_search(self):
        self.search.focused = True
        self.gfx.play('click')

    def cycle_sort(self):
        self.sort_i = (self.sort_i + 1) % len(SORTS)
        self.grid.jump(0)
        self.gfx.play('click')

    def cycle_rarity(self):
        ids = ['any'] + self.shop.config.rarity_order
        self.rarity = ids[(ids.index(self.rarity) + 1) % len(ids)] if self.rarity in ids else 'any'
        self.grid.jump(0)
        self.gfx.play('click')

    def cycle_band(self):
        self.band_i = (self.band_i + 1) % max(1, len(self.shop.config.price_bands))
        self.grid.jump(0)
        self.gfx.play('click')

    def toggle_hide(self):
        self.hide_owned = not self.hide_owned
        self.gfx.play('click')

    def toggle_afford(self):
        self.affordable = not self.affordable
        self.gfx.play('click')

    def rail_filters_height(self):
        return 144
