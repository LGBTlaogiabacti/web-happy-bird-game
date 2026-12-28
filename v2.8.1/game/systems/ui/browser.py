"""BrowserScreen: the layout, scrolling, filters, detail panel and input handling that the Shop and the Inventory share.

Two layouts, chosen from the window width (the game window is 400 px wide by default and resizable):
    compact  (< 720 px)   category chips on top, a card grid, and the detail panel opens over the grid
    wide     (>= 720 px)  category list on the left, the grid in the middle, the detail panel on the right

Subclasses provide the data (see ShopScreen and InventoryScreen); nothing here knows how to buy or equip.
"""
import pygame

from systems.common.util import short_amount
from systems.ui.style import backdrop
from systems.ui import item_card
from systems.ui.daily_dialog import DailyDialog
from systems.ui.item_card import CARD_H, CARD_W, draw_card
from systems.ui.preview_screen import PreviewState
from systems.ui.theme import (CREAM, DARK, GOLD, GREEN, GREEN_LIGHT, GREY, ORANGE, PLUM, PLUM_DARK, RED, SAND, WHITE,
                              darken, ease_out, lighten)
from systems.ui.widgets import Scroller, SearchField, Toasts

WIDE_AT = 720
PAD = 8


_fades = {}


def edge_fade(height, right):
    """A 14 px shadow that fades toward the middle, marking a scrollable edge."""
    image = _fades.get((height, right))
    if image is None:
        image = _fades[(height, right)] = pygame.Surface((14, height), pygame.SRCALPHA)
        for x in range(14):
            image.fill((16, 36, 66, int(230 * ((x + 1) / 14.0 if right else (14 - x) / 14.0))), (x, 0, 1, height))
    return image


class DetailView(object):
    """Everything the detail panel shows about the selected card."""

    def __init__(self, name, rarity):
        self.name = name
        self.rarity = rarity
        self.kind_label = ''
        self.tags = []
        self.description = ''
        self.effect = ''
        self.availability = ''
        self.availability_ok = True
        self.hint = ''
        self.conditions = []          # [(text, met)]
        self.price = None
        self.base_price = None
        self.discount = 0
        self.progress = None          # (label, have, need)
        self.includes = []            # [(Item, qty, owned, price)]
        self.savings = ''
        self.facts = []               # [(label, value)] e.g. owned amount, source, date
        self.buttons = []             # [(label, kind, enabled, callback)] big buttons, first is primary
        self.extra_ids = ()           # cosmetics to preview
        self.demo = None              # gameplay item to illustrate
        self.mystery = False
        self.icon_item = None
        self.have = None


class BrowserScreen(object):
    TITLE = ''
    SWITCH_LABEL = ''

    def __init__(self, ctx):
        self.ctx = ctx
        self.shop = ctx.shop
        self.gfx = ctx.gfx
        self.icons = ctx.icons
        self.scene = ctx.scene
        self.search = SearchField()
        self.toasts = Toasts()
        self.grid = Scroller()
        self.chips = Scroller()
        self.rail = Scroller()
        self.detail_scroll = Scroller()
        self.preview = PreviewState(self.shop)
        self.cat = None
        self.rarity = 'any'
        self.selected = None
        self.detail_open = False
        self.modal = None
        self.hits = []
        self.areas = {}
        self.press = None
        self.t = 0.0
        self._cache_key = None
        self._entries = []
        self._detail_key = None
        self._detail_surf = None
        self._veil = None
        self.flash = {}
        self._last_bal = {}
        self.now_hover = None

    # -- to be provided by subclasses ---------------------------------------------------------------------
    def categories(self):
        raise NotImplementedError

    def entries(self):
        raise NotImplementedError

    def revision(self):
        return 0

    def filter_state(self):
        return ()

    def card_view(self, entry):
        raise NotImplementedError

    def detail_view(self, entry):
        raise NotImplementedError

    def entry_key(self, entry):
        return entry.id

    def draw_filters(self, surface, rect, mouse, compact):
        raise NotImplementedError

    def on_open(self):
        pass

    def on_select(self, entry):
        pass

    # -- lifecycle -------------------------------------------------------------------------------------------
    def open(self):
        self.modal = None
        self.detail_open = False
        self.search.focused = False
        self.preview.clear()
        self.grid.jump(0)
        self._cache_key = None
        cats = self.categories()
        if self.cat is None or self.cat not in [c['id'] for c in cats]:
            self.cat = cats[0]['id'] if cats else None
        self.on_open()

    def close(self):
        self.preview.clear()
        self.modal = None
        self.search.focused = False

    # -- helpers used by dialogs ------------------------------------------------------------------------------
    def hit(self, rect, fn, modal=False, tap=False):
        (self.modal_hits if modal else self.hits).append((pygame.Rect(rect), fn, tap))

    def close_modal(self):
        self.modal = None
        self.gfx.play('click')

    def equip_toggle(self, item_id):
        ok, msg, _gone = self.shop.inventory_service.toggle_equip(item_id)
        self.toasts.add(msg, 'good' if ok else 'bad')
        self.gfx.play('equip' if ok else 'deny')
        self._cache_key = None
        self._detail_key = None
        return ok

    def arm_toggle(self, item_id):
        ok, msg = self.shop.inventory_service.toggle_arm(item_id)
        self.toasts.add(msg, 'good' if ok else 'bad')
        self.gfx.play('equip' if ok else 'deny')
        self._cache_key = None
        self._detail_key = None

    def open_daily(self):
        self.modal = DailyDialog(self)
        self.gfx.play('click')

    # -- selection -------------------------------------------------------------------------------------------
    def selected_entry(self, entries):
        for e in entries:
            if self.entry_key(e) == self.selected:
                return e
        return None

    def select(self, entry, open_detail=True):
        self.selected = self.entry_key(entry) if entry is not None else None
        self.detail_scroll.jump(0)
        self._detail_key = None
        if entry is not None:
            self.on_select(entry)
            if open_detail:
                self.detail_open = True
            self.gfx.play('click')

    def set_category(self, cat_id):
        if cat_id == self.cat:
            return
        self.cat = cat_id
        self.grid.jump(0)
        self.selected = None
        self.detail_open = False
        self._cache_key = None
        self.gfx.play('click')

    def step_category(self, step):
        ids = [c['id'] for c in self.categories()]
        if self.cat in ids:
            self.set_category(ids[(ids.index(self.cat) + step) % len(ids)])

    # -- layout ----------------------------------------------------------------------------------------------
    def layout(self, W, H):
        wide = W >= WIDE_AT
        L = {'wide': wide}
        if wide:
            L['top'] = pygame.Rect(PAD, PAD, W - 2 * PAD, 34)
            body_y = L['top'].bottom + PAD
            body_h = H - body_y - PAD
            rail_w = 170
            detail_w = min(300, max(250, W // 3))
            L['rail'] = pygame.Rect(PAD, body_y, rail_w, body_h)
            L['detail'] = pygame.Rect(W - PAD - detail_w, body_y, detail_w, body_h)
            L['grid'] = pygame.Rect(L['rail'].right + PAD, body_y, L['detail'].x - PAD - L['rail'].right - PAD, body_h)
        else:
            L['top'] = pygame.Rect(PAD, PAD, W - 2 * PAD, 26)
            L['bal'] = pygame.Rect(PAD, L['top'].bottom + 4, W - 2 * PAD, 22)
            L['chips'] = pygame.Rect(PAD, L['bal'].bottom + 4, W - 2 * PAD, 24)
            L['filters'] = pygame.Rect(PAD, L['chips'].bottom + 4, W - 2 * PAD, 44)
            L['grid'] = pygame.Rect(PAD, L['filters'].bottom + 4, W - 2 * PAD, H - L['filters'].bottom - 4 - PAD)
            L['detail'] = pygame.Rect(PAD, L['bal'].bottom + 4, W - 2 * PAD, H - L['bal'].bottom - 4 - PAD)
        return L

    # -- main draw -------------------------------------------------------------------------------------------
    def draw(self, surface, dt, mouse):
        W, H = surface.get_size()
        dt = min(dt, 0.1)
        self.t += dt
        self._dt = dt
        self.hits = []
        self.modal_hits = []
        self.areas = {}
        self.toasts.update(dt)
        self.search.update(dt)
        for sc in (self.grid, self.chips, self.rail, self.detail_scroll):
            sc.update(dt)
        backdrop(surface, 185)
        L = self.layout(W, H)
        entries = self._current_entries()
        sel = self.selected_entry(entries)
        if sel is None and entries and L['wide']:
            self.select(entries[0], open_detail=False)
            sel = entries[0]
        self.draw_top(surface, L, mouse)
        if L['wide']:
            self.draw_rail(surface, L['rail'], mouse)
            self.draw_grid(surface, L['grid'], entries, mouse)
            self.draw_detail(surface, L['detail'], sel, mouse)
        elif self.detail_open and sel is not None:
            self.draw_balances(surface, L['bal'], mouse)
            self.draw_detail(surface, L['detail'], sel, mouse, compact_back=True)
        else:
            self.draw_balances(surface, L['bal'], mouse)
            self.draw_chips(surface, L['chips'], mouse)
            self.draw_filters(surface, L['filters'], mouse, True)
            self.draw_grid(surface, L['grid'], entries, mouse)
        if self.modal is not None:
            self.modal.draw(surface, mouse) if not isinstance(self.modal, DailyDialog) else self.modal.draw(surface, mouse, dt)
        self.toasts.draw(self.gfx, surface, W, H - 104, upward=True)      # above the action buttons

    def _current_entries(self):
        key = (self.cat, self.search.text, self.rarity, self.revision(), self.filter_state(), self.shop.guard.today())
        if key != self._cache_key:
            self._cache_key = key
            self._entries = self.entries()
            self._detail_key = None
            keep = self.selected
            if keep is not None and not any(self.entry_key(e) == keep for e in self._entries):
                self.selected = None
                self.detail_open = False
            self.grid.set_sizes(self.grid.content, self.grid.view)
        return self._entries

    # -- top bar ---------------------------------------------------------------------------------------------
    def draw_top(self, surface, L, mouse):
        gfx = self.gfx
        top = L['top']
        gfx.shadowed_panel(surface, pygame.Rect(top.x, top.y, top.w, top.h if L['wide'] else 24).inflate(10, 10),
                           PLUM_DARK, DARK, 9)
        back = pygame.Rect(top.x, top.y, 56, top.h if L['wide'] else 24)
        label = 'BACK'
        gfx.button(surface, back, label, mouse, 'secondary')
        self.hit(back, self.on_back)
        scale = 2
        gfx.text(surface, self.TITLE, back.right + 10, top.y + (top.h - 14) // 2 + (1 if L['wide'] else 0), scale, WHITE,
                 outline=DARK, gradient=((255, 226, 92), (244, 128, 36)))
        x = top.right
        sw = pygame.Rect(0, top.y, 24 + gfx.width(self.SWITCH_LABEL), top.h if L['wide'] else 24)
        sw.right = x
        gfx.button(surface, sw, self.SWITCH_LABEL, mouse, 'primary')
        self.hit(sw, self.ctx.switch)
        x = sw.left - 6
        if self.shop.daily.length():
            d = pygame.Rect(0, top.y, 24 + gfx.width('DAILY'), sw.h)
            d.right = x
            gfx.button(surface, d, 'DAILY', mouse, 'good' if self.shop.daily.can_claim() else 'secondary')
            self.hit(d, self.open_daily)
            if self.shop.daily.can_claim():
                pygame.draw.circle(surface, RED, (d.right - 2, d.y + 2), 4)
                pygame.draw.circle(surface, DARK, (d.right - 2, d.y + 2), 4, 1)
            x = d.left - 6
        if L['wide']:
            self.draw_balances(surface, pygame.Rect(back.right + 130, top.y, x - back.right - 130, top.h), mouse, right=True)

    def draw_balances(self, surface, rect, mouse, right=False):
        gfx, cfg = self.gfx, self.shop.config
        bal = self.shop.currency.balances()
        chips = []
        for cur in cfg.currencies:
            amount = bal.get(cur['id'], 0)
            if self._last_bal.get(cur['id'], amount) != amount:
                self.flash[cur['id']] = self.t
            self._last_bal[cur['id']] = amount
            chips.append((cur, short_amount(amount)))
        widths = [18 + 4 + gfx.width(txt) + 12 for _c, txt in chips]
        total = sum(widths) + 4 * (len(chips) - 1)
        x = rect.right - total if right else rect.x
        if not right and total < rect.w:
            x = rect.x
        for (cur, txt), w in zip(chips, widths):
            r = pygame.Rect(x, rect.y + (rect.h - 20) // 2, w, 20)
            hot = self.t - self.flash.get(cur['id'], -9) < 0.6
            pygame.draw.rect(surface, DARK, r, border_radius=6)
            pygame.draw.rect(surface, (120, 90, 40) if hot else PLUM_DARK, r.inflate(-2, -2), border_radius=5)
            surface.blit(gfx.currency_icon(cur), (r.x + 4, r.centery - 9))
            gfx.text(surface, txt, r.x + 26, r.centery, 1, GOLD if hot else WHITE, anchor='ml')
            x += w + 4
        return pygame.Rect(rect.x, rect.y, total, rect.h)

    # -- categories ------------------------------------------------------------------------------------------
    def category_badge(self, cat_id):
        return False

    def draw_chips(self, surface, rect, mouse):
        gfx = self.gfx
        cats = self.categories()
        widths = [gfx.width(c['label']) + 18 for c in cats]
        content = sum(widths) + 4 * (len(widths) - 1)
        self.chips.set_sizes(content, rect.w - 36)
        view = pygame.Rect(rect.x + 18, rect.y, rect.w - 36, rect.h)
        left = pygame.Rect(rect.x, rect.y, 16, rect.h)
        right = pygame.Rect(rect.right - 16, rect.y, 16, rect.h)
        gfx.button(surface, left, '<', mouse, 'secondary')
        gfx.button(surface, right, '>', mouse, 'secondary')
        self.hit(left, lambda: self.step_category(-1))
        self.hit(right, lambda: self.step_category(1))
        old = surface.get_clip()
        surface.set_clip(view.clip(old))
        x = view.x - self.chips.pos
        for c, w in zip(cats, widths):
            r = pygame.Rect(int(x), rect.y, w, rect.h)
            if r.right >= view.x and r.x <= view.right:
                active = c['id'] == self.cat
                kind = 'primary' if active else 'chip'
                gfx.button(surface, r, c['label'], mouse if view.collidepoint(mouse) else (-9, -9), kind)
                if self.category_badge(c['id']) and not active:
                    pygame.draw.circle(surface, RED, (r.right - 4, r.y + 4), 3)
                self.hit(r, (lambda cid=c['id']: self.set_category(cid)), tap=True)
                if active:
                    self.chips.reveal(x - view.x + self.chips.pos, x - view.x + self.chips.pos + w)
            x += w + 4
        if self.chips.pos > 1:
            surface.blit(edge_fade(view.h, False), (view.x, view.y))
        if self.chips.pos < self.chips.max - 1:
            surface.blit(edge_fade(view.h, True), (view.right - 14, view.y))
        surface.set_clip(old)
        self.areas['chips'] = (view, self.chips, 'x')

    def draw_rail(self, surface, rect, mouse):
        gfx = self.gfx
        gfx.panel(surface, rect, SAND)
        cats = self.categories()
        filt_h = self.rail_filters_height()
        list_rect = pygame.Rect(rect.x + 6, rect.y + 6, rect.w - 12, rect.h - 12 - filt_h)
        row = 21
        self.rail.set_sizes(row * len(cats), list_rect.h)
        old = surface.get_clip()
        surface.set_clip(list_rect.clip(old))
        for i, c in enumerate(cats):
            r = pygame.Rect(list_rect.x, list_rect.y + i * row - int(self.rail.pos), list_rect.w, row - 2)
            if r.bottom < list_rect.y or r.y > list_rect.bottom:
                continue
            active = c['id'] == self.cat
            hover = r.collidepoint(mouse) and list_rect.collidepoint(mouse)
            if active:
                pygame.draw.rect(surface, DARK, r, border_radius=4)
                pygame.draw.rect(surface, ORANGE, r.inflate(-2, -2), border_radius=3)
            elif hover:
                pygame.draw.rect(surface, lighten(SAND, 0.35), r, border_radius=4)
            gfx.text(surface, c['label'], r.x + 8, r.centery, 1, WHITE if active else DARK, anchor='ml')
            if self.category_badge(c['id']) and not active:
                pygame.draw.circle(surface, RED, (r.right - 8, r.centery), 3)
            self.hit(r, (lambda cid=c['id']: self.set_category(cid)), tap=True)
        surface.set_clip(old)
        self.areas['rail'] = (list_rect, self.rail, 'y')
        if filt_h:
            self.draw_filters(surface, pygame.Rect(rect.x + 6, rect.bottom - 6 - filt_h, rect.w - 12, filt_h), mouse, False)

    def rail_filters_height(self):
        return 5 * 24 + 4

    # -- grid ------------------------------------------------------------------------------------------------
    def grid_columns(self, width):
        return max(1, (width + 6) // (CARD_W + 6))

    def draw_grid(self, surface, rect, entries, mouse):
        gfx, cfg = self.gfx, self.shop.config
        wide = rect.w > 0 and self.ctx.size()[0] >= WIDE_AT
        if wide:
            gfx.panel(surface, rect, lighten(SAND, 0.2) if False else SAND)
        area = rect.inflate(-12, -12) if wide else rect
        cols = self.grid_columns(area.w)
        gap = 6
        cw = (area.w - gap * (cols - 1)) // cols
        rows = (len(entries) + cols - 1) // cols
        content = rows * (CARD_H + gap)
        self.grid.set_sizes(content, area.h)
        old = surface.get_clip()
        surface.set_clip(area.clip(old))
        if not entries:
            self.draw_empty(surface, area)
        sel_idx = None
        for i, e in enumerate(entries):
            row, col = divmod(i, cols)
            r = pygame.Rect(area.x + col * (cw + gap), area.y + row * (CARD_H + gap) - int(self.grid.pos), cw, CARD_H)
            if self.entry_key(e) == self.selected:
                sel_idx = (r.y + self.grid.pos - area.y, r.bottom + self.grid.pos - area.y)
            if r.bottom < area.y or r.y > area.bottom:
                continue
            cv = self.card_view(e)
            hovered = r.collidepoint(mouse) and area.collidepoint(mouse) and self.modal is None
            draw_card(gfx, self.icons, cfg, surface, r, cv, self.entry_key(e) == self.selected, hovered, self.t)
            self.hit(r, (lambda en=e: self.select(en)), tap=True)
        surface.set_clip(old)
        self.areas['grid'] = (area, self.grid, 'y')
        if sel_idx is not None and self._reveal_pending:
            self.grid.reveal(sel_idx[0], sel_idx[1])
            self._reveal_pending = False
        if content > area.h:                       # scroll bar
            bar_h = max(18, int(area.h * area.h / float(content)))
            by = area.y + int((area.h - bar_h) * (self.grid.pos / max(1.0, self.grid.max)))
            pygame.draw.rect(surface, DARK, (area.right - 4, by, 3, bar_h), border_radius=1)

    _reveal_pending = False

    def draw_empty(self, surface, area):
        gfx = self.gfx
        gfx.panel(surface, pygame.Rect(area.x + 10, area.y + 20, area.w - 20, 70), CREAM)
        msg = self.empty_message()
        for i, line in enumerate(gfx.wrap(msg, area.w - 44, 1, 3)):
            gfx.text(surface, line, area.centerx, area.y + 40 + i * 12, 1, DARK, anchor='tc')

    def empty_message(self):
        return 'NOTHING HERE YET'

    # -- detail ----------------------------------------------------------------------------------------------
    def draw_detail(self, surface, rect, entry, mouse, compact_back=False):
        gfx, cfg = self.gfx, self.shop.config
        gfx.panel(surface, rect, SAND)
        if entry is None:
            gfx.text(surface, 'SELECT AN ITEM', rect.centerx, rect.centery, 1, (130, 110, 120), anchor='mc')
            return
        dv = self.detail_view(entry)
        inner = rect.inflate(-12, -12)
        y = inner.y
        if compact_back:
            back = pygame.Rect(inner.x, y, 60, 20)
            gfx.button(surface, back, '< LIST', mouse, 'secondary')
            self.hit(back, self.close_detail)
            y += 24
        ph = max(100, min(160, int(rect.h * 0.30)))
        scene_rect = pygame.Rect(inner.x, y, inner.w, ph)
        loadout = self.preview.loadout(dv.extra_ids)
        rarity = cfg.rarity_color(dv.rarity)
        self.scene.draw(surface, scene_rect, loadout, 1 / 60.0 if self._dt is None else self._dt, dv.demo)
        pygame.draw.rect(surface, DARK, scene_rect.inflate(6, 6), 2, border_radius=7)
        pygame.draw.rect(surface, rarity, scene_rect.inflate(2, 2), 2, border_radius=5)
        if self.preview.pinned:
            gfx.pill(surface, scene_rect.right - 4, scene_rect.y + 4, 'PINNED %d' % len(self.preview.pinned), PLUM, WHITE, 1, 3, 'r')
        y = scene_rect.bottom + 6
        # buttons first (fixed at the bottom)
        nbtn = len(dv.buttons)
        btn_h = 26
        rows_h = btn_h * min(nbtn, 2) + 4 * (min(nbtn, 2) - 1) + (0 if nbtn <= 2 else 0)
        btn_area = pygame.Rect(inner.x, inner.bottom - rows_h, inner.w, rows_h)
        text_rect = pygame.Rect(inner.x + 6, y + 7, inner.w - 12, max(10, btn_area.y - 13 - y))
        self._draw_detail_text(surface, text_rect, dv, entry, mouse)
        self._draw_buttons(surface, btn_area, dv.buttons, mouse)

    _dt = None

    def _draw_buttons(self, surface, area, buttons, mouse):
        gfx = self.gfx
        if not buttons:
            return
        if len(buttons) == 1:
            slots = [(area, buttons[0])]
        elif len(buttons) == 2:
            half = (area.w - 4) // 2
            slots = [(pygame.Rect(area.x, area.y, half, 26), buttons[0]), (pygame.Rect(area.x + half + 4, area.y, area.w - half - 4, 26), buttons[1])]
        else:   # 3: big primary on the first row, two small below
            slots = [(pygame.Rect(area.x, area.y, area.w, 26), buttons[0])]
            half = (area.w - 4) // 2
            slots.append((pygame.Rect(area.x, area.y + 30, half, 26), buttons[1]))
            slots.append((pygame.Rect(area.x + half + 4, area.y + 30, area.w - half - 4, 26), buttons[2]))
        for rect, (label, kind, enabled, fn) in slots:
            gfx.button(surface, rect, label, mouse, kind, enabled=enabled)
            self.hit(rect, fn)

    def close_detail(self):
        self.detail_open = False
        self.gfx.play('click')

    def _draw_detail_text(self, surface, rect, dv, entry, mouse):
        key = (self.entry_key(entry), self.revision(), rect.w, self.shop.guard.today(), tuple(self.preview.pinned),
               self.filter_state())
        if key != self._detail_key or self._detail_surf is None:
            self._detail_key = key
            self._detail_surf = self._render_detail(rect.w, dv)
        surf = self._detail_surf
        self.detail_scroll.set_sizes(surf.get_height(), rect.h)
        well = pygame.Rect(rect.x - 7, rect.y - 7, rect.w + 14, min(rect.h, surf.get_height()) + 13)   # hugs the text
        rarity = self.shop.config.rarity_color(dv.rarity)
        pygame.draw.rect(surface, CREAM, well, border_radius=7)
        pygame.draw.rect(surface, darken(SAND, 0.2), well, 1, border_radius=7)
        surface.fill(rarity, (well.x + 8, well.y + 1, well.w - 16, 3))
        old = surface.get_clip()
        surface.set_clip(rect.clip(old))
        surface.blit(surf, (rect.x, rect.y - int(self.detail_scroll.pos)))
        surface.set_clip(old)
        self.areas['detail'] = (rect, self.detail_scroll, 'y')
        if surf.get_height() > rect.h:
            bar_h = max(14, int(rect.h * rect.h / float(surf.get_height())))
            by = rect.y + int((rect.h - bar_h) * (self.detail_scroll.pos / max(1.0, self.detail_scroll.max)))
            pygame.draw.rect(surface, DARK, (rect.right - 3, by, 3, bar_h), border_radius=1)

    def _render_detail(self, w, dv):
        """Draw the static part of the detail panel once (cached) onto its own surface."""
        gfx, cfg = self.gfx, self.shop.config
        surf = pygame.Surface((w, 900), pygame.SRCALPHA)
        y = 0
        title = '???' if dv.mystery else dv.name
        scale = 2 if gfx.width(title, 2) <= w - 4 else 1
        gfx.text(surf, gfx.fit(title, w - 4, scale), 0, y, scale, DARK)
        y += 7 * scale + 5
        rar = cfg.rarity_by_id.get(dv.rarity, {})
        x = 0
        r = gfx.pill(surf, x, y, rar.get('label', ''), tuple(rar.get('color', (150, 150, 150))), WHITE, 1, 3)
        x = r.right + 4
        if dv.kind_label:
            r = gfx.pill(surf, x, y, dv.kind_label, PLUM, WHITE, 1, 3)
            x = r.right + 4
        for tag in dv.tags[:3]:
            if x + gfx.width(tag) + 8 > w:
                break
            color = RED if tag.startswith('-') else GREEN if tag.startswith('SAVE') else ORANGE
            r = gfx.pill(surf, x, y, tag, color, WHITE, 1, 3)
            x = r.right + 4
        y += 19
        if dv.availability:
            for line in gfx.wrap(dv.availability, w, 1, 2):
                gfx.text(surf, line, 0, y, 1, GREEN if dv.availability_ok else RED)
                y += 10
            y += 3
        if dv.mystery:
            for line in gfx.wrap(dv.hint or 'A SECRET WAITS TO BE FOUND', w, 1, 3):
                gfx.text(surf, line, 0, y, 1, (120, 80, 160))
                y += 10
            y += 4
        elif dv.description:
            for line in gfx.wrap(dv.description, w, 1, 6):
                gfx.text(surf, line, 0, y, 1, DARK)
                y += 10
            y += 4
        if dv.effect:
            for line in gfx.wrap(dv.effect, w, 1, 3):
                gfx.text(surf, line, 0, y, 1, GREEN)
                y += 10
            y += 4
        if dv.includes:
            gfx.text(surf, 'INCLUDES', 0, y, 1, (120, 100, 110))
            y += 11
            for item, qty, owned, price in dv.includes:
                small = pygame.transform.scale(self.icons.icon(item), (20, 20))
                surf.blit(small, (0, y - 4))
                nm = gfx.fit(item.name + (' X%d' % qty if qty > 1 else ''), w - 100)
                gfx.text(surf, nm, 24, y + 6, 1, (120, 100, 110) if owned else DARK, anchor='ml')
                if owned:
                    gfx.text(surf, 'OWNED', w - 2, y + 6, 1, GREEN, anchor='mr')
                else:
                    gfx.price_line(surf, w - 2, y + 6, price, cfg, None, 1, 'r')
                y += 21
            if dv.savings:
                gfx.text(surf, dv.savings, 0, y, 1, GREEN)
                y += 12
            y += 2
        if dv.conditions:
            gfx.text(surf, 'TO UNLOCK', 0, y, 1, (120, 100, 110))
            y += 11
            for text, met in dv.conditions:
                color = GREEN if met else RED
                gfx.text(surf, 'OK' if met else 'X', 0, y, 1, color)
                for line in gfx.wrap(text, w - 18, 1, 2):
                    gfx.text(surf, line, 16, y, 1, DARK if met else (120, 60, 60))
                    y += 10
                y += 2
            y += 2
        if dv.progress:
            label, have, need = dv.progress
            gfx.text(surf, '%s  %d / %d' % (label, have, need), 0, y, 1, DARK)
            y += 11
            gfx.bar(surf, (0, y, w - 4, 10), have / float(max(1, need)), GOLD)
            y += 16
        if dv.price:
            gfx.text(surf, 'PRICE', 0, y, 1, (120, 100, 110))
            if dv.discount and dv.base_price:
                gfx.text(surf, 'WAS', 44, y, 1, (150, 130, 130))
                gfx.price_line(surf, 70, y + 4, dv.base_price, cfg, None, 1, 'l', (150, 130, 130))
            y += 12
            gfx.price_line(surf, 0, y + 4, dv.price, cfg, dv.have, 1, 'l')
            y += 14
        for label, value in dv.facts:
            gfx.text(surf, label, 0, y, 1, (120, 100, 110))
            gfx.text(surf, gfx.fit(value, w - gfx.width(label) - 8), w - 2, y, 1, DARK, anchor='tr')
            y += 11
        return surf.subsurface((0, 0, w, min(900, y + 4))).copy()

    # -- input -----------------------------------------------------------------------------------------------
    def on_back(self):
        if self.detail_open and self.ctx.size()[0] < WIDE_AT:
            self.close_detail()
        else:
            self.ctx.close()

    def on_mouse_down(self, pos, button=1):
        if button != 1:
            return
        hits = self.modal_hits if self.modal is not None else self.hits
        self.search.focused = False
        if self.modal is not None:
            for rect, fn, _tap in reversed(hits):
                if rect.collidepoint(pos):
                    fn()
                    return
            return
        for rect, fn, tap in reversed(hits):
            if not tap and rect.collidepoint(pos):
                fn()
                return
        if getattr(self, 'search_rect', None) is not None and self.search_rect.collidepoint(pos):
            self.search.focused = True
            return
        for name, (area, scroller, axis) in self.areas.items():
            if area.collidepoint(pos):
                scroller.press(pos[1] if axis == 'y' else pos[0])
                self.press = (name, pos)
                return

    def on_mouse_motion(self, pos, buttons=(0, 0, 0)):
        if self.press is None:
            return
        name, _start = self.press
        area, scroller, axis = self.areas.get(name, (None, None, None))
        if scroller is not None and buttons[0]:
            scroller.motion(pos[1] if axis == 'y' else pos[0])

    def on_mouse_up(self, pos, button=1):
        if self.press is None:
            return
        name, _start = self.press
        self.press = None
        area, scroller, axis = self.areas.get(name, (None, None, None))
        if scroller is None:
            return
        if scroller.release():
            for rect, fn, tap in reversed(self.hits):
                if tap and rect.collidepoint(pos) and area.collidepoint(pos):
                    fn()
                    return

    def on_wheel(self, dy, pos):
        if self.modal is not None:
            return
        for name in ('detail', 'grid', 'rail', 'chips'):
            ar = self.areas.get(name)
            if ar and ar[0].collidepoint(pos):
                ar[1].wheel(dy, 48 if ar[2] == 'y' else 60)
                return
        if 'grid' in self.areas and not self.detail_open:
            self.areas['grid'][1].wheel(dy)

    def on_key(self, key, text=''):
        """Returns True if the key was used (the game must not react to it as well)."""
        if self.modal is not None:
            if key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                if key == pygame.K_ESCAPE or not hasattr(self.modal, 'state') or self.modal.state != 'confirm':
                    self.modal = None
                elif hasattr(self.modal, 'confirm'):
                    self.modal.confirm()
            return True
        if self.search.focused:
            return self.search.key(key, text)
        if key == pygame.K_ESCAPE:
            self.on_back()
            return True
        if key == pygame.K_TAB:
            self.step_category(-1 if pygame.key.get_mods() & pygame.KMOD_SHIFT else 1)
            return True
        if key in (pygame.K_SLASH, pygame.K_f) and (text in ('/', 'f', 'F')):
            self.search.focused = True
            return True
        if key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN):
            return self._move_selection(key)
        if key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            self.grid.wheel(1 if key == pygame.K_PAGEUP else -1, 240)
            return True
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            entries = self._current_entries()
            sel = self.selected_entry(entries)
            if sel is not None and not self.detail_open and self.ctx.size()[0] < WIDE_AT:
                self.detail_open = True
            elif sel is not None:
                dv = self.detail_view(sel)
                if dv.buttons:
                    dv.buttons[0][3]()
            return True
        return False

    def _move_selection(self, key):
        entries = self._current_entries()
        if not entries:
            return True
        cols = self.grid_columns(self.areas['grid'][0].w) if 'grid' in self.areas else 3
        idx = 0
        for i, e in enumerate(entries):
            if self.entry_key(e) == self.selected:
                idx = i
                break
        else:
            idx = -1
        step = {pygame.K_LEFT: -1, pygame.K_RIGHT: 1, pygame.K_UP: -cols, pygame.K_DOWN: cols}[key]
        new = max(0, min(len(entries) - 1, (idx if idx >= 0 else 0) + (step if idx >= 0 else 0)))
        self._reveal_pending = True
        self.select(entries[new], open_detail=False)
        return True
