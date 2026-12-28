"""FragmentManager: collectible fragments (Golden, Cosmic, Aurora, ...) used to craft selected cosmetics.

A fragment type is just a currency with "kind": "fragment" in data/shop/currencies.json, so new types are data.
An item is crafted by giving it a price made of fragments: {"frag_golden": 10}. The purchase flow, the
confirmation dialog and the transaction safety are the ordinary ones; this class adds what is specific to
fragments: the list of types, progress toward an item and the collected totals.
"""


class FragmentManager(object):
    def __init__(self, currency, items):
        self.currency = currency
        self.items = items

    def types(self):
        return [c for c in self.currency.config.currencies if c.get('kind') == 'fragment']

    def balance(self, fragment_id):
        return self.currency.balance(fragment_id)

    def total_collected(self):
        return int(self.currency.store.stats.get('fragments_collected', 0))

    def requirements(self, item):
        """[(fragment id, have, need)] for the fragment part of an item's price."""
        return [(cid, self.currency.balance(cid), need) for cid, need in item.price.items()
                if self.currency.is_fragment(cid)]

    def progress(self, item):
        """0..1 progress toward crafting an item (1.0 when it only needs what the player has)."""
        reqs = self.requirements(item)
        if not reqs:
            return 1.0
        return min(1.0, sum(min(h, n) for _c, h, n in reqs) / float(sum(n for _c, _h, n in reqs)))

    def craftable_items(self):
        return [i for i in self.items.all() if i.acquisition == 'fragment']

    def grant(self, fragment_id, amount):
        """Credit fragments outside a transaction (used by reward rules inside their own transaction)."""
        return self.currency.credit(fragment_id, amount)
