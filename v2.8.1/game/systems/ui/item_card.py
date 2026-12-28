"""One grid card: icon, name, price or status. Drawing only; the data comes in as a CardView."""
import pygame

from systems.ui.theme import CREAM, DARK, GOLD, GREEN, GREEN_LIGHT, GREY, ORANGE, PLUM, RED, SAND, WHITE, darken, lighten

CARD_W, CARD_H = 122, 98


class CardView(object):
    """What a card shows. Built by the shop and inventory screens from their own entries."""
    __slots__ = ('key', 'name', 'rarity', 'item', 'bundle_items', 'price', 'status', 'status_color', 'tags',
                 'dim', 'mystery', 'qty', 'equipped', 'is_new', 'have')

    def __init__(self, key, name, rarity):
        self.key = key
        self.name = name
        self.rarity = rarity
        self.item = None             # Item whose icon is drawn
        self.bundle_items = ()       # for bundles: the Items shown as small icons
        self.price = None            # dict or None
        self.status = ''             # short text, drawn instead of the price when set
        self.status_color = DARK
        self.tags = []
        self.dim = False
        self.mystery = False
        self.qty = 0
        self.equipped = False
        self.is_new = False
        self.have = None             # balances used to colour unaffordable prices red


_small_cache = {}


def _small(icon, size):
    key = (id(icon), size)
    s = _small_cache.get(key)
    if s is None:
        s = pygame.transform.scale(icon, (size, size))
        if len(_small_cache) > 300:
            _small_cache.clear()
        _small_cache[key] = s
    return s


def _mix(a, b, k):
    return tuple(int(x + (y - x) * k) for x, y in zip(a[:3], b[:3]))


def draw_card(gfx, icons, config, surface, rect, cv, selected, hovered, t):
    r = pygame.Rect(rect)
    rarity = config.rarity_color(cv.rarity)
    lift = -2 if hovered and not selected else 0
    box = r.move(0, lift)
    pygame.draw.rect(surface, DARK, box.move(0, 2), border_radius=6)
    border = ORANGE if selected else DARK
    pygame.draw.rect(surface, border, box, border_radius=6)
    inner = box.inflate(-4 if not selected else -6, -4 if not selected else -6)
    fill = lighten(SAND, 0.25) if (hovered or selected) else SAND
    pygame.draw.rect(surface, fill, inner, border_radius=5)
    # rarity wash behind the art (deepest at the top), then the strip
    band = (box.y + 66 - inner.y) // 4
    for i in range(4):
        surface.fill(_mix(rarity, fill, 0.55 + 0.13 * i), (inner.x + 1, inner.y + 4 + i * band, inner.w - 2, band))
    pygame.draw.rect(surface, rarity, (inner.x, inner.y, inner.w, 4), border_top_left_radius=5, border_top_right_radius=5)
    # icon
    icon_rect = pygame.Rect(0, 0, 40, 40)
    icon_rect.midtop = (box.centerx, box.y + 9)
    # a soft rarity-tinted pedestal gives every item the same stage; a shelf line separates name and price
    pygame.draw.circle(surface, lighten(rarity, 0.62), icon_rect.center, 24)
    pygame.draw.circle(surface, lighten(rarity, 0.3), icon_rect.center, 24, 2)
    surface.fill(darken(SAND, 0.13), (inner.x + 6, box.y + 66, inner.w - 12, 1))
    if selected:
        pygame.draw.rect(surface, GOLD, box.inflate(-2, -2), 1, border_radius=6)
    elif hovered:
        pygame.draw.rect(surface, lighten(rarity, 0.25), box.inflate(2, 2), 2, border_radius=7)
    if cv.mystery:
        surface.blit(icons.mystery(), icon_rect)
    elif cv.bundle_items:
        items = cv.bundle_items[:3]
        step = 22
        x0 = box.centerx - (step * (len(items) - 1) + 28) // 2
        for i, it in enumerate(items):
            surface.blit(_small(icons.icon(it), 28), (x0 + i * step, icon_rect.y + 6 + (i % 2) * 3))
    elif cv.item is not None:
        surface.blit(icons.icon(cv.item), icon_rect)
    if cv.dim:
        veil = pygame.Surface(inner.size, pygame.SRCALPHA)
        veil.fill((60, 50, 70, 70))
        surface.blit(veil, inner.topleft)
    # name
    name = '???' if cv.mystery else cv.name
    gfx.text(surface, gfx.fit(name, inner.w - 6), box.centerx, box.y + 54, 1, DARK, anchor='tc')
    # price / status
    y = box.y + 76
    if cv.status:
        gfx.text(surface, gfx.fit(cv.status, inner.w - 6), box.centerx, y + 4, 1, cv.status_color, anchor='mc')
    elif cv.price:
        gfx.price_line(surface, box.centerx, y + 4, cv.price, config, cv.have, 1, 'c')
    if cv.qty > 1:
        gfx.pill(surface, inner.right - 2, inner.y + 7, 'X%d' % cv.qty, PLUM, WHITE, 1, 3, 'r')
    # tags (top left, stacked)
    ty = inner.y + 7
    for tag in cv.tags[:2]:
        color = RED if tag.startswith('-') else GREEN if tag.startswith('SAVE') else ORANGE if tag in ('NEW', 'EVENT') else PLUM
        gfx.pill(surface, inner.x + 2, ty, tag, color, WHITE, 1, 3)
        ty += 13
    if cv.equipped:
        gfx.pill(surface, inner.x + 2, inner.bottom - 15, 'WORN', GREEN, WHITE, 1, 3)
    if cv.is_new and not cv.mystery and 'NEW' not in cv.tags and int(t * 2) % 2 == 0:
        pygame.draw.circle(surface, RED, (inner.right - 7, inner.bottom - 7), 3)
