"""Grid cards: a large card (art on a rarity stage, name, price or state) and the wide "spotlight" card.
Drawing only; the data comes in as a CardView.

A card is rendered once into its own surface and reused until something it shows changes, so a full grid costs a
handful of blits per frame.
"""
import pygame

from systems.ui import shopfront
from systems.ui.theme import CREAM, DARK, GOLD, GREEN, GREY, ORANGE, PLUM, RED, SAND, WHITE, darken, lighten

CARD_W, CARD_H = 180, 170          # CARD_W is the smallest comfortable width; cards stretch to fill the row
HERO_H = 158
GAP = 8
_SHINE_SECONDS = 0.5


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


_small_cache = {}                    # rendered cards; the game clears it when downloaded content changes
_CARD_LIMIT = 40
_shine = {}                          # card key -> time the pointer arrived


def _signature(cv, config, w, h, selected, hero):
    price = tuple(cv.price.items()) if cv.price else None
    can_pay = None
    if cv.price:
        can_pay = tuple((cv.have or {}).get(c, 0) >= n for c, n in cv.price.items())
    return (cv.key, cv.name, cv.rarity, price, can_pay, cv.status, tuple(cv.status_color), tuple(cv.tags), cv.dim,
            cv.mystery, cv.qty, cv.equipped, cv.is_new, getattr(cv.item, 'revision', 0),
            tuple(i.id for i in cv.bundle_items), w, h, selected, hero)


def _art(icons, surface, cv, center, size=2):
    """The item (or the bundle's items) standing on the stage."""
    if cv.mystery:
        image = icons.mystery(size)
        surface.blit(image, image.get_rect(center=center))
    elif cv.bundle_items:
        items = cv.bundle_items[:3]
        step = 20 * size
        x = center[0] - step * (len(items) - 1) // 2
        for i, item in enumerate(items):
            image = icons.icon(item, size) if size > 1 else icons.icon(item)
            if len(items) > 1:
                image = pygame.transform.scale(image, (30 * size, 30 * size))
            surface.blit(image, image.get_rect(center=(x + i * step, center[1] + (6 if i % 2 else -3))))
    elif cv.item is not None:
        image = icons.icon(cv.item, size)
        surface.blit(image, image.get_rect(center=center))


def _footer(gfx, config, surface, rect, cv):
    """Price, or the state of the thing, as one wide plate."""
    r = pygame.Rect(rect)
    if cv.status:
        text = cv.status
        if text == 'LOCKED':
            shopfront.state_plate(gfx, surface, r, text, (112, 100, 116), 'lock')
        elif text in ('EQUIPPED', 'READY FOR RUN', 'WORN'):
            shopfront.state_plate(gfx, surface, r, text, GREEN, 'check')
        elif text in ('OWNED', 'COMPLETE', 'MAX OWNED'):
            shopfront.state_plate(gfx, surface, r, text, (96, 140, 96), 'check')
        else:
            muted = cv.status_color == PLUM or cv.status_color == DARK
            shopfront.state_plate(gfx, surface, r, text, (128, 104, 122) if muted else darken(cv.status_color, 0.08))
    elif cv.price:
        can = all((cv.have or {}).get(c, 0) >= n for c, n in cv.price.items()) if cv.have is not None else True
        shopfront.plate(surface, r, ORANGE if can else (116, 96, 116))
        shopfront.price_row(gfx, surface, (r.centerx, r.centery), cv.price, config, cv.have, r.w - 14)


def _frame(surface, box, rarity, selected):
    pygame.draw.rect(surface, (20, 18, 40, 150), box.move(0, 4), border_radius=10)
    pygame.draw.rect(surface, DARK, box, border_radius=10)
    pygame.draw.rect(surface, GOLD if selected else rarity, box.inflate(-4, -4), border_radius=8)
    inner = box.inflate(-10 if selected else -8, -10 if selected else -8)
    pygame.draw.rect(surface, CREAM, inner, border_radius=5)
    return box.inflate(-8, -8)


def _marks(gfx, surface, stage_rect, cv):
    """Tags, quantity, equipped check and the "new" dot, all on the stage."""
    y = stage_rect.y + 4
    for tag in cv.tags[:2]:
        r = shopfront.ribbon(gfx, surface, stage_rect.x + 4, y, shopfront.short_tag(tag), shopfront.tag_color(tag), 1 if y > stage_rect.y + 4 else 2)
        y = r.bottom + 4
    if cv.qty > 1:
        shopfront.ribbon(gfx, surface, stage_rect.right - 4, stage_rect.bottom - 24, 'X%d' % cv.qty, PLUM, 2, 'r')
    if cv.equipped:
        center = (stage_rect.right - 14, stage_rect.y + 14)
        pygame.draw.circle(surface, DARK, center, 12)
        pygame.draw.circle(surface, GREEN, center, 10)
        check = shopfront.glyph('check', WHITE)
        surface.blit(check, check.get_rect(center=center))
    elif cv.is_new and not cv.mystery and 'NEW' not in cv.tags:
        shopfront.ribbon(gfx, surface, stage_rect.right - 4, stage_rect.y + 4, 'NEW', ORANGE, 1, 'r')


def _render(gfx, icons, config, cv, w, h, selected):
    """A standard card, w x h plus 4 px of shadow."""
    image = pygame.Surface((w, h + 4), pygame.SRCALPHA)
    rarity = config.rarity_color(cv.rarity)
    inner = _frame(image, pygame.Rect(0, 0, w, h), rarity, selected)
    st = pygame.Rect(inner.x + 1, inner.y + 1, inner.w - 2, h - 80)
    image.blit(shopfront.stage(st.size, rarity, config.rarity_tier(cv.rarity)), st)
    image.fill(rarity, (inner.x + 1, st.bottom, inner.w - 2, 3))
    _art(icons, image, cv, (st.centerx, st.centery + 1))
    if cv.dim:
        veil = pygame.Surface(st.size, pygame.SRCALPHA)
        veil.fill((36, 30, 56, 96))
        image.blit(veil, st)
    _marks(gfx, image, st, cv)
    footer = pygame.Rect(inner.x + 2, inner.bottom - 31, inner.w - 4, 29)
    band = pygame.Rect(inner.x, st.bottom + 3, inner.w, footer.y - st.bottom - 3)
    name = '???' if cv.mystery else cv.name
    lines, scale = shopfront.title_lines(gfx, name, inner.w - 6, 2, 2)
    step = 7 * scale + 3
    y = band.centery - (len(lines) * step - 3) // 2
    for line in lines:
        gfx.text(image, line, inner.centerx, y, scale, shopfront.INK, anchor='tc')
        y += step
    _footer(gfx, config, image, footer, cv)
    return image


def _render_hero(gfx, icons, config, cv, w, h, selected, rarity_label):
    """The spotlight card: big art on the left, name and price on the right."""
    image = pygame.Surface((w, h + 4), pygame.SRCALPHA)
    rarity = config.rarity_color(cv.rarity)
    inner = _frame(image, pygame.Rect(0, 0, w, h), rarity, selected)
    st = pygame.Rect(inner.x + 1, inner.y + 1, int(inner.w * 0.44), inner.h - 2)
    image.blit(shopfront.stage(st.size, rarity, max(3, config.rarity_tier(cv.rarity))), st)
    image.fill(rarity, (st.right, inner.y, 3, inner.h))
    _art(icons, image, cv, (st.centerx, st.centery), 2 if cv.bundle_items else 3 if st.w >= 124 else 2)
    if cv.dim:
        veil = pygame.Surface(st.size, pygame.SRCALPHA)
        veil.fill((36, 30, 56, 96))
        image.blit(veil, st)
    _marks(gfx, image, st, cv)
    right = pygame.Rect(st.right + 9, inner.y + 6, inner.right - st.right - 15, inner.h - 10)
    star = shopfront.glyph('star', (214, 140, 30))
    image.blit(star, (right.x, right.y))
    gfx.text(image, 'SPOTLIGHT', right.x + star.get_width() + 5, right.y + 7, shopfront.fit_scale(gfx, 'SPOTLIGHT', right.w - 22),
             (196, 96, 30), anchor='ml')
    name = '???' if cv.mystery else cv.name
    lines, scale = shopfront.title_lines(gfx, name, right.w, 2, 3)
    y = right.y + 22
    for line in lines:
        gfx.text(image, line, right.x, y, scale, shopfront.INK)
        y += 7 * scale + 4
    if rarity_label:
        shopfront.ribbon(gfx, image, right.x + 1, y + 2, rarity_label, darken(rarity, 0.18),
                         shopfront.fit_scale(gfx, rarity_label, right.w - 14))
    footer = pygame.Rect(right.x - 2, right.bottom - 32, right.w + 2, 31)
    _footer(gfx, config, image, footer, cv)
    return image


def _cached(sig, build):
    image = _small_cache.get(sig)
    if image is None:
        if len(_small_cache) >= _CARD_LIMIT:
            del _small_cache[next(iter(_small_cache))]
        image = _small_cache[sig] = build()
    return image


def draw_card(gfx, icons, config, surface, rect, cv, selected, hovered, t, hero=False):
    r = pygame.Rect(rect)
    sig = _signature(cv, config, r.w, r.h, selected, hero)
    if hero:
        label = '' if cv.mystery else config.rarity_by_id.get(cv.rarity, {}).get('label', '')
        image = _cached(sig, lambda: _render_hero(gfx, icons, config, cv, r.w, r.h, selected, label))
    else:
        image = _cached(sig, lambda: _render(gfx, icons, config, cv, r.w, r.h, selected))
    lift = 3 if hovered else 0
    surface.blit(image, (r.x, r.y - lift))
    if hovered:
        pygame.draw.rect(surface, lighten(config.rarity_color(cv.rarity), 0.4), r.move(0, -lift).inflate(4, 4), 2, border_radius=12)
        since = _shine.get(cv.key)
        if since is None or t < since:
            _shine.clear()
            since = _shine[cv.key] = t
        _sweep(surface, r.move(0, -lift), (t - since) / _SHINE_SECONDS, hero)
    elif cv.key in _shine:
        del _shine[cv.key]


_beam = {}


def _sweep(surface, box, progress, hero):
    """One band of light crossing the art when the pointer arrives."""
    if not 0.0 <= progress < 1.0:
        return
    area = pygame.Rect(box.x + 5, box.y + 5, int(box.w * 0.44) if hero else box.w - 10, box.h - 10 if hero else box.h - 82)
    beam = _beam.get(area.h)
    if beam is None:
        _beam.clear()
        beam = _beam[area.h] = pygame.Surface((36 + area.h // 2, area.h), pygame.SRCALPHA)
        for offset, width, alpha in ((0, 20, 74), (24, 8, 46)):
            pygame.draw.polygon(beam, (255, 255, 255, alpha),
                                ((offset + area.h // 2, 0), (offset + area.h // 2 + width, 0), (offset + width, area.h), (offset, area.h)))
    x = int(area.x - beam.get_width() + (area.w + beam.get_width()) * progress)
    old = surface.get_clip()
    surface.set_clip(area.clip(old))
    surface.blit(beam, (x, area.y))
    surface.set_clip(old)
