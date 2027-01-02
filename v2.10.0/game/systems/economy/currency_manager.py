"""CurrencyManager: every balance in the game goes through this class and no other.

Currencies are data (data/shop/currencies.json): "coins", "gems" and one entry per fragment type. A new
currency is a new JSON row; nothing here changes. Balances are plain ints stored in the shop state wallet.

Rules enforced here, for every caller:
  * amounts must be positive ints (a bad amount is refused, never "fixed")
  * a balance can never go below zero: debit() raises InsufficientFunds instead
  * a balance is capped at BALANCE_MAX so it can never overflow the save
"""
from systems.persistence.shop_state import BALANCE_MAX


class InsufficientFunds(Exception):
    def __init__(self, missing):
        Exception.__init__(self, 'insufficient funds: %r' % (missing,))
        self.missing = missing


class UnknownCurrency(Exception):
    pass


class CurrencyManager(object):
    def __init__(self, store, config):
        self.store = store
        self.config = config
        self.ids = tuple(c['id'] for c in config.currencies)

    # -- reading -----------------------------------------------------------------------------------------
    def info(self, cid):
        return self.config.currency(cid)

    def kind(self, cid):
        cur = self.config.currency(cid)
        return cur.get('kind', 'currency') if cur else None

    def is_fragment(self, cid):
        return self.kind(cid) == 'fragment'

    def balance(self, cid):
        return int(self.store.wallet.get(cid, 0))

    def balances(self):
        return {cid: self.balance(cid) for cid in self.ids}

    def missing(self, cost):
        """{currency: shortfall} for what the player cannot pay (empty = affordable)."""
        out = {}
        for cid, amount in cost.items():
            short = amount - self.balance(cid)
            if short > 0:
                out[cid] = short
        return out

    def can_afford(self, cost):
        return not self.missing(cost)

    # -- changing ----------------------------------------------------------------------------------------
    def _check(self, cid, amount):
        if cid not in self.ids:
            raise UnknownCurrency(cid)
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            raise ValueError('amount must be a positive int, got %r' % (amount,))

    def credit(self, cid, amount):
        """Add currency. Returns the amount really added (it may be capped)."""
        self._check(cid, amount)
        before = self.balance(cid)
        after = min(BALANCE_MAX, before + amount)
        self.store.wallet[cid] = after
        gained = after - before
        stats = self.store.stats
        if cid == 'coins':
            stats['coins_earned'] += gained
        elif cid == 'gems':
            stats['gems_earned'] += gained
        if self.is_fragment(cid):
            stats['fragments_collected'] += gained
        return gained

    def debit(self, cid, amount):
        self._check(cid, amount)
        have = self.balance(cid)
        if have < amount:
            raise InsufficientFunds({cid: amount - have})
        self.store.wallet[cid] = have - amount
        stats = self.store.stats
        if cid == 'coins':
            stats['coins_spent'] += amount
        elif cid == 'gems':
            stats['gems_spent'] += amount

    def debit_all(self, cost):
        """Charge several currencies as one step: all or nothing."""
        short = self.missing(cost)
        if short:
            raise InsufficientFunds(short)
        for cid, amount in cost.items():
            self.debit(cid, amount)
