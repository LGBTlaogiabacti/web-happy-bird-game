"""ShopStore: the only object that owns the shop state dict and writes it to disk.

Managers never keep references to the sub-dicts of the state (a rollback replaces their content in
place, see restore()); they always go through store.state[...] or the properties below.
"""
import copy

from systems.persistence.shop_state import clean_state

# The sections a transaction can touch: these are snapshotted before it and restored if it fails.
SNAPSHOT_KEYS = ('wallet', 'inventory', 'equipment', 'armed', 'daily_rewards', 'history', 'stats',
                 'claimed', 'requests', 'seen', 'usage', 'last_level_credit', 'welcomed')


def _assign(target, source):
    """Make `target` hold exactly the content of `source`, keeping the same container object."""
    if isinstance(target, dict):
        target.clear()
        target.update(source)
    elif isinstance(target, list):
        target[:] = source


class ShopStore(object):
    def __init__(self, save, clock=None):
        self.save = save
        now = clock.now() if clock is not None else None
        self.state = clean_state(save.data.get('shop'), now)
        save.data['shop'] = self.state                       # SaveData writes this very dict
        self.commits = 0
        self.failed_commits = 0

    # -- shortcuts (never cache the results) ----------------------------------------------------
    @property
    def wallet(self):
        return self.state['wallet']

    @property
    def inventory(self):
        return self.state['inventory']

    @property
    def equipment(self):
        return self.state['equipment']

    @property
    def stats(self):
        return self.state['stats']

    # -- persistence -----------------------------------------------------------------------------
    def commit(self, durable=True):
        """Write the save file. True when the data reached the disk."""
        try:
            self.save.set(durable=durable)
        except Exception:
            self.failed_commits += 1
            return False
        ok = getattr(self.save, 'last_write_ok', True)
        if ok:
            self.commits += 1
        else:
            self.failed_commits += 1
        return bool(ok)

    # -- transactions ------------------------------------------------------------------------------
    def snapshot(self):
        return {key: copy.deepcopy(self.state[key]) for key in SNAPSHOT_KEYS}

    def restore(self, snap):
        for key, value in snap.items():
            current = self.state.get(key)
            if isinstance(current, (dict, list)):
                _assign(current, value)
            else:
                self.state[key] = value

    # -- small helpers used by several managers ----------------------------------------------------
    def has_claimed(self, key):
        return key in self.state['claimed']

    def mark_claimed(self, key):
        claimed = self.state['claimed']
        if key not in claimed:
            claimed.append(key)
            if len(claimed) > 4000:
                del claimed[:len(claimed) - 4000]
