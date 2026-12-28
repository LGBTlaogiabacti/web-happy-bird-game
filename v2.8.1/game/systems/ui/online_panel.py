"""Settings -> Online Content: the panels and button texts the game's Settings screen draws (pygame side).

The game's settings screen is a scrolling list of heads, rows and (new in v2.5.0) `panel` items. It owns the layout and the
input; this module only knows what to PRINT for each `oc_*` key from an OnlineContentService.snapshot(). Nothing
here touches the network or the item database, and every string is player-readable (no tracebacks, no URLs).

keys:  oc_status  oc_progress  oc_recent  oc_history          (panels)
       oc_check oc_download oc_cancel oc_retry                (button rows)
       oc_auto oc_startup                                     (toggle rows)
"""
import time

import pygame

from systems.online import states
from systems.ui.theme import (CREAM, DARK, GOLD, GREEN, GREEN_LIGHT, GREY, ORANGE, PLUM, RED, SAND, SAND_DARK, WHITE)

PANEL_HEIGHTS = {'oc_status': 108, 'oc_progress': 66, 'oc_recent': 74, 'oc_history': 100}
BUTTON_KEYS = ('oc_check', 'oc_download', 'oc_cancel', 'oc_retry')
TOGGLE_KEYS = ('oc_auto', 'oc_startup')
MUTED = (112, 92, 104)          # secondary text: readable on sand (the palette grey was not)

STATE_LABELS = {
    states.NOT_CHECKED: ('NOT CHECKED', GREY), states.CONNECTING: ('CHECKING', ORANGE),
    states.CONNECTED: ('CONNECTED', GREEN), states.OFFLINE: ('OFFLINE', GREY),
    states.UPDATE_AVAILABLE: ('UPDATE AVAILABLE', GOLD), states.DOWNLOADING: ('DOWNLOADING', ORANGE),
    states.VALIDATING: ('VALIDATING', ORANGE), states.INSTALLING: ('INSTALLING', ORANGE),
    states.UP_TO_DATE: ('UP TO DATE', GREEN), states.FAILED: ('FAILED', RED),
}
HISTORY_LABELS = {'installed': 'INSTALLED', 'updated': 'UPDATED', 'failed': 'FAILED', 'rejected': 'REJECTED',
                  'rolled_back': 'ROLLED BACK', 'quarantined': 'DISABLED', 'withdrawn': 'WITHDRAWN',
                  'restored': 'RESTORED', 'check': 'CHECKED'}
HISTORY_COLORS = {'installed': GREEN, 'updated': GREEN, 'failed': RED, 'rejected': RED, 'quarantined': RED,
                  'rolled_back': ORANGE, 'withdrawn': GREY, 'restored': ORANGE}


def fmt_time(ts):
    """Short local time (MM-DD HH:MM) so it fits next to its label on the narrow window."""
    if not ts:
        return 'NEVER'
    try:
        return time.strftime('%m-%d %H:%M', time.localtime(ts))
    except (OverflowError, OSError, ValueError):
        return 'NEVER'


def fmt_bytes(n):
    n = int(n or 0)
    if n < 1024:
        return '%d B' % n
    if n < 1024 * 1024:
        return '%.1f KB' % (n / 1024.0)
    return '%.1f MB' % (n / (1024.0 * 1024.0))


def state_label(snap):
    if snap['state'] == states.OFFLINE and snap.get('reason') == 'not_configured':
        return 'NOT CONFIGURED', GREY
    if snap['state'] == states.OFFLINE and snap.get('reason') == 'disabled':
        return 'TURNED OFF', GREY
    return STATE_LABELS.get(snap['state'], ('?', GREY))


class OnlinePanel(object):
    def __init__(self, gfx, name_of=None):
        self.gfx = gfx
        self.name_of = name_of or (lambda item_id: item_id)

    # -- what the rows say / do ---------------------------------------------------------------------------------
    def head_text(self, snap):
        return state_label(snap)[0] if snap else 'UNAVAILABLE'

    def button(self, key, snap):
        """(label, enabled) for a button row."""
        if not snap:
            return 'N/A', False
        usable = snap['configured'] and snap['storage_ok']
        busy = snap['busy']
        if key == 'oc_check':
            return ('WAIT' if busy else 'CHECK'), usable and not busy
        if key == 'oc_download':
            return 'GET', usable and not busy and (snap['can_download'] or snap['pending'] > 0)
        if key == 'oc_cancel':
            return 'CANCEL', busy and snap['can_cancel']
        if key == 'oc_retry':
            return 'RETRY', usable and not busy and snap['failed_count'] > 0
        return '?', False

    def toggle(self, key, snap):
        if not snap:
            return False
        return bool(snap['auto_update'] if key == 'oc_auto' else snap['check_on_startup'])

    def perform(self, key, service):
        """Run the action of a row. Returns True when something was started / changed."""
        if service is None:
            return False
        snap = service.snapshot()
        if key == 'oc_auto':
            service.set_auto_update(not snap['auto_update'])
            return True
        if key == 'oc_startup':
            service.set_check_on_startup(not snap['check_on_startup'])
            return True
        label, enabled = self.button(key, snap)
        if not enabled:
            return False
        if key == 'oc_check':
            return service.request_check(download=False)
        if key == 'oc_download':
            return service.request_download()
        if key == 'oc_cancel':
            service.cancel()
            return True
        if key == 'oc_retry':
            return service.retry_failed()
        return False

    # -- drawing ------------------------------------------------------------------------------------------------------
    def draw(self, surface, rect, key, snap):
        g = self.gfx
        g.panel(surface, rect, SAND, DARK, radius=7)
        if not snap:
            g.text(surface, 'ONLINE CONTENT IS NOT AVAILABLE', rect.centerx, rect.centery, 1, DARK, anchor='mc')
            return
        if key == 'oc_status':
            self._status(surface, rect, snap)
        elif key == 'oc_progress':
            self._progress(surface, rect, snap)
        elif key == 'oc_recent':
            self._recent(surface, rect, snap)
        elif key == 'oc_history':
            self._history(surface, rect, snap)

    def _status(self, surface, rect, snap):
        g = self.gfx
        label, color = state_label(snap)
        chip = pygame.Rect(rect.x + 10, rect.y + 9, g.width(label, 2) + 20, 22)
        g.panel(surface, chip, color, DARK, radius=11)
        g.text(surface, label, chip.centerx, chip.centery, 2, WHITE, outline=DARK, anchor='mc')
        msg = g.fit(snap['message'] or ('SERVER NOT CONFIGURED' if not snap['configured'] else ''),
                    rect.right - chip.right - 24, 1)
        g.text(surface, msg, rect.right - 10, chip.centery, 1, DARK, anchor='mr')
        half = rect.w // 2
        rows = (('INSTALLED VERSION', snap['installed_version'], 'LATEST VERSION', snap['latest_version']),
                ('LAST CHECK', fmt_time(snap['last_check']), 'LAST UPDATE', fmt_time(snap['last_success'])),
                ('DOWNLOADED ITEMS', str(snap['installed_count']), 'STORAGE USED', fmt_bytes(snap['storage_bytes'])))
        y = rect.y + 40
        for l1, v1, l2, v2 in rows:
            for x, lab, val in ((rect.x + 10, l1, v1), (rect.x + half + 4, l2, v2)):
                g.text(surface, lab, x, y, 1, PLUM)
                g.text(surface, val, x + half - 22, y, 1, DARK, anchor='tr')
            y += 12
        note = {'verified': 'MANIFEST SIGNATURE VERIFIED', 'unsigned': 'UNSIGNED MANIFEST (INTEGRITY CHECKS ONLY)'}
        g.text(surface, note.get(snap['signature'], ''), rect.x + 10, rect.bottom - 14, 1, MUTED)
        if snap['quarantined_count']:
            g.text(surface, '%d DISABLED' % snap['quarantined_count'], rect.right - 10, rect.bottom - 14, 1, RED, anchor='tr')

    def _bar(self, surface, rect, fraction, color):
        pygame.draw.rect(surface, DARK, rect, border_radius=4)
        inner = rect.inflate(-4, -4)
        pygame.draw.rect(surface, SAND_DARK, inner, border_radius=3)
        if fraction > 0:
            fill = inner.copy()
            fill.w = max(2, int(inner.w * min(1.0, fraction)))
            pygame.draw.rect(surface, color, fill, border_radius=3)

    def _progress(self, surface, rect, snap):
        g = self.gfx
        p = snap['progress']
        if not snap['busy']:
            g.text(surface, 'NO DOWNLOAD IN PROGRESS', rect.centerx, rect.centery, 1, MUTED, anchor='mc')
            return
        name = self.name_of(p['item']) if p['item'] else '-'
        g.text(surface, 'CURRENT: ' + g.fit(name, rect.w // 2, 1), rect.x + 10, rect.y + 8, 1, DARK)
        g.text(surface, p['op'] or STATE_LABELS.get(snap['state'], ('', 0))[0], rect.right - 10, rect.y + 8, 1, ORANGE, anchor='tr')
        self._bar(surface, pygame.Rect(rect.x + 10, rect.y + 20, rect.w - 20, 12), p['item_fraction'], GREEN_LIGHT)
        g.text(surface, '%s / %s' % (fmt_bytes(p['item_bytes']), fmt_bytes(p['item_total'])), rect.x + 10, rect.y + 35, 1, PLUM)
        g.text(surface, 'OVERALL %d/%d  %d%%' % (min(p['done_items'], p['total_items']), p['total_items'],
                                                   int(p['overall_fraction'] * 100)), rect.right - 10, rect.y + 35, 1, PLUM, anchor='tr')
        self._bar(surface, pygame.Rect(rect.x + 10, rect.y + 48, rect.w - 20, 10), p['overall_fraction'], GOLD)

    def _recent(self, surface, rect, snap):
        g = self.gfx
        g.text(surface, 'RECENTLY ADDED', rect.x + 10, rect.y + 7, 1, ORANGE)
        rows = snap['recent'][:4]
        if not rows:
            g.text(surface, 'NOTHING DOWNLOADED YET', rect.x + 10, rect.y + 24, 1, MUTED)
            return
        y = rect.y + 21
        for row in rows:
            g.text(surface, g.fit(self.name_of(row['id']), rect.w - 190, 1), rect.x + 10, y, 1, DARK)
            g.text(surface, 'V%d' % row['version'], rect.right - 110, y, 1, PLUM, anchor='tr')
            g.text(surface, row['date'][:10], rect.right - 10, y, 1, PLUM, anchor='tr')
            y += 12

    def _history(self, surface, rect, snap):
        g = self.gfx
        g.text(surface, 'UPDATE HISTORY', rect.x + 10, rect.y + 7, 1, ORANGE)
        rows = snap['history'][:6]
        if not rows:
            g.text(surface, 'NO UPDATES YET', rect.x + 10, rect.y + 24, 1, MUTED)
            return
        y = rect.y + 21
        for row in rows:
            status = HISTORY_LABELS.get(row['status'], row['status'].upper())
            g.text(surface, row['date'][5:], rect.x + 10, y, 1, PLUM)
            g.text(surface, g.fit(row['id'], 150, 1), rect.x + 78, y, 1, DARK)
            g.text(surface, 'V%d' % row['version'], rect.x + 232, y, 1, PLUM)
            g.text(surface, status, rect.x + 262, y, 1, HISTORY_COLORS.get(row['status'], DARK))
            if row['error']:
                g.text(surface, g.fit(row['error'], rect.right - rect.x - 360, 1), rect.right - 10, y, 1, MUTED, anchor='tr')
            y += 12
