"""EquipmentManager: what the player wears. Slots are data (data/shop/equipment.json), never hard-coded.

Slot options: capacity (how many items fit), required + default (a bird, pipe and cloud style always exist:
unequipping falls back to the default item), layer (draw order of accessory slots).

Compatibility: an item's "conflicts" lists item ids and/or "slot:<id>" tokens. Equipping an item automatically
removes whatever it conflicts with and reports it in EquipResult.displaced - so incompatible combinations (and
the layering problems they would cause) can never exist. simulate() does the same maths on a copy, which is
what the live preview uses: previewing never touches the real equipment.
"""
import copy


class EquipResult(object):
    __slots__ = ('ok', 'code', 'message', 'displaced')

    def __init__(self, ok, code='', message='', displaced=None):
        self.ok = ok
        self.code = code
        self.message = message
        self.displaced = displaced or []


class EquipmentManager(object):
    def __init__(self, store, items, inventory, slots):
        self.store = store
        self.items = items
        self.inventory = inventory
        self.slots = slots
        self.listeners = []              # callbacks(kind, item_id) after every real change

    # -- reading --------------------------------------------------------------------------------------
    def slot_ids(self):
        return list(self.slots)

    def layers(self):
        return {sid: s.get('layer', 50) for sid, s in self.slots.items()}

    def equipped(self, slot):
        return list(self.store.equipment.get(slot, ()))

    def loadout(self):
        return {slot: list(ids) for slot, ids in self.store.equipment.items() if ids}

    def all_equipped_ids(self):
        out = []
        for ids in self.store.equipment.values():
            out.extend(ids)
        return out

    def is_equipped(self, item_id):
        return item_id in self.all_equipped_ids()

    # -- the compatibility maths (pure) ---------------------------------------------------------------
    def _conflicts(self, item, other):
        for token in item.conflicts:
            if token == other.id or (token.startswith('slot:') and token[5:] == other.slot):
                return True
        for token in other.conflicts:
            if token == item.id or (token.startswith('slot:') and token[5:] == item.slot):
                return True
        return False

    def simulate(self, loadout, item_id):
        """(new loadout, displaced ids) after equipping item_id into a COPY of `loadout`. No side effects."""
        item = self.items.get(item_id)
        new = {slot: list(ids) for slot, ids in loadout.items()}
        displaced = []
        if item is None or not item.slot or item.slot not in self.slots:
            return new, displaced
        cap = max(1, int(self.slots[item.slot].get('capacity', 1)))
        ids = new.setdefault(item.slot, [])
        if item_id in ids:
            return new, displaced
        if cap == 1:
            displaced.extend(ids)
            ids[:] = [item_id]
        elif len(ids) < cap:
            ids.append(item_id)
        else:                                                    # full multi-slot: the caller must free a place
            return new, displaced
        for slot, held in new.items():                           # remove everything that conflicts
            for other_id in list(held):
                other = self.items.get(other_id)
                if other is not None and other_id != item_id and self._conflicts(item, other):
                    held.remove(other_id)
                    displaced.append(other_id)
        return new, displaced

    # -- real changes -----------------------------------------------------------------------------------
    def can_equip(self, item_id):
        item = self.items.get(item_id)
        if item is None:
            return EquipResult(False, 'unknown', 'UNKNOWN ITEM')
        if not item.equippable:
            return EquipResult(False, 'not_equippable', 'THIS ITEM CANNOT BE EQUIPPED')
        if not self.inventory.owns(item_id):
            return EquipResult(False, 'not_owned', 'YOU DO NOT OWN THIS ITEM')
        if item.slot not in self.slots:
            return EquipResult(False, 'no_slot', 'NO SUCH SLOT')
        cap = max(1, int(self.slots[item.slot].get('capacity', 1)))
        held = self.equipped(item.slot)
        if item_id in held:
            return EquipResult(False, 'already', 'ALREADY EQUIPPED')
        if cap > 1 and len(held) >= cap:
            return EquipResult(False, 'slot_full', '%s SLOTS FULL - UNEQUIP ONE FIRST' % self.slots[item.slot].get('label', 'ITEM'))
        return EquipResult(True)

    def equip(self, item_id):
        check = self.can_equip(item_id)
        if not check.ok:
            return check
        new, displaced = self.simulate(self.loadout(), item_id)
        self._apply(new)
        for gone in displaced:
            self._notify('unequipped', gone)
        self._notify('equipped', item_id)
        item = self.items.get(item_id)
        msg = 'EQUIPPED ' + item.name.upper()
        return EquipResult(True, 'ok', msg, displaced)

    def unequip(self, item_id):
        item = self.items.get(item_id)
        if item is None or not self.is_equipped(item_id):
            return EquipResult(False, 'not_equipped', 'NOT EQUIPPED')
        slot = self.slots.get(item.slot, {})
        if slot.get('required') and len(self.equipped(item.slot)) <= 1:
            default = slot.get('default')
            if default and default != item_id and self.inventory.owns(default):
                self.store.equipment[item.slot] = [default]
                self._notify('unequipped', item_id)
                self._notify('equipped', default)
                return EquipResult(True, 'default', 'BACK TO THE DEFAULT')
            return EquipResult(False, 'required', 'THIS SLOT NEEDS AN ITEM')
        self.store.equipment[item.slot] = [i for i in self.store.equipment.get(item.slot, []) if i != item_id]
        self._notify('unequipped', item_id)
        return EquipResult(True, 'ok', 'UNEQUIPPED ' + item.name.upper())

    def _apply(self, loadout):
        equipment = self.store.equipment
        for slot in list(equipment):
            if slot not in loadout:
                equipment[slot] = []
        for slot, ids in loadout.items():
            equipment[slot] = list(ids)

    def _notify(self, kind, item_id):
        for cb in list(self.listeners):
            try:
                cb(kind, item_id)
            except Exception:
                pass

    def validate_all(self, keep_missing=None):
        """Repair after loading: drop unknown / unowned items, enforce capacity and conflicts, fill required
        slots with their default. Returns the list of ids that were removed.

        v2.5.0: `keep_missing(item_id)` -> True keeps an equipped id whose DEFINITION is missing (e.g. downloaded
        content that was withdrawn or quarantined) while the player still owns it. It is drawn with the default art
        (resolve_loadout skips unknown ids) and is worn again as soon as the definition comes back."""
        removed = []
        equipment = self.store.equipment
        for slot in list(equipment):
            if slot not in self.slots:
                removed.extend(equipment.pop(slot))
        for slot, spec in self.slots.items():
            cap = max(1, int(spec.get('capacity', 1)))
            keep = []
            for iid in equipment.get(slot, []):
                item = self.items.get(iid)
                if item is None and keep_missing is not None and iid not in keep and keep_missing(iid) \
                        and len(keep) < cap:
                    keep.append(iid)
                    continue
                if item is None or item.slot != slot or not self.inventory.owns(iid) or iid in keep:
                    removed.append(iid)
                elif len(keep) >= cap:
                    removed.append(iid)
                else:
                    keep.append(iid)
            equipment[slot] = keep
        # conflicts: the item that comes first in slot order wins
        seen = []
        for slot in sorted(self.slots, key=lambda s: self.slots[s].get('layer', 50)):
            for iid in list(equipment.get(slot, [])):
                item = self.items.get(iid)
                if item is None:
                    if keep_missing is not None and keep_missing(iid):
                        continue
                    equipment[slot].remove(iid)
                    removed.append(iid)
                    continue
                others = [self.items.get(o) for o in seen]
                if any(o is not None and self._conflicts(item, o) for o in others):
                    equipment[slot].remove(iid)
                    removed.append(iid)
                else:
                    seen.append(iid)
        for slot, spec in self.slots.items():
            default = spec.get('default')
            if spec.get('required') and not equipment.get(slot) and default and self.inventory.owns(default):
                equipment[slot] = [default]
        return removed
