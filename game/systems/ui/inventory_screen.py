"""The Inventory screen: everything the player owns, with equip / unequip / arm actions."""
import datetime

import pygame

from systems.ui.browser import BrowserScreen, DetailView
from systems.ui.item_card import CardView
from systems.ui.theme import DARK, GREEN, PLUM

SORTS = (('rarity', 'RARITY'), ('date', 'NEWEST'), ('name', 'A-Z'))


class InventoryScreen(BrowserScreen):
    TITLE = 'INVENTORY'
    SWITCH_LABEL = 'SHOP'

    def __init__(self, ctx):
        BrowserScreen.__init__(self, ctx)
        self.sort_i = 0
        self.descending = True
        self.search_rect = None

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
        elif e.item.stackable:
            cv.status, cv.status_color = 'X%d' % e.qty, DARK
        else:
            cv.status, cv.status_color = e.item.group.upper() if e.item.group else '', PLUM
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
            dv.buttons.append(('REMOVE' if e.armed else 'USE NEXT RUN', 'secondary' if e.armed else 'good', True,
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

    def draw_filters(self, surface, rect, mouse, compact):
        gfx, cfg = self.gfx, self.shop.config
        if compact:
            s_rect = pygame.Rect(rect.x, rect.y, 150, 20)
            bw = (rect.w - 150 - 8) // 2
            b1 = pygame.Rect(s_rect.right + 4, rect.y, bw, 20)
            b2 = pygame.Rect(b1.right + 4, rect.y, rect.right - b1.right - 4, 20)
            b3 = pygame.Rect(rect.x, rect.y + 24, rect.w, 20)
        else:
            s_rect = pygame.Rect(rect.x, rect.y, rect.w, 20)
            b1 = pygame.Rect(rect.x, rect.y + 24, rect.w, 20)
            b2 = pygame.Rect(rect.x, rect.y + 48, rect.w, 20)
            b3 = pygame.Rect(rect.x, rect.y + 72, rect.w, 20)
        self.search_rect = s_rect
        self.search.draw(gfx, surface, s_rect, mouse)
        self.hit(s_rect, self._focus)
        gfx.button(surface, b1, 'SORT ' + SORTS[self.sort_i][1], mouse, 'chip')
        self.hit(b1, self.cycle_sort)
        rl = 'ANY' if self.rarity == 'any' else cfg.rarity_by_id.get(self.rarity, {}).get('label', '?')
        gfx.button(surface, b2, 'RARITY ' + rl, mouse, 'chip')
        self.hit(b2, self.cycle_rarity)
        gfx.button(surface, b3, 'ORDER: HIGH TO LOW' if self.descending else 'ORDER: LOW TO HIGH', mouse, 'chip')
        self.hit(b3, self.toggle_order)

    def rail_filters_height(self):
        return 96

    def _focus(self):
        self.search.focused = True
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
