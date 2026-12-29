"""GameplayItemManager: passive items, consumables and which modes may use them.

Gameplay items are completely separate from cosmetic equipment:
  * passive items sit in the passive equipment slot (capacity set in equipment.json) and are always on in
    modes that support their effect
  * consumables are ARMED (loadout screen or inventory) and one is spent each time an eligible run begins

Mode compatibility is explicit. A mode must be registered with the effect ids it implements:
    gameplay.register_mode('powerup', {'pickup_reach', 'coin_bonus', ...})
A mode nobody registered - and Classic, which registers an empty set - gets nothing: no passive effect is
applied, no consumable is spent, nothing is armed for it. An item is only usable in a mode when BOTH the item
lists the mode (item.modes) and the mode lists the item's effect.
"""
from systems.economy.transaction_manager import Transaction
from systems.items.item_effects import EFFECTS


class ActiveItem(object):
    __slots__ = ('item_id', 'name', 'kind', 'effect_id', 'value', 'effect')

    def __init__(self, item):
        self.item_id = item.id
        self.name = item.name
        self.kind = item.type
        self.effect_id = item.effect['id']
        self.value = item.effect['value']
        self.effect = dict(item.effect)


class RunLoadout(object):
    """The gameplay items that apply to ONE run. Read by the game through value()/has()."""

    def __init__(self, mode_id, active=None, consumed=None):
        self.mode_id = mode_id
        self.active = list(active or [])
        self.consumed = list(consumed or [])        # item ids spent to start this run

    def value(self, effect_id, default=0):
        spec = EFFECTS.get(effect_id)
        vals = [a.value for a in self.active if a.effect_id == effect_id]
        if not vals or spec is None:
            return default
        return spec.combine_values(vals)

    def extra(self, effect_id, key, default=0):
        """Extra parameter of an effect (e.g. score_bonus 'passes'): the best value among the active copies."""
        vals = [a.effect.get(key, default) for a in self.active if a.effect_id == effect_id]
        return max(vals) if vals else default

    def has(self, effect_id):
        return any(a.effect_id == effect_id for a in self.active)

    def item_ids(self):
        return [a.item_id for a in self.active]

    @property
    def empty(self):
        return not self.active


class GameplayItemManager(object):
    def __init__(self, items, inventory, equipment, transactions, store, max_armed=3):
        self.items = items
        self.inventory = inventory
        self.equipment = equipment
        self.transactions = transactions
        self.store = store
        self.max_armed = max_armed
        self.mode_effects = {}
        self.current = RunLoadout('')
        self._token = None

    # -- mode registry ---------------------------------------------------------------------------------------
    def register_mode(self, mode_id, effects=()):
        self.mode_effects[mode_id] = frozenset(effects)

    def mode_supports(self, mode_id, item):
        if not item.is_gameplay or item.effect is None:
            return False
        return (mode_id in item.modes and item.effect['id'] in self.mode_effects.get(mode_id, ()))

    # -- passives ---------------------------------------------------------------------------------------------
    def passives(self):
        out = []
        for item_id in self.equipment.all_equipped_ids():          # whatever slot passives live in (equipment.json)
            item = self.items.get(item_id)
            if item is not None and item.type == 'passive' and self.inventory.owns(item_id):
                out.append(item)
        return out

    # -- consumables: arming -------------------------------------------------------------------------------------
    def armed_ids(self):
        armed = self.store.state['armed']
        armed[:] = [i for i in armed if self.inventory.qty(i) > 0 and self.items.get(i) is not None]
        return list(armed)

    def is_armed(self, item_id):
        return item_id in self.armed_ids()

    def arm(self, item_id):
        item = self.items.get(item_id)
        if item is None or item.type != 'consumable':
            return False, 'NOT A CONSUMABLE'
        if self.inventory.qty(item_id) < 1:
            return False, 'YOU HAVE NONE LEFT'
        armed = self.armed_ids()
        if item_id in armed:
            return False, 'ALREADY READY'
        if len(armed) >= self.max_armed:
            return False, 'ONLY %d CONSUMABLES PER RUN' % self.max_armed
        self.store.state['armed'].append(item_id)
        self.store.commit(durable=False)
        return True, 'ADDED TO YOUR POWER-UP LOADOUT'

    def disarm(self, item_id):
        armed = self.store.state['armed']
        if item_id in armed:
            armed.remove(item_id)
            self.store.commit(durable=False)
            return True
        return False

    # -- the pre-run selection (v2.6.0) ---------------------------------------------------------------------------
    def passive_capacity(self):
        return int(self.equipment.slots.get('gameplay_passive', {}).get('capacity', 0))

    def loadout_entries(self, mode_id):
        """Owned gameplay items this mode implements: [{'item', 'qty', 'selected'}]. Cosmetics never qualify."""
        armed = set(self.armed_ids())
        worn = set(self.equipment.all_equipped_ids())
        out = []
        for item in self.items.all():
            if self.inventory.owns(item.id) and self.mode_supports(mode_id, item):
                selected = item.id in (worn if item.type == 'passive' else armed)
                out.append({'item': item, 'qty': self.inventory.qty(item.id), 'selected': selected})
        out.sort(key=lambda e: (e['item'].type != 'passive', e['item'].order, e['item'].id))
        return out

    def toggle_loadout(self, item_id):
        """Select / deselect for the coming runs. Never buys and never consumes. Returns (ok, message)."""
        item = self.items.get(item_id)
        if item is None or not item.is_gameplay or not self.inventory.owns(item_id):
            return False, 'NOT AVAILABLE'
        if item.type == 'consumable':
            if self.is_armed(item_id):
                self.disarm(item_id)
                return True, 'REMOVED FROM YOUR LOADOUT'
            return self.arm(item_id)
        if self.equipment.is_equipped(item_id):
            result = self.equipment.unequip(item_id)
        else:
            result = self.equipment.equip(item_id)
        if result.ok:
            self.store.commit(durable=False)
        return result.ok, result.message

    # -- a run ---------------------------------------------------------------------------------------------------
    def begin_run(self, mode_id, token=None):
        """Called once when a run starts. Applies passives, spends armed consumables that this mode supports.
        The selection is kept for the next run (v2.6.0); an item whose stock is used up drops out.
        Calling it again with the same token returns the same loadout and spends nothing more (no double use)."""
        if token is not None and token == self._token:
            return self.current
        self._token = token
        active, consumed, consume_list = [], [], []
        for item in self.passives():
            if self.mode_supports(mode_id, item):
                active.append(ActiveItem(item))
        for item_id in self.armed_ids():
            item = self.items.get(item_id)
            if item is not None and self.mode_supports(mode_id, item):
                consume_list.append((item_id, 1))
        if consume_list:
            tx = Transaction('consume', 'USED ' + ', '.join(self.items.get(i).name.upper() for i, _q in consume_list)[:50],
                             consumes=consume_list, record=False)
            result = self.transactions.execute(tx)
            if result.ok:
                for item_id, _q in consume_list:
                    active.append(ActiveItem(self.items.get(item_id)))
                    consumed.append(item_id)
                self.armed_ids()                                      # drop what just ran out
                self.store.commit(durable=False)
        self.current = RunLoadout(mode_id, active, consumed)
        return self.current

    def end_run(self):
        loadout, self.current = self.current, RunLoadout('')
        self._token = None
        return loadout
