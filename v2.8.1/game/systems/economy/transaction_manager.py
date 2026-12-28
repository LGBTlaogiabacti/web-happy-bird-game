"""TransactionManager: every change that moves currency AND/OR items happens here, as one unit.

    snapshot -> validate -> debit -> credit -> grant items -> consume -> record -> SAVE -> publish

If anything fails (not enough money, an item that cannot be granted, an exception, or the save file cannot
be written) the snapshot is restored and nothing happened: no currency is lost without the item, no item is
given without payment. The state is saved with ONE atomic file write (temp file + replace, done by SaveData),
so a crash or power loss either keeps the old file or the new one - never half a purchase.

Double-spend guard: a transaction may carry a request_id (the purchase dialog creates one per opening). A
request_id that was already committed is refused, as is a once_key that was already claimed (rewards).
"""
import itertools
import time

from systems.economy.currency_manager import InsufficientFunds
from systems.persistence.shop_state import HISTORY_MAX, REQUESTS_MAX

_counter = itertools.count(1)


class Grant(object):
    __slots__ = ('item_id', 'qty', 'method', 'meta', 'required')

    def __init__(self, item_id, qty=1, method='purchase', meta=None, required=True):
        self.item_id = item_id
        self.qty = qty
        self.method = method
        self.meta = meta or {}
        self.required = required        # True: the whole transaction fails if this cannot be fully granted


class Transaction(object):
    def __init__(self, kind, label, debits=None, credits=None, grants=None, consumes=None,
                 request_id=None, once_key=None, stat=None, record=True, once_keys=None):
        self.id = 'tx%d_%d' % (int(time.time()), next(_counter))
        self.kind = kind                       # purchase | bundle | craft | reward | daily | consume
        self.label = label
        self.debits = dict(debits or {})
        self.credits = dict(credits or {})
        self.grants = list(grants or [])
        self.consumes = list(consumes or [])   # [(item id, qty)]
        self.request_id = request_id
        self.once_key = once_key
        self.once_keys = list(once_keys or [])   # several one-time keys paid by one transaction (batch rewards)
        self.stat = stat                       # extra stat counter to bump on success, e.g. 'bundles_purchased'
        self.record = record


class TxResult(object):
    def __init__(self, ok, code='ok', message='', tx=None):
        self.ok = ok
        self.code = code                       # ok | insufficient | duplicate | claimed | owned | stack_full | save_failed | error
        self.message = message
        self.tx = tx
        self.granted = []                      # [(item id, qty)]
        self.spent = {}
        self.credited = {}
        self.missing = {}

    def __repr__(self):
        return '<TxResult %s %s>' % (self.ok, self.code)


class TransactionManager(object):
    def __init__(self, store, currency, inventory, events=None, clock=None):
        self.store = store
        self.currency = currency
        self.inventory = inventory
        self.events = events
        self.clock = clock
        self._busy = False

    def execute(self, tx):
        if self._busy:                                         # re-entrancy: never run two at once
            return TxResult(False, 'duplicate', 'ANOTHER TRANSACTION IS RUNNING', tx)
        state = self.store.state
        if tx.request_id and tx.request_id in state['requests']:
            return TxResult(False, 'duplicate', 'THIS REQUEST WAS ALREADY PROCESSED', tx)
        keys = list(tx.once_keys) + ([tx.once_key] if tx.once_key else [])
        if any(self.store.has_claimed(k) for k in keys):
            return TxResult(False, 'claimed', 'ALREADY CLAIMED', tx)
        self._busy = True
        snap = self.store.snapshot()
        result = TxResult(True, 'ok', '', tx)
        try:
            self.currency.debit_all(tx.debits)
            result.spent = dict(tx.debits)
            for cid, amount in tx.credits.items():
                result.credited[cid] = self.currency.credit(cid, amount)
            for g in tx.grants:
                res = self.inventory.grant(g.item_id, g.qty, g.method, g.meta)
                if res.granted < g.qty and g.required:
                    code = 'owned' if res.reason == 'owned' else 'stack_full'
                    raise _Abort(code, 'ALREADY OWNED' if code == 'owned' else 'NO ROOM FOR MORE')
                if res.granted:
                    result.granted.append((g.item_id, res.granted))
            for item_id, qty in tx.consumes:
                if not self.inventory.consume(item_id, qty):
                    raise _Abort('empty', 'NOTHING LEFT TO USE')
            stats = self.store.stats
            if tx.kind in ('purchase', 'bundle', 'craft'):
                stats['purchases'] += 1
            if tx.kind == 'craft':
                stats['crafted'] += 1
            if tx.stat:
                stats[tx.stat] = stats.get(tx.stat, 0) + 1
            for key in keys:
                self.store.mark_claimed(key)
            if tx.request_id:
                state['requests'].append(tx.request_id)
                del state['requests'][:-REQUESTS_MAX]
            if tx.record:
                self._record(tx, result)
            if not self.store.commit(durable=True):
                raise _Abort('save_failed', 'COULD NOT SAVE - NOTHING WAS CHANGED')
        except InsufficientFunds as exc:
            self.store.restore(snap)
            result = TxResult(False, 'insufficient', 'NOT ENOUGH FUNDS', tx)
            result.missing = dict(exc.missing)
        except _Abort as exc:
            self.store.restore(snap)
            result = TxResult(False, exc.code, exc.message, tx)
        except Exception as exc:                               # anything unexpected: undo, never leave half a change
            self.store.restore(snap)
            result = TxResult(False, 'error', 'SOMETHING WENT WRONG - NOTHING WAS CHANGED', tx)
            result.exception = exc
        finally:
            self._busy = False
        if self.events is not None:
            self.events.emit('transaction_ok' if result.ok else 'transaction_failed', result=result)
        return result

    def _record(self, tx, result):
        history = self.store.state['history']
        history.insert(0, {'id': tx.id, 'ts': self.clock.now() if self.clock else time.time(), 'kind': tx.kind,
                           'label': tx.label[:60], 'status': 'ok', 'cost': dict(result.spent),
                           'gain': dict(result.credited), 'items': [[i, q] for i, q in result.granted][:24]})
        del history[HISTORY_MAX:]


class _Abort(Exception):
    def __init__(self, code, message):
        Exception.__init__(self, message)
        self.code = code
        self.message = message
