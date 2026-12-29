"""InventoryService: the facade the Inventory screen (and the profile) use.

Groups, search, sorting and the equip / unequip / arm actions - all with plain return values, no drawing.
Inventory groups are data (data/shop/categories.json "inventory_groups"):
    all  equipped  bird  accessories  environment  effects  gameplay  titles
"""
from systems.common.util import upper_text

SORTS = ('rarity', 'date', 'name')


class InventoryEntry(object):
    def __init__(self, item, record, equipped, armed):
        self.item = item
        self.id = item.id
        self.name = item.name
        self.rarity = item.rarity
        self.qty = int(record['qty'])
        self.acquired = record.get('acquired', 0)
        self.method = record.get('method', 'unknown')
        self.meta = record.get('meta', {})
        self.equipped = equipped
        self.armed = armed

    @property
    def source_text(self):
        names = {'purchase': 'BOUGHT IN THE SHOP', 'craft': 'CRAFTED FROM FRAGMENTS', 'bundle': 'FROM A BUNDLE',
                 'daily': 'DAILY REWARD', 'reward': 'GAME REWARD', 'default': 'STARTER ITEM',
                 'legacy': 'UNLOCKED EARLIER', 'achievement': 'ACHIEVEMENT REWARD'}
        return names.get(self.method, 'COLLECTED')


class InventoryService(object):
    def __init__(self, config, items, inventory, equipment, gameplay, store, events=None):
        self.config = config
        self.items = items
        self.inventory = inventory
        self.equipment = equipment
        self.gameplay = gameplay
        self.store = store
        self.events = events

    def groups(self):
        return list(self.config.inventory_groups)

    def count(self, group_id):
        return len(self.list(group_id))

    def list(self, group='all', query='', sort='rarity', descending=True, rarity='any'):
        out = []
        armed = set(self.gameplay.armed_ids()) if self.gameplay else set()
        equipped = set(self.equipment.all_equipped_ids())
        for iid, record in self.store.inventory.items():
            item = self.items.get(iid)
            if item is None:
                continue
            is_equipped = iid in equipped
            if group == 'equipped':
                if not (is_equipped or iid in armed):
                    continue
            elif group != 'all' and item.group != group:
                continue
            if rarity != 'any' and item.rarity != rarity:
                continue
            out.append(InventoryEntry(item, record, is_equipped, iid in armed))
        query = (query or '').strip().lower()
        if query:
            out = [e for e in out if query in e.name.lower() or query in e.item.description.lower()
                   or query in e.rarity or any(query in t.lower() for t in e.item.tags)]
        tier = self.config.rarity_tier
        if sort == 'date':
            out.sort(key=lambda e: (e.acquired, e.name), reverse=descending)
        elif sort == 'name':
            out.sort(key=lambda e: e.name, reverse=descending)
        else:
            out.sort(key=lambda e: (tier(e.rarity), e.name), reverse=descending)
        return out

    def entry(self, item_id):
        rec = self.store.inventory.get(item_id)
        item = self.items.get(item_id)
        if rec is None or item is None:
            return None
        return InventoryEntry(item, rec, self.equipment.is_equipped(item_id),
                              bool(self.gameplay and self.gameplay.is_armed(item_id)))

    # -- actions ------------------------------------------------------------------------------------------------
    def toggle_equip(self, item_id):
        """Equip if not worn, unequip if worn. Returns (ok, message, displaced ids)."""
        item = self.items.get(item_id)
        if item is None:
            return False, 'UNKNOWN ITEM', []
        if self.equipment.is_equipped(item_id):
            res = self.equipment.unequip(item_id)
        else:
            res = self.equipment.equip(item_id)
        if res.ok:
            self.store.commit(durable=False)
            if self.events is not None:
                self.events.emit('equipment_changed', item_id=item_id)
        return res.ok, res.message, res.displaced

    def toggle_arm(self, item_id):
        if self.gameplay is None:
            return False, 'NOT AVAILABLE'
        if self.gameplay.is_armed(item_id):
            self.gameplay.disarm(item_id)
            return True, 'REMOVED FROM THE NEXT RUN'
        ok, msg = self.gameplay.arm(item_id)
        return ok, msg
