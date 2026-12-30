"""InventoryManager: who owns what. Ownership records live in the save, definitions in the item database.

A record keeps: qty, acquired (timestamp), method (purchase, bundle, reward, daily, craft, default,
legacy, ...) and a little metadata (where it came from). Non-stackable items are owned once; consumables
stack up to the item's max_stack. Granting never exceeds those limits and consuming never goes below zero.
"""
import time


class GrantResult(object):
    __slots__ = ('granted', 'reason')

    def __init__(self, granted, reason=''):
        self.granted = granted           # how many units were really added
        self.reason = reason             # '' | 'owned' | 'stack_full' | 'unknown_item'


class InventoryManager(object):
    def __init__(self, store, items, clock=None):
        self.store = store
        self.items = items
        self.clock = clock

    def _now(self):
        return self.clock.now() if self.clock is not None else time.time()

    # -- reading -------------------------------------------------------------------------------------
    def qty(self, item_id):
        rec = self.store.inventory.get(item_id)
        return int(rec['qty']) if rec else 0

    def owns(self, item_id):
        return self.qty(item_id) > 0

    def record(self, item_id):
        return self.store.inventory.get(item_id)

    def room(self, item_id):
        """How many more units can be added."""
        item = self.items.get(item_id)
        if item is None:
            return 0
        return max(0, item.max_stack - self.qty(item_id))

    def owned_ids(self):
        return [iid for iid in self.store.inventory if iid in self.items]

    def owned_items(self):
        return [self.items.get(i) for i in self.owned_ids()]

    def count_owned(self):
        return len(self.owned_ids())

    # -- changing ------------------------------------------------------------------------------------
    def grant(self, item_id, qty=1, method='purchase', meta=None):
        item = self.items.get(item_id)
        if item is None or qty <= 0:
            return GrantResult(0, 'unknown_item')
        have = self.qty(item_id)
        room = item.max_stack - have
        if room <= 0:
            return GrantResult(0, 'stack_full' if item.stackable else 'owned')
        add = min(qty, room)
        rec = self.store.inventory.get(item_id)
        if rec is None:
            self.store.inventory[item_id] = {'qty': add, 'acquired': self._now(), 'method': method,
                                             'meta': dict(meta or {})}
            if item.is_cosmetic or item.type == 'passive':
                self.store.stats['items_unlocked'] += 1
        else:
            rec['qty'] = have + add
        return GrantResult(add, '' if add == qty else 'stack_full')

    def consume(self, item_id, qty=1):
        """Use up units of a consumable. True only if they were all there (then they are gone, exactly once)."""
        item = self.items.get(item_id)
        if item is None or item.type != 'consumable' or qty <= 0:
            return False
        have = self.qty(item_id)
        if have < qty:
            return False
        if have == qty:
            del self.store.inventory[item_id]
        else:
            self.store.inventory[item_id]['qty'] = have - qty
        self.store.stats['consumables_used'] += qty
        return True

    def revoke(self, item_id):
        """Remove an item completely (admin / tests; the shop itself never takes items away)."""
        self.store.inventory.pop(item_id, None)

    def sync_defaults(self, legacy_owned=()):
        """Give the free starter items and any legacy unlocks (hidden birds the save already proves)."""
        added = []
        for item in self.items.all():
            if item.acquisition == 'default' and not self.owns(item.id):
                self.grant(item.id, 1, 'default')
                added.append(item.id)
            elif item.acquisition == 'legacy' and item.id in legacy_owned and not self.owns(item.id):
                self.grant(item.id, 1, 'legacy', {'source': 'earlier save'})
                added.append(item.id)
        return added
