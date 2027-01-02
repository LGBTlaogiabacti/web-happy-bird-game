"""Pre-run Gameplay Items selection and the compact loadout strip of the waiting screen (v2.6.0).

Only owned passive / consumable items that the current mode implements are listed (GameplayItemManager
decides, from item metadata). Cosmetics never appear. Selecting never buys or consumes anything: a
consumable is spent by GameplayItemManager.begin_run() when a run really starts.
"""
import pygame

from systems.ui.style import backdrop, ornament, plate
from systems.ui.theme import CREAM, DARK, GREEN, ORANGE, SAND, WHITE

ROW_H = 66
GAP = 6


class LoadoutScreen(object):
    def __init__(self, bridge):
        self.bridge = bridge                 # ShopBridge: .shop (ShopManager), .ui (gfx, icons), .game
        self.sel = 0
        self.scroll = 0
        self.message = ''

    # -- data -------------------------------------------------------------------------------------
    def entries(self):
        g = self.bridge.game
        return self.bridge.shop.gameplay.loadout_entries(g.mode.id)

    def open(self):
        self.sel, self.scroll, self.message = 0, 0, ''

    # -- layout -----------------------------------------------------------------------------------
    def layout(self):
        d = self.bridge.game.disp
        width = min(d.width - 24, 460)
        x = (d.width - width) // 2
        height = d.height - self.bridge.game.notice_inset()     # a notification never covers the buttons
        view = pygame.Rect(x, 82, width, max(ROW_H, height - 82 - 92))
        bw = (width - 10) // 3
        back = pygame.Rect(x, height - 46, bw, 34)
        confirm = pygame.Rect(back.right + 10, back.y, width - bw - 10, 34)
        return {'view': view, 'back': back, 'confirm': confirm}

    def rows(self):
        view = self.layout()['view']
        return [(e, pygame.Rect(view.x, view.y + i * (ROW_H + GAP) - self.scroll, view.w, ROW_H))
                for i, e in enumerate(self.entries())]

    def max_scroll(self):
        return max(0, len(self.entries()) * (ROW_H + GAP) - GAP - self.layout()['view'].h)

    def scroll_by(self, dy):
        self.scroll = max(0, min(self.max_scroll(), self.scroll + dy))

    # -- actions ----------------------------------------------------------------------------------
    def toggle(self, index):
        entries = self.entries()
        if not 0 <= index < len(entries):
            return
        self.sel = index
        ok, self.message = self.bridge.shop.gameplay.toggle_loadout(entries[index]['item'].id)
        self.bridge.ui.gfx.play('equip' if ok else 'deny')

    def reveal(self):
        view = self.layout()['view']
        top = self.sel * (ROW_H + GAP)
        if top < self.scroll:
            self.scroll = top
        elif top + ROW_H > self.scroll + view.h:
            self.scroll = top + ROW_H - view.h
        self.scroll = max(0, min(self.max_scroll(), self.scroll))

    def on_key(self, key):
        """Returns 'confirm', 'back' or None."""
        count = len(self.entries())
        if key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            return 'back'
        if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            return 'confirm'
        if key in (pygame.K_UP, pygame.K_DOWN) and count:
            self.sel = (self.sel + (1 if key == pygame.K_DOWN else -1)) % count
            self.reveal()
        elif key == pygame.K_SPACE:
            if count:
                self.toggle(self.sel)
            else:
                return 'confirm'
        return None

    def on_click(self, pos):
        lay = self.layout()
        if lay['confirm'].collidepoint(pos):
            return 'confirm'
        if lay['back'].collidepoint(pos):
            return 'back'
        if lay['view'].collidepoint(pos):
            for index, (_entry, rect) in enumerate(self.rows()):
                if rect.collidepoint(pos):
                    self.toggle(index)
        return None

    # -- drawing ----------------------------------------------------------------------------------
    def draw(self, surface):
        g, gfx = self.bridge.game, self.bridge.ui.gfx
        d, lay = g.disp, self.layout()
        mouse = pygame.mouse.get_pos()
        entries = self.entries()
        self.scroll = max(0, min(self.max_scroll(), self.scroll))
        backdrop(surface, 190)
        g.draw_screen_title(surface, 'GAMEPLAY ITEMS', ornament=False)
        ornament(surface, d.width // 2, 58, min(130, d.width // 3))
        mgr = self.bridge.shop.gameplay
        counts = 'PASSIVES %d/%d   CONSUMABLES %d/%d' % (
            sum(1 for e in entries if e['selected'] and e['item'].type == 'passive'), mgr.passive_capacity(),
            sum(1 for e in entries if e['selected'] and e['item'].type == 'consumable'), mgr.max_armed)
        gfx.text(surface, counts, d.width // 2, 73, 1, WHITE, outline=DARK, anchor='mc')
        view = lay['view']
        if not entries:
            card = pygame.Rect(view.x, view.y + 8, view.w, 184)
            plate(surface, card, SAND, DARK, 10)
            for i in range(3):                            # three empty slots, waiting for items
                slot = pygame.Rect(0, card.y + 18, 46, 46)
                slot.centerx = card.centerx + (i - 1) * 60
                pygame.draw.rect(surface, (176, 168, 108), slot, border_radius=9)
                pygame.draw.rect(surface, CREAM, slot.inflate(-4, -4), border_radius=7)
                surface.fill((176, 168, 108), (slot.centerx - 9, slot.centery - 2, 18, 4))
                surface.fill((176, 168, 108), (slot.centerx - 2, slot.centery - 9, 4, 18))
            gfx.text(surface, 'NO ITEMS YET', card.centerx, card.y + 92, 2, DARK, anchor='mc')
            for i, line in enumerate(('NO GAMEPLAY ITEMS OWNED YET.', 'BUY SOME IN THE SHOP (B).',
                                      'YOU CAN STILL PLAY NORMALLY.')):
                gfx.text(surface, line, card.centerx, card.y + 120 + i * 18, 1, DARK, anchor='mc')
        surface.set_clip(view)
        for index, (entry, rect) in enumerate(self.rows()):
            if rect.bottom < view.top or rect.top > view.bottom:
                continue
            item, chosen = entry['item'], entry['selected']
            gfx.panel(surface, rect, (214, 240, 190) if chosen else SAND,
                      ORANGE if index == self.sel else DARK, radius=7, width=3 if index == self.sel else 2)
            icon = self.bridge.ui.icons.icon(item)
            icon = pygame.transform.smoothscale(icon.convert_alpha(), (40, 40))
            surface.blit(icon, (rect.x + 8, rect.y + 13))
            left = rect.x + 56
            text_w = rect.w - 56 - 34
            gfx.text(surface, gfx.fit(item.name.upper(), text_w, 2), left, rect.y + 7, 2, DARK)
            for i, line in enumerate(gfx.wrap(item.description.replace(' Power-Up Mode only.', ''), text_w, 1, 2)):
                gfx.text(surface, line, left, rect.y + 27 + i * 10, 1, DARK)
            status = ('PASSIVE - PERMANENT' if item.type == 'passive'
                      else 'OWNED X%d - USES 1 PER RUN' % entry['qty'])
            gfx.text(surface, status, left, rect.bottom - 13, 1, (150, 70, 40))
            box = pygame.Rect(rect.right - 30, rect.y + 21, 22, 22)
            gfx.panel(surface, box, GREEN if chosen else CREAM)
            if chosen:
                pygame.draw.lines(surface, WHITE, False,
                                  [(box.x + 5, box.y + 11), (box.x + 9, box.y + 16), (box.x + 17, box.y + 6)], 3)
        surface.set_clip(None)
        if self.message:
            gfx.text(surface, gfx.fit(self.message, d.width - 20, 1), d.width // 2, lay['back'].y - 16, 1,
                     (255, 236, 160), outline=DARK, anchor='mc')
        gfx.button(surface, lay['back'], 'BACK', mouse, kind='secondary', scale=2)
        gfx.button(surface, lay['confirm'], 'CONFIRM' if entries else 'CONTINUE', mouse, kind='good', scale=2)

    # -- waiting screen ---------------------------------------------------------------------------
    def strip_rect(self):
        d = self.bridge.game.disp
        width = min(d.width - 104, 360)       # clear of the two bottom-corner hotspots
        return pygame.Rect((d.width - width) // 2, d.ground_y + 50, width, 30)      # on the ground, under the coins

    def draw_strip(self, surface):
        gfx, rect = self.bridge.ui.gfx, self.strip_rect()
        chosen = [e for e in self.entries() if e['selected']]
        gfx.panel(surface, rect, SAND, DARK, radius=7)
        gfx.text(surface, 'ITEMS', rect.x + 8, rect.centery, 1, (150, 70, 40), anchor='ml')
        gfx.text(surface, 'L', rect.right - 10, rect.centery, 1, DARK, anchor='mr')
        if not chosen:
            gfx.text(surface, 'NONE SELECTED', rect.centerx, rect.centery, 1, DARK, anchor='mc')
            return
        x = rect.x + 46
        step = min(44, (rect.w - 66) // len(chosen))
        for entry in chosen:                                  # at most 3 passives + 3 consumables
            icon = self.bridge.ui.icons.icon(entry['item']).convert_alpha()
            surface.blit(pygame.transform.smoothscale(icon, (24, 24)), (x, rect.y + 3))
            if entry['item'].type == 'consumable':
                gfx.text(surface, 'X%d' % entry['qty'], x + 23, rect.bottom - 9, 1, DARK)
            x += step
        hover = rect.collidepoint(pygame.mouse.get_pos())
        if hover:
            names = ', '.join(e['item'].name.upper() for e in chosen)
            g = self.bridge.game
            busy = g.toast is not None or g.profile_ui.banner is not None or g.weather.note is not None
            gfx.text(surface, gfx.fit(names, g.disp.width - 16, 1), rect.centerx, rect.y - 9 if busy else rect.bottom + 9, 1,
                     WHITE, outline=DARK, anchor='mc')
