"""The Inventory screen: everything the player owns, with equip / unequip / arm actions."""
import datetime

import pygame

from systems.ui import shopfront
from systems.ui.browser import BrowserScreen, DetailView
from systems.ui.item_card import CardView
from systems.ui.style import plate
from systems.ui.theme import CREAM, DARK, GOLD, GREEN, darken

SORTS = (('rarity', 'RARITY'), ('date', 'NEWEST'), ('name', 'A-Z'))


class InventoryScreen(BrowserScreen):
    TITLE = 'INVENTORY'
    SWITCH_LABEL = 'SHOP'
    THEME = 'inventory'

    def __init__(self, ctx):
        BrowserScreen.__init__(self, ctx)
        self.sort_i = 0
        self.descending = True

    def categories(self):
        return self.shop.inventory_service.groups()

    def revision(self):
        return (self.shop.catalog.revision, self.shop.store.commits)

    def filter_state(self):
        return (self.sort_i, self.descending)

    def entries(self):
        return self.shop.inventory_service.list(self.cat, self.search.text, SORTS[self.sort_i][0], self.descending, self.rarity)

    def entry_key(self, e):
        return e.id

    def on_open(self):
        self.shop.catalog.invalidate()

    def empty_message(self):
        if self.search.text or self.rarity != 'any':
            return 'NO ITEMS MATCH YOUR FILTERS'
        if self.cat == 'equipped':
            return 'NOTHING EQUIPPED YET. OPEN AN ITEM AND TAP EQUIP'
        return 'NOTHING HERE YET. VISIT THE SHOP OR CLAIM A DAILY REWARD'

    def card_view(self, e):
        cv = CardView(e.id, e.name, e.rarity)
        cv.item = e.item
        cv.qty = e.qty if e.item.stackable else 0
        cv.equipped = e.equipped or e.armed
        if e.armed:
            cv.status, cv.status_color = 'READY FOR RUN', GREEN
        elif e.equipped:
            cv.status, cv.status_color = 'EQUIPPED', GREEN
        else:                                   # nothing to report: the plate says how rare it is
            rarity = self.shop.config.rarity_by_id.get(e.rarity, {})
            cv.status = rarity.get('label', '')
            cv.status_color = darken(tuple(rarity.get('color', (150, 150, 150))), 0.14)
        return cv

    def detail_view(self, e):
        cfg = self.shop.config
        item = e.item
        dv = DetailView(item.name, item.rarity)
        dv.kind_label = cfg.item_categories.get(item.category, {}).get('label', '')
        dv.description = item.description
        dv.icon_item = item
        if item.effect:
            from systems.items.item_effects import describe_effect
            dv.effect = describe_effect(item.effect)
        dv.extra_ids = (item.id,) if item.is_cosmetic else ()
        dv.demo = item if item.is_gameplay else None
        if item.is_gameplay:
            dv.availability = 'WORKS IN: ' + ', '.join(m.upper() for m in item.modes)
        if item.stackable:
            dv.facts.append(('QUANTITY', '%d OF %d' % (e.qty, item.max_stack)))
        dv.facts.append(('SOURCE', e.source_text))
        if e.acquired:
            try:
                dv.facts.append(('ACQUIRED', datetime.datetime.fromtimestamp(e.acquired).strftime('%Y-%m-%d')))
            except (ValueError, OverflowError, OSError):
                pass
        if item.is_gameplay and e.armed:
            dv.facts.append(('NEXT RUN', 'WILL BE USED'))
        # actions
        if item.type == 'consumable':
            dv.buttons.append(('REMOVE' if e.armed else 'USE IN RUNS', 'secondary' if e.armed else 'good', True,
                               lambda: self.arm_toggle(item.id)))
        elif item.equippable:
            dv.buttons.append(('UNEQUIP' if e.equipped else 'EQUIP', 'secondary' if e.equipped else 'good', True,
                               lambda: self.equip_toggle(item.id)))
        else:
            dv.buttons.append(('NO ACTION', 'secondary', False, lambda: None))
        if item.is_cosmetic:
            pinned = item.id in self.preview.pinned
            dv.buttons.append(('UNPIN' if pinned else 'PIN', 'chip', True, lambda: self._pin(item.id)))
            dv.buttons.append(('CLEAR', 'chip', bool(self.preview.pinned), self._clear))
        return dv

    def _pin(self, item_id):
        self.preview.toggle_pin(item_id)
        self._detail_key = None
        self.gfx.play('click')

    def _clear(self):
        self.preview.clear()
        self._detail_key = None
        self.gfx.play('click')

    # -- showcase: the bird as it is dressed now, and how much of the collection is owned ----------------------
    def grid_header(self, width):
        if self.cat != 'all' or self.search.text or self.rarity != 'any':
            return None
        return 134, self._draw_showcase

    def collection(self):
        """(cosmetics owned, cosmetics that exist) - the same count the Player Profile shows."""
        owned = sum(1 for i in self.shop.inventory.owned_items() if i is not None and i.is_cosmetic)
        return owned, sum(1 for i in self.shop.items.all() if i.is_cosmetic)

    def _draw_showcase(self, surface, rect, mouse):
        gfx = self.gfx
        plate(surface, rect, CREAM, DARK, 10)
        view = pygame.Rect(rect.x + 8, rect.y + 8, int(rect.w * 0.45), rect.h - 16)
        old = surface.get_clip()
        self.scene.draw(surface, view, self.preview.actual_loadout(), 1 / 60.0 if self._dt is None else self._dt)
        surface.set_clip(old)
        pygame.draw.rect(surface, GOLD, view.inflate(4, 4), 2, border_radius=6)
        right = pygame.Rect(view.right + 12, rect.y + 10, rect.right - view.right - 22, rect.h - 20)
        heading = 'YOUR BIRD'
        gfx.text(surface, heading, right.x, right.y, shopfront.fit_scale(gfx, heading, right.w), shopfront.INK)
        y = right.y + 21
        worn = self.shop.equipment.equipped('bird_skin')
        item = self.shop.items.get(worn[0]) if worn else None
        if item is not None:
            lines, scale = shopfront.title_lines(gfx, item.name, right.w, 2, 2)
            for line in lines:
                gfx.text(surface, line, right.x, y, scale, (196, 96, 30))
                y += 7 * scale + 4
        owned, total = self.collection()
        bar = pygame.Rect(right.x, right.bottom - 16, right.w, 16)
        label = 'COLLECTED'
        count = '%d/%d' % (owned, total)
        gfx.text(surface, count, right.x, bar.y - 20, 2, shopfront.INK)
        if gfx.width(count, 2) + 8 + gfx.width(label) <= right.w:
            gfx.text(surface, label, right.right, bar.y - 13, 1, shopfront.MUTED, anchor='tr')
        gfx.bar(surface, bar, owned / float(max(1, total)), GOLD)

    # -- filters ---------------------------------------------------------------------------------------------
    def filter_rows(self):
        cfg = self.shop.config
        rarity = 'ANY' if self.rarity == 'any' else cfg.rarity_by_id.get(self.rarity, {}).get('label', '?')
        return [('SORT', SORTS[self.sort_i][1], None, self.cycle_sort),
                ('RARITY', rarity, None, self.cycle_rarity),
                ('ORDER', 'HIGH TO LOW' if self.descending else 'LOW TO HIGH', None, self.toggle_order)]

    def active_filters(self):
        return sum((self.sort_i != 0, self.rarity != 'any', not self.descending))

    def reset_filters(self):
        self.sort_i, self.rarity, self.descending = 0, 'any', True
        self.gfx.play('click')

    def cycle_sort(self):
        self.sort_i = (self.sort_i + 1) % len(SORTS)
        self.gfx.play('click')

    def cycle_rarity(self):
        ids = ['any'] + self.shop.config.rarity_order
        self.rarity = ids[(ids.index(self.rarity) + 1) % len(ids)] if self.rarity in ids else 'any'
        self.gfx.play('click')

    def toggle_order(self):
        self.descending = not self.descending
        self.gfx.play('click')
