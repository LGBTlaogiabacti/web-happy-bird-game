"""The filter window of the Shop and the Inventory: one big row per filter. Changes apply at once."""
import pygame

from systems.ui import shopfront
from systems.ui.style import backdrop, ornament, plate, toggle
from systems.ui.theme import CREAM, DARK, ORANGE, SAND, WHITE

ROW_H = 40


class FilterSheet(object):
    def __init__(self, screen):
        self.screen = screen

    def draw(self, surface, mouse):
        s = self.screen
        gfx = s.gfx
        rows = s.filter_rows()
        W, H = s.usable(surface)
        pw = min(W - 16, 344)
        step = min(ROW_H + 6, max(30, (H - 16 - 112) // max(1, len(rows))))
        ph = 112 + step * len(rows)
        r = pygame.Rect((W - pw) // 2, max(8, (H - ph) // 2), pw, ph)
        backdrop(surface, 205)
        plate(surface, r, SAND, DARK, 12)
        gfx.text(surface, 'FILTERS', r.centerx, r.y + 11, 3, WHITE, outline=DARK, anchor='tc',
                 gradient=((255, 226, 92), (244, 128, 36)))
        ornament(surface, r.centerx, r.y + 46, pw // 2 - 24)
        y = r.y + 56
        for name, value, switch, callback in rows:
            row = pygame.Rect(r.x + 12, y, r.w - 24, step - 6)
            hover = row.collidepoint(mouse)
            shopfront.plate(surface, row, WHITE if hover else CREAM, 8)
            room = row.w - (70 if switch is not None else 24)
            scale = shopfront.fit_scale(gfx, name if value is None else name + '  ' + value, room)
            gfx.text(surface, name, row.x + 12, row.centery - 1, scale, shopfront.INK, anchor='ml')
            if switch is not None:
                toggle(surface, pygame.Rect(row.right - 56, row.centery - 11, 44, 22), 1.0 if switch else 0.0)
            else:
                gfx.text(surface, value, row.right - 12, row.centery - 1, scale, (196, 88, 30), anchor='mr')
            s.hit(row, callback, modal=True)
            y += step
        half = (r.w - 32) // 2
        reset = pygame.Rect(r.x + 12, r.bottom - 48, half, 36)
        done = pygame.Rect(reset.right + 8, reset.y, r.w - 32 - half, 36)
        active = s.active_filters()
        gfx.button(surface, reset, 'RESET', mouse, 'secondary', enabled=bool(active), scale=2)
        s.hit(reset, s.reset_filters, modal=True)
        gfx.button(surface, done, 'DONE', mouse, 'good', scale=2)
        s.hit(done, s.close_modal, modal=True)
