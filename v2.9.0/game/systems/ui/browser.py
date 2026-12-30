"""BrowserScreen: the layout, scrolling, filters, detail panel and input handling that the Shop and the Inventory share.

Two layouts, chosen from the window width (the game window is 400 px wide by default and resizable):
    compact  (< 720 px)   awning header, balances, category chips, search + filters, a grid of large cards;
                          the detail page slides over the grid
    wide     (>= 720 px)  category list on the left, the grid in the middle, the detail panel on the right

Subclasses provide the data (see ShopScreen and InventoryScreen); nothing here knows how to buy or equip.
"""
import pygame

from systems.common.util import short_amount
from systems.ui import shopfront
from systems.ui.style import approach, backdrop, plate, segmented, tab_rect
from systems.ui.daily_dialog import DailyDialog
from systems.ui.filter_sheet import FilterSheet
from systems.ui.item_card import CARD_H, GAP, HERO_H, draw_card
from systems.ui.preview_screen import PreviewState
from systems.ui.theme import (CREAM, DARK, GOLD, GREEN, ORANGE, PLUM, PLUM_DARK, RED, SAND, WHITE, darken, lighten)
from systems.ui.widgets import Scroller, SearchField, Toasts

WIDE_AT = 720
PAD = 8
CARD_MIN = 168                  # preferred narrowest card; two columns are still used down to 132 px each
TOP_ROOM = 5                    # space above the first row for the hover lift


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
    THEME = 'shop'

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
        self.modal_hits = []
        self.areas = {}
        self.press = None
        self.search_rect = None
        self.t = 0.0
        self._cache_key = None
        self._entries = []
        self._detail_key = None
        self._detail_surf = None
        self.flash = {}
        self._last_bal = {}
        self._chips_cat = None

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

    def filter_rows(self):
        """[(name, value text or None, switch state or None, callback)] for the filter sheet."""
        return []

    def active_filters(self):
        return 0

    def reset_filters(self):
        pass

    def grid_header(self, width):
        """(height, draw(surface, rect, mouse)) shown above the cards and scrolling with them, or None."""
        return None

    def has_spotlight(self, entries):
        return False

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

    def open_filters(self):
        self.modal = FilterSheet(self)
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
        H -= self.ctx.inset                     # make room for a notification instead of being covered by it
        wide = W >= WIDE_AT
        L = {'wide': wide, 'top': pygame.Rect(PAD, 7, W - 2 * PAD, 30)}
        below = shopfront.AWNING_H + shopfront.SCALLOP + 4
        if wide:
            body_h = H - below - PAD
            rail_w = 176 if W < 900 else 196
            detail_w = max(250, min(340, W // 3))
            L['rail'] = pygame.Rect(PAD, below, rail_w, body_h)
            L['detail'] = pygame.Rect(W - PAD - detail_w, below, detail_w, body_h)
            L['grid'] = pygame.Rect(L['rail'].right + PAD, below, L['detail'].x - PAD - L['rail'].right - PAD, body_h)
        else:
            L['bal'] = pygame.Rect(PAD, below, W - 2 * PAD, 26)
            L['chips'] = pygame.Rect(PAD, L['bal'].bottom + 6, W - 2 * PAD, 30)
            L['filters'] = pygame.Rect(PAD, L['chips'].bottom + 8, W - 2 * PAD, 30)
            L['grid'] = pygame.Rect(PAD, L['filters'].bottom + 6, W - 2 * PAD, H - L['filters'].bottom - 6 - 6)
            L['detail'] = pygame.Rect(PAD, L['chips'].y, W - 2 * PAD, H - L['chips'].y - PAD)
        return L

    def slide_region(self, W, H, screen_changed, page_changed):
        """The part of the window that slides: from Shop to Inventory, to a detail page, or between categories."""
        L = self.layout(W, H)
        if L['wide']:
            top = L['rail'].y - 2 if screen_changed else None
            if top is None:
                return L['grid']
        else:
            top = L['chips'].y - 2 if screen_changed or page_changed else L['chips'].bottom + 2
        return pygame.Rect(0, top, W, H - self.ctx.inset - top)

    def usable(self, surface):
        """(width, height) left for dialogs above any notification."""
        w, h = surface.get_size()
        return w, h - self.ctx.inset

    # -- main draw -------------------------------------------------------------------------------------------
    def draw(self, surface, dt, mouse):
        W, H = surface.get_size()
        dt = min(dt, 0.1)
        self.t += dt
        self._dt = dt
        self.hits = []
        self.modal_hits = []
        self.areas = {}
        self.search_rect = None
        self.toasts.update(dt)
        self.search.update(dt)
        for sc in (self.grid, self.chips, self.rail, self.detail_scroll):
            sc.update(dt)
        backdrop(surface, 190)
        L = self.layout(W, H)
        entries = self._current_entries()
        sel = self.selected_entry(entries)
        if sel is None and entries and L['wide']:
            self.select(entries[0], open_detail=False)
            sel = entries[0]
        behind = self.modal is not None
        live = (-99, -99) if behind else mouse                 # nothing lights up underneath a dialog
        self.draw_top(surface, L, live)
        if L['wide']:
            self.draw_rail(surface, L['rail'], live)
            self.draw_grid(surface, L['grid'], entries, live)
            self.draw_detail(surface, L['detail'], sel, live)
        elif self.detail_open and sel is not None:
            self.draw_balances(surface, L['bal'], live)
            self.draw_detail(surface, L['detail'], sel, live, compact_back=True)
        else:
            self.draw_balances(surface, L['bal'], live)
            self.draw_chips(surface, L['chips'], live)
            self.draw_tools(surface, L['filters'], live)
            self.draw_grid(surface, L['grid'], entries, live)
        if self.modal is not None:
            if isinstance(self.modal, DailyDialog):
                self.modal.draw(surface, mouse, dt)
            else:
                self.modal.draw(surface, mouse)
        self.toasts.draw(self.gfx, surface, W, H - self.ctx.inset - 108, upward=True)   # above the actions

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

    # -- header ----------------------------------------------------------------------------------------------
    def draw_top(self, surface, L, mouse):
        gfx = self.gfx
        top = L['top']
        W = surface.get_width()
        shopfront.awning(surface, self.THEME)
        back = pygame.Rect(top.x, top.y, 62, top.h)
        gfx.button(surface, back, 'BACK', mouse, 'secondary', scale=2)
        self.hit(back, self.on_back)
        right = top.right
        if self.shop.daily.length():
            wide_label = W >= 392
            daily = pygame.Rect(0, top.y, 70 if wide_label else 40, top.h)
            daily.right = right
            can = self.shop.daily.can_claim()
            gfx.button(surface, daily, 'DAILY' if wide_label else '', mouse, 'good' if can else 'secondary',
                       scale=2 if wide_label else 1, icon=None if wide_label else shopfront.glyph('gift', WHITE))
            self.hit(daily, self.open_daily)
            if can:
                shopfront.badge(gfx, surface, (daily.right - 3, daily.y + 2), '!')
            right = daily.x - 6
        width = right - back.right - 6
        if L['wide']:
            width = min(width, 264)
        switch = pygame.Rect(back.right + 6, top.y, width, top.h)
        active = 0 if self.THEME == 'shop' else 1
        glide = approach(self.ctx.glide, 'switch', float(active), self.ctx.clock)
        segmented(surface, switch, ('SHOP', 'INVENTORY'), gfx.font, active, glide, mouse)
        self.hit(tab_rect(switch, 2, 1 - active), self.ctx.switch)
        if L['wide']:
            room = pygame.Rect(switch.right + 12, top.y, right - switch.right - 16, top.h)
            self.draw_balances(surface, room, mouse, right=True)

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
        for scale in (2, 1):
            widths = [18 + 4 + gfx.width(txt, scale) + 12 for _c, txt in chips]
            total = sum(widths) + 4 * (len(chips) - 1)
            if total <= rect.w:
                break
        spread = 0
        if not right and len(chips) > 1 and total < rect.w:          # share the spare width between the chips
            spread = min(14, (rect.w - total) // len(chips))
            widths = [w + spread for w in widths]
            total += spread * len(chips)
        x = rect.right - total if right else rect.x + max(0, (rect.w - total) // 2)
        height = 26 if scale == 2 else 22
        for (cur, txt), w in zip(chips, widths):
            r = pygame.Rect(x, rect.y + (rect.h - height) // 2, w, height)
            hot = self.t - self.flash.get(cur['id'], -9) < 0.6
            if hot:
                r = r.inflate(4, 4)
            pygame.draw.rect(surface, DARK, r, border_radius=8)
            pygame.draw.rect(surface, (128, 94, 40) if hot else PLUM_DARK, r.inflate(-4, -4), border_radius=6)
            icon = gfx.currency_icon(cur)
            x_in = r.x + (r.w - icon.get_width() - 4 - gfx.width(txt, scale)) // 2
            surface.blit(icon, (x_in, r.centery - icon.get_height() // 2))
            gfx.text(surface, txt, x_in + icon.get_width() + 4, r.centery, scale, GOLD if hot else WHITE, anchor='ml')
            x += w + 4
        return pygame.Rect(rect.x, rect.y, total, rect.h)

    # -- categories ------------------------------------------------------------------------------------------
    def category_badge(self, cat_id):
        return False

    def draw_chips(self, surface, rect, mouse):
        gfx = self.gfx
        cats = self.categories()
        widths = [gfx.width(c['label'], 2) + 22 for c in cats]
        content = sum(widths) + 5 * (len(widths) - 1)
        view = pygame.Rect(rect.x + 27, rect.y, rect.w - 54, rect.h)
        self.chips.set_sizes(content, view.w)
        left = pygame.Rect(rect.x, rect.y, 23, rect.h)
        right = pygame.Rect(rect.right - 23, rect.y, 23, rect.h)
        gfx.button(surface, left, '<', mouse, 'secondary', scale=2)
        gfx.button(surface, right, '>', mouse, 'secondary', scale=2)
        self.hit(left, lambda: self.step_category(-1))
        self.hit(right, lambda: self.step_category(1))
        starts, x = [], 0
        for w in widths:
            starts.append(x)
            x += w + 5
        ids = [c['id'] for c in cats]
        index = ids.index(self.cat) if self.cat in ids else 0
        if self._chips_cat != self.cat:                        # only when it changes, so dragging the row stays free
            self._chips_cat = self.cat
            self.chips.reveal(starts[index], starts[index] + widths[index], 10)
        mark_x = approach(self.ctx.glide, self.THEME + ':chip_x', float(starts[index]), self.ctx.clock)
        mark_w = approach(self.ctx.glide, self.THEME + ':chip_w', float(widths[index]), self.ctx.clock)
        old = surface.get_clip()
        surface.set_clip(view.clip(old))
        base = view.x - self.chips.pos
        inside = view.collidepoint(mouse)
        for start, w in zip(starts, widths):
            r = pygame.Rect(int(base + start), rect.y, w, rect.h)
            if r.right >= view.x and r.x <= view.right:
                pygame.draw.rect(surface, DARK, r, border_radius=8)
                pygame.draw.rect(surface, lighten(PLUM_DARK, 0.16) if inside and r.collidepoint(mouse) else PLUM_DARK,
                                 r.inflate(-4, -4), border_radius=6)
        marker = pygame.Rect(int(base + mark_x), rect.y, int(mark_w), rect.h)
        pygame.draw.rect(surface, DARK, marker, border_radius=8)
        pygame.draw.rect(surface, ORANGE, marker.inflate(-4, -4), border_radius=6)
        surface.fill(lighten(ORANGE, 0.35), (marker.x + 6, marker.y + 3, max(0, marker.w - 12), 2))
        for i, (c, start, w) in enumerate(zip(cats, starts, widths)):
            r = pygame.Rect(int(base + start), rect.y, w, rect.h)
            if r.right < view.x or r.x > view.right:
                continue
            gfx.text(surface, c['label'], r.centerx, r.centery, 2, WHITE if i == index else (214, 198, 208),
                     outline=DARK, anchor='mc')
            if self.category_badge(c['id']) and i != index:
                shopfront.badge(gfx, surface, (r.right - 6, r.y + 6), '')
            self.hit(r.clip(view), (lambda cid=c['id']: self.set_category(cid)), tap=True)
        if self.chips.pos > 1:
            surface.blit(edge_fade(view.h, False), (view.x, view.y))
        if self.chips.pos < self.chips.max - 1:
            surface.blit(edge_fade(view.h, True), (view.right - 14, view.y))
        surface.set_clip(old)
        self.areas['chips'] = (view, self.chips, 'x')

    def draw_tools(self, surface, rect, mouse):
        """The search box and the button that opens the filters."""
        gfx = self.gfx
        button = pygame.Rect(rect.right - 122, rect.y, 122, rect.h)
        field = pygame.Rect(rect.x, rect.y, button.x - rect.x - 8, rect.h)
        self.search_rect = field
        self.search.draw(gfx, surface, field, mouse)
        self.hit(field, self._focus_search)
        active = self.active_filters()
        gfx.button(surface, button, 'FILTERS', mouse, 'primary' if active else 'secondary', scale=2,
                   icon=shopfront.glyph('funnel', WHITE))
        self.hit(button, self.open_filters)
        if active:
            shopfront.badge(gfx, surface, (button.right - 3, button.y + 2), str(active), GREEN)

    def _focus_search(self):
        self.search.focused = True
        self.gfx.play('click')

    def draw_rail(self, surface, rect, mouse):
        gfx = self.gfx
        plate(surface, rect, SAND, DARK, 9)
        cats = self.categories()
        foot = 76
        list_rect = pygame.Rect(rect.x + 6, rect.y + 7, rect.w - 12, rect.h - 14 - foot)
        rows = []
        y = 0
        for c in cats:
            room = list_rect.w - (30 if self.category_badge(c['id']) else 16)     # the dot needs its corner
            lines, scale = shopfront.title_lines(gfx, c['label'], room, 2, 2)
            h = 26 if len(lines) == 1 or scale == 1 else 42
            rows.append((c, lines, scale, y, h))
            y += h + 2
        self.rail.set_sizes(y - 2, list_rect.h)
        if self._chips_cat != self.cat:
            self._chips_cat = self.cat
            for c, _l, _s, top, h in rows:
                if c['id'] == self.cat:
                    self.rail.reveal(top, top + h)
        old = surface.get_clip()
        surface.set_clip(list_rect.clip(old))
        for c, lines, scale, top, h in rows:
            r = pygame.Rect(list_rect.x, list_rect.y + top - int(self.rail.pos), list_rect.w, h)
            if r.bottom < list_rect.y or r.y > list_rect.bottom:
                continue
            active = c['id'] == self.cat
            hover = r.collidepoint(mouse) and list_rect.collidepoint(mouse)
            if active:
                shopfront.plate(surface, r, ORANGE, 6)
            elif hover:
                pygame.draw.rect(surface, lighten(SAND, 0.4), r, border_radius=6)
            ty = r.centery - (len(lines) * (7 * scale + 3) - 3) // 2
            for line in lines:
                gfx.text(surface, line, r.x + 8, ty, scale, WHITE if active else shopfront.INK,
                         shadow=(0, 0, 0, 70) if active else None)
                ty += 7 * scale + 3
            if self.category_badge(c['id']) and not active:
                shopfront.badge(gfx, surface, (r.right - 9, r.centery), '')
            self.hit(r.clip(list_rect), (lambda cid=c['id']: self.set_category(cid)), tap=True)
        surface.set_clip(old)
        self.areas['rail'] = (list_rect, self.rail, 'y')
        field = pygame.Rect(rect.x + 6, rect.bottom - 74, rect.w - 12, 30)
        self.search_rect = field
        self.search.draw(gfx, surface, field, mouse)
        self.hit(field, self._focus_search)
        button = pygame.Rect(field.x, field.bottom + 6, field.w, 32)
        active = self.active_filters()
        gfx.button(surface, button, 'FILTERS', mouse, 'primary' if active else 'secondary', scale=2,
                   icon=shopfront.glyph('funnel', WHITE))
        self.hit(button, self.open_filters)
        if active:
            shopfront.badge(gfx, surface, (button.right - 3, button.y + 2), str(active), GREEN)

    # -- grid ------------------------------------------------------------------------------------------------
    def grid_columns(self, width):
        cols = max(1, (width + GAP) // (CARD_MIN + GAP))
        if cols == 1 and width >= 2 * 132 + GAP:
            cols = 2
        return cols

    def grid_cells(self, entries, width):
        """(header or None, [rect of each entry relative to the top of the scrolled content], content height)"""
        cols = self.grid_columns(width)
        cw = (width - GAP * (cols - 1)) // cols
        header = self.grid_header(width)
        y = TOP_ROOM + (header[0] + GAP if header else 0)
        cells = []
        first = 0
        if entries and self.has_spotlight(entries) and width >= 296:
            cells.append(pygame.Rect(0, y, width, HERO_H))
            y += HERO_H + GAP
            first = 1
        for i in range(len(entries) - first):
            row, col = divmod(i, cols)
            cells.append(pygame.Rect(col * (cw + GAP), y + row * (CARD_H + GAP), cw, CARD_H))
        content = (cells[-1].bottom + 6) if cells else y
        return header, cells, content

    def draw_grid(self, surface, rect, entries, mouse):
        gfx, cfg = self.gfx, self.shop.config
        wide = self.ctx.size()[0] >= WIDE_AT
        if wide:
            plate(surface, rect, SAND, DARK, 9)
        area = rect.inflate(-12, -12) if wide else rect
        header, cells, content = self.grid_cells(entries, area.w)
        self.grid.set_sizes(content, area.h)
        if self._reveal_pending:
            for e, cell in zip(entries, cells):
                if self.entry_key(e) == self.selected:
                    self.grid.reveal(cell.y, cell.bottom)
            self._reveal_pending = False
        scroll = int(self.grid.pos)
        old = surface.get_clip()
        surface.set_clip(area.clip(old))
        if header:
            head = pygame.Rect(area.x, area.y + TOP_ROOM - scroll, area.w, header[0])
            if head.bottom > area.y:
                header[1](surface, head, mouse)
        if not entries:
            top = area.y + TOP_ROOM - scroll + (header[0] + GAP if header else 0)
            self.draw_empty(surface, pygame.Rect(area.x, top, area.w, 140))
        for i, (e, cell) in enumerate(zip(entries, cells)):
            r = cell.move(area.x, area.y - scroll)
            if r.bottom < area.y or r.y > area.bottom:
                continue
            hovered = r.collidepoint(mouse) and area.collidepoint(mouse) and self.modal is None
            draw_card(gfx, self.icons, cfg, surface, r, self.card_view(e), self.entry_key(e) == self.selected, hovered,
                      self.t, hero=cell.h == HERO_H)
            self.hit(r.clip(area), (lambda en=e: self.select(en)), tap=True)
        surface.set_clip(old)
        self.areas['grid'] = (area, self.grid, 'y')
        if content > area.h:                       # scroll bar
            bar_h = max(24, int(area.h * area.h / float(content)))
            by = area.y + int((area.h - bar_h) * (self.grid.pos / max(1.0, self.grid.max)))
            pygame.draw.rect(surface, DARK, (area.right + 1, by, 5, bar_h), border_radius=2)
            pygame.draw.rect(surface, GOLD, (area.right + 2, by + 1, 3, bar_h - 2), border_radius=1)

    _reveal_pending = False

    def draw_empty(self, surface, area):
        gfx = self.gfx
        lines = gfx.wrap(self.empty_message(), area.w - 40, 2, 7)
        box = pygame.Rect(area.x + 4, area.y + 10, area.w - 8, 62 + len(lines) * 19)
        plate(surface, box, CREAM, DARK, 10)
        lens = shopfront.glyph('lens', (150, 120, 140), 4)
        surface.blit(lens, lens.get_rect(midtop=(box.centerx, box.y + 12)))
        for i, line in enumerate(lines):
            gfx.text(surface, line, box.centerx, box.y + 50 + i * 19, 2, shopfront.INK, anchor='tc')

    def empty_message(self):
        return 'NOTHING HERE YET'

    # -- detail ----------------------------------------------------------------------------------------------
    def draw_detail(self, surface, rect, entry, mouse, compact_back=False):
        gfx, cfg = self.gfx, self.shop.config
        plate(surface, rect, SAND, DARK, 10)
        if entry is None:
            gfx.text(surface, 'SELECT AN ITEM', rect.centerx, rect.centery,
                     shopfront.fit_scale(gfx, 'SELECT AN ITEM', rect.w - 16), shopfront.MUTED, anchor='mc')
            return
        dv = self.detail_view(entry)
        inner = rect.inflate(-16, -16)
        y = inner.y
        if compact_back:
            back = pygame.Rect(inner.x, y, 92, 30)
            gfx.button(surface, back, '< LIST', mouse, 'secondary', scale=2)
            self.hit(back, self.close_detail)
            title = self.category_label()
            gfx.text(surface, title, inner.right - 2, back.centery,
                     shopfront.fit_scale(gfx, title, inner.w - back.w - 16), shopfront.MUTED, anchor='mr')
            y += 38
        ph = max(108, min(170, int(rect.h * 0.29)))
        scene_rect = pygame.Rect(inner.x + 3, y + 1, inner.w - 6, ph)
        loadout = self.preview.loadout(dv.extra_ids)
        rarity = cfg.rarity_color(dv.rarity)
        self.scene.draw(surface, scene_rect, loadout, 1 / 60.0 if self._dt is None else self._dt, dv.demo)
        pygame.draw.rect(surface, DARK, scene_rect.inflate(8, 8), 2, border_radius=9)
        pygame.draw.rect(surface, rarity, scene_rect.inflate(4, 4), 3, border_radius=7)
        if self.preview.pinned:
            shopfront.ribbon(gfx, surface, scene_rect.right - 4, scene_rect.y + 5, 'PINNED %d' % len(self.preview.pinned),
                             PLUM, 2, 'r')
        y = scene_rect.bottom + 8
        # buttons first (fixed at the bottom)
        rows = min(len(dv.buttons), 2) if len(dv.buttons) != 2 else 1
        btn_h = 38
        rows_h = btn_h * rows + 6 * max(0, rows - 1)
        btn_area = pygame.Rect(inner.x, inner.bottom - rows_h, inner.w, rows_h)
        text_rect = pygame.Rect(inner.x + 8, y + 9, inner.w - 16, max(10, btn_area.y - 17 - y))
        self._draw_detail_text(surface, text_rect, dv, entry, mouse)
        self._draw_buttons(surface, btn_area, dv.buttons, mouse)

    def category_label(self):
        for c in self.categories():
            if c['id'] == self.cat:
                return c['label']
        return ''

    _dt = None

    def _draw_buttons(self, surface, area, buttons, mouse):
        gfx = self.gfx
        if not buttons:
            return
        h = 38
        if len(buttons) == 1:
            slots = [(pygame.Rect(area.x, area.y, area.w, h), buttons[0])]
        elif len(buttons) == 2:
            half = (area.w - 6) // 2
            slots = [(pygame.Rect(area.x, area.y, half, h), buttons[0]),
                     (pygame.Rect(area.x + half + 6, area.y, area.w - half - 6, h), buttons[1])]
        else:   # 3: big primary on the first row, two below
            slots = [(pygame.Rect(area.x, area.y, area.w, h), buttons[0])]
            half = (area.w - 6) // 2
            slots.append((pygame.Rect(area.x, area.y + h + 6, half, h), buttons[1]))
            slots.append((pygame.Rect(area.x + half + 6, area.y + h + 6, area.w - half - 6, h), buttons[2]))
        for rect, (label, kind, enabled, fn) in slots:
            gfx.button(surface, rect, label, mouse, kind, enabled=enabled,
                       scale=shopfront.fit_scale(gfx, label, rect.w - 14))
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
        well = pygame.Rect(rect.x - 9, rect.y - 9, rect.w + 18, min(rect.h, surf.get_height()) + 17)   # hugs the text
        rarity = self.shop.config.rarity_color(dv.rarity)
        pygame.draw.rect(surface, CREAM, well, border_radius=8)
        pygame.draw.rect(surface, darken(SAND, 0.2), well, 2, border_radius=8)
        surface.fill(rarity, (well.x + 9, well.y + 1, well.w - 18, 4))
        old = surface.get_clip()
        surface.set_clip(rect.clip(old))
        surface.blit(surf, (rect.x, rect.y - int(self.detail_scroll.pos)))
        surface.set_clip(old)
        self.areas['detail'] = (rect, self.detail_scroll, 'y')
        if surf.get_height() > rect.h:
            bar_h = max(18, int(rect.h * rect.h / float(surf.get_height())))
            by = rect.y + int((rect.h - bar_h) * (self.detail_scroll.pos / max(1.0, self.detail_scroll.max)))
            pygame.draw.rect(surface, DARK, (rect.right + 2, by, 4, bar_h), border_radius=2)

    def _render_detail(self, w, dv):
        """Draw the static part of the detail panel once (cached) onto its own surface."""
        gfx, cfg = self.gfx, self.shop.config
        surf = pygame.Surface((w, 1800), pygame.SRCALPHA)
        muted, ink = shopfront.MUTED, shopfront.INK
        line_h = 19

        def paragraph(text, color, y, max_lines, x=0, indent=0):
            for line in gfx.wrap(text, w - indent, 2, max_lines):
                gfx.text(surf, gfx.fit(line, w - indent, 2), x + indent, y, 2, color)
                y += line_h
            return y

        y = 1
        title = '???' if dv.mystery else dv.name
        lines, scale = shopfront.title_lines(gfx, title, w - 4, 3, 2)
        for line in lines:
            gfx.text(surf, line, 0, y, scale, ink)
            y += 7 * scale + 4
        y += 5
        rar = cfg.rarity_by_id.get(dv.rarity, {})
        pills = [(rar.get('label', ''), darken(tuple(rar.get('color', (150, 150, 150))), 0.18))]
        if dv.kind_label:
            pills.append((dv.kind_label, PLUM))
        pills += [(tag, shopfront.tag_color(tag)) for tag in dv.tags[:3]]
        x = 1
        for label, color in pills:
            if not label:
                continue
            size = shopfront.fit_scale(gfx, label, w - 16)
            width = gfx.width(label, size) + 12
            if x + width > w and x > 1:
                x, y = 1, y + 25
            shopfront.ribbon(gfx, surf, x, y, label, color, size)
            x += width + 7
        y += 30
        if dv.availability:
            y = paragraph(dv.availability, (56, 126, 52) if dv.availability_ok else RED, y, 4) + 4
        if dv.mystery:
            y = paragraph(dv.hint or 'A SECRET WAITS TO BE FOUND', (120, 80, 160), y, 5) + 6
        elif dv.description:
            y = paragraph(dv.description, ink, y, 8) + 6
        if dv.effect:
            y = paragraph(dv.effect, (56, 126, 52), y, 5) + 6

        def heading(text, y):
            gfx.text(surf, text, 0, y, 2, muted)
            surf.fill(darken(SAND, 0.12), (gfx.width(text, 2) + 8, y + 7, max(0, w - gfx.width(text, 2) - 10), 2))
            return y + 23

        if dv.includes:
            y = heading('INCLUDES', y + 2)
            for item, qty, owned, price in dv.includes:
                small = pygame.transform.scale(self.icons.icon(item), (30, 30))
                surf.blit(small, (0, y - 3))
                name = item.name + (' X%d' % qty if qty > 1 else '')
                shown = gfx.wrap(name, w - 36, 2, 2)
                for line in shown:
                    gfx.text(surf, gfx.fit(line, w - 36, 2), 36, y + 2, 2, muted if owned else ink)
                    y += line_h
                if owned:
                    gfx.text(surf, 'OWNED', w - 2, y + 2, 2, (56, 126, 52), anchor='tr')
                else:
                    gfx.price_line(surf, w - 2, y + 9, price, cfg, None, 2, 'r', ink)
                y += line_h + 8
            if dv.savings:
                y = paragraph(dv.savings, (56, 126, 52), y, 2) + 4
        if dv.conditions:
            y = heading('TO UNLOCK', y + 2)
            for text, met in dv.conditions:
                if met:
                    surf.blit(shopfront.glyph('check', (56, 126, 52)), (0, y))
                else:
                    surf.blit(shopfront.glyph('lock', (170, 70, 60)), (0, y))
                y = paragraph(text, ink if met else (132, 56, 52), y, 3, indent=24) + 5
        if dv.progress:
            label, have, need = dv.progress
            y = paragraph(label, ink, y + 2, 2)
            count = '%d / %d' % (have, need)
            bar = pygame.Rect(0, y + 1, max(40, w - gfx.width(count, 2) - 10), 16)
            gfx.bar(surf, bar, have / float(max(1, need)), GOLD)
            gfx.text(surf, count, w - 2, bar.centery, 2, ink, anchor='mr')
            y += 27
        if dv.price:
            y = heading('PRICE', y + 2)
            if dv.discount and dv.base_price:
                gfx.text(surf, 'WAS', 0, y + 2, 2, muted)
                width = gfx.price_line(surf, gfx.width('WAS', 2) + 10, y + 9, dv.base_price, cfg, None, 2, 'l', muted)
                surf.fill(RED, (gfx.width('WAS', 2) + 8, y + 8, width + 4, 2))
                y += 26
            gfx.price_line(surf, 0, y + 9, dv.price, cfg, dv.have, 2, 'l', ink)
            y += 27
        if dv.facts:
            y += 4
        for label, value in dv.facts:
            gfx.text(surf, label, 0, y, 2, muted)
            if gfx.width(label, 2) + gfx.width(value, 2) + 12 <= w:
                gfx.text(surf, value, w - 2, y, 2, ink, anchor='tr')
                y += line_h + 3
            else:
                y = paragraph(value, ink, y + line_h, 3) + 3
        return surf.subsurface((0, 0, w, min(1800, y + 3))).copy()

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
        if self.search_rect is not None and self.search_rect.collidepoint(pos):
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
                ar[1].wheel(dy, 64 if ar[2] == 'y' else 80)
                return
        if 'grid' in self.areas and not self.detail_open:
            self.areas['grid'][1].wheel(dy, 64)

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
            self.grid.wheel(1 if key == pygame.K_PAGEUP else -1, 300)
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
        """Arrows follow what is on screen: left / right in reading order, up / down to the nearest card."""
        entries = self._current_entries()
        if not entries:
            return True
        width = self.areas['grid'][0].w if 'grid' in self.areas else 2 * CARD_MIN + GAP
        _header, cells, _content = self.grid_cells(entries, width)
        index = next((i for i, e in enumerate(entries) if self.entry_key(e) == self.selected), -1)
        new = max(0, index)
        if index >= 0:
            if key == pygame.K_LEFT:
                new = max(0, index - 1)
            elif key == pygame.K_RIGHT:
                new = min(len(entries) - 1, index + 1)
            else:
                rows = sorted(set(c.y for c in cells))
                row = rows.index(cells[index].y) + (1 if key == pygame.K_DOWN else -1)
                if 0 <= row < len(rows):
                    new = min((i for i, c in enumerate(cells) if c.y == rows[row]),
                              key=lambda i: abs(cells[i].centerx - cells[index].centerx))
        self._reveal_pending = True
        self.select(entries[new], open_detail=False)
        return True
