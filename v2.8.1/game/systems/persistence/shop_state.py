"""The persisted Shop & Inventory state: defaults, validation, repair and versioned migration.

Everything the shop remembers lives in ONE dict, stored as save['shop'] inside happybird_save.json:

    schema        int     version of THIS dict (independent from the save file's own version)
    created       float   timestamp of the first start of the shop
    seed          int     per-player seed: makes rotations deterministic but different for everyone
    wallet        {currency id: int}              every balance (coins, gems, fragments, ...)
    inventory     {item id: {qty, acquired, method, meta}}
    equipment     {slot id: [item id, ...]}
    armed         [consumable item id, ...]       consumables waiting for the next eligible run
    rotation      {daily/weekly: {key, slots}, recent: {...}}
    daily_rewards {last_claim, index, total, cycles}
    history       [transaction records]           newest first, capped
    stats         counters (purchases, coins spent, ...)
    claimed       [idempotency keys]              one-time rewards that were already paid
    requests      [request ids]                   recent purchase requests (double-spend guard)
    seen          [item ids]                      items the player has looked at (NEW badges)
    usage         [per-run item usage]            gameplay history of items
    last_seen_ts  float   latest time ever seen (wrong-clock protection)

clean_state() never raises: whatever the file holds, the result is a valid state.
"""
import copy
import time

from systems.common.util import as_int, as_str, is_num, stable_seed

SCHEMA_VERSION = 1

HISTORY_MAX = 200
CLAIMED_MAX = 4000
REQUESTS_MAX = 64
USAGE_MAX = 100
SEEN_MAX = 600
BALANCE_MAX = 999999999
QTY_MAX = 99999

STAT_KEYS = ('purchases', 'coins_spent', 'gems_spent', 'fragments_collected', 'items_unlocked',
             'consumables_used', 'bundles_purchased', 'coins_earned', 'gems_earned', 'daily_claims',
             'crafted', 'runs_rewarded')


def default_stats():
    return {key: 0 for key in STAT_KEYS}


def default_state(now=None, seed=None):
    now = time.time() if now is None else now
    return {
        'schema': SCHEMA_VERSION,
        'created': float(now),
        'seed': int(seed) if seed is not None else stable_seed('happybird', now, id(object())),
        'wallet': {},
        'inventory': {},
        'equipment': {},
        'armed': [],
        'rotation': {},
        'daily_rewards': {'last_claim': '', 'index': 0, 'total': 0, 'cycles': 0},
        'history': [],
        'stats': default_stats(),
        'claimed': [],
        'requests': [],
        'seen': [],
        'usage': [],
        'last_seen_ts': 0.0,
        'last_level_credit': 0,
        'welcomed': False,
        'ui': {},
    }


# -- migration -------------------------------------------------------------------------------------
# MIGRATIONS[n] upgrades a dict of schema n to schema n+1 (in place). Version 1 is the first schema, so
# the table starts empty; a future change adds one function here and bumps SCHEMA_VERSION. The
# framework is exercised by the tests with a temporary migration.
MIGRATIONS = {}


def migrate(raw):
    """Bring `raw` (a dict from any older schema) up to SCHEMA_VERSION. Returns (raw, steps_applied)."""
    version = as_int(raw.get('schema'), 0, 0, 10 ** 6)
    steps = 0
    while version < SCHEMA_VERSION:
        step = MIGRATIONS.get(version)
        if step is not None:
            try:
                step(raw)
            except Exception:                                   # a broken step must not lose the whole state
                break
        version += 1
        steps += 1
    raw['schema'] = SCHEMA_VERSION
    return raw, steps


# -- repair ---------------------------------------------------------------------------------------
def _clean_id_list(raw, limit, maxlen=60):
    out, seen = [], set()
    if isinstance(raw, list):
        for v in raw:
            if isinstance(v, str) and 0 < len(v) <= maxlen and v not in seen:
                seen.add(v)
                out.append(v)
            if len(out) >= limit:
                break
    return out


def _clean_meta(raw):
    out = {}
    if isinstance(raw, dict):
        for k, v in list(raw.items())[:12]:
            if isinstance(k, str) and len(k) <= 24 and (isinstance(v, (str, bool)) or is_num(v)):
                out[k] = v[:60] if isinstance(v, str) else v
    return out


def _clean_history(raw):
    out = []
    if not isinstance(raw, list):
        return out
    for rec in raw[:HISTORY_MAX]:
        if not isinstance(rec, dict):
            continue
        item = {'id': as_str(rec.get('id'), '', 40), 'ts': float(rec['ts']) if is_num(rec.get('ts')) else 0.0,
                'kind': as_str(rec.get('kind'), 'purchase', 16), 'label': as_str(rec.get('label'), '', 60),
                'status': as_str(rec.get('status'), 'ok', 12)}
        for field in ('cost', 'gain'):
            value = rec.get(field)
            item[field] = ({k: as_int(v) for k, v in value.items() if isinstance(k, str)}
                           if isinstance(value, dict) else {})
        items = rec.get('items')
        item['items'] = [[as_str(e[0], '', 60), as_int(e[1], 1, 1, QTY_MAX)] for e in items[:24]
                         if isinstance(e, (list, tuple)) and len(e) == 2 and isinstance(e[0], str)] \
            if isinstance(items, list) else []
        out.append(item)
    return out


def _clean_rotation(raw):
    out = {}
    if not isinstance(raw, dict):
        return out
    for section in ('daily', 'weekly'):
        block = raw.get(section)
        if not isinstance(block, dict):
            continue
        slots = []
        for slot in block.get('slots', [])[:24] if isinstance(block.get('slots'), list) else []:
            if isinstance(slot, dict) and isinstance(slot.get('item'), str):
                slots.append({'item': slot['item'][:60], 'discount': as_int(slot.get('discount'), 0, 0, 90)})
        key = as_str(block.get('key'), '', 16)
        if key:
            out[section] = {'key': key, 'slots': slots}
    recent = raw.get('recent')
    if isinstance(recent, dict):
        out['recent'] = {}
        for section in ('daily', 'weekly'):
            sets = recent.get(section)
            if isinstance(sets, list):
                out['recent'][section] = [_clean_id_list(s, 24) for s in sets[:6] if isinstance(s, list)]
    return out


def _clean_usage(raw):
    out = []
    if isinstance(raw, list):
        for rec in raw[:USAGE_MAX]:
            if isinstance(rec, dict):
                out.append({'run': as_int(rec.get('run'), 0), 'mode': as_str(rec.get('mode'), '', 24),
                            'ts': float(rec['ts']) if is_num(rec.get('ts')) else 0.0,
                            'items': _clean_id_list(rec.get('items'), 12), 'coins': as_int(rec.get('coins'), 0),
                            'score': as_int(rec.get('score'), 0)})
    return out


def clean_state(raw, now=None):
    """A fully valid state built from whatever was stored (None, garbage, an older schema...)."""
    now = time.time() if now is None else now
    state = default_state(now)
    if not isinstance(raw, dict) or not raw:
        return state
    raw = copy.deepcopy(raw)
    raw, _steps = migrate(raw)

    state['created'] = float(raw['created']) if is_num(raw.get('created')) and raw['created'] > 0 else now
    if is_num(raw.get('seed')) and int(raw['seed']) != 0:
        state['seed'] = int(raw['seed'])

    wallet = raw.get('wallet')
    if isinstance(wallet, dict):
        for cid, amount in wallet.items():
            if isinstance(cid, str) and 0 < len(cid) <= 40 and is_num(amount):
                state['wallet'][cid] = as_int(amount, 0, 0, BALANCE_MAX)        # never negative, never absurd

    inventory = raw.get('inventory')
    if isinstance(inventory, dict):
        for iid, rec in list(inventory.items())[:2000]:
            if not isinstance(iid, str) or not isinstance(rec, dict):
                continue
            qty = as_int(rec.get('qty'), 1, 0, QTY_MAX)
            if qty <= 0:
                continue
            state['inventory'][iid] = {'qty': qty,
                                       'acquired': float(rec['acquired']) if is_num(rec.get('acquired')) else now,
                                       'method': as_str(rec.get('method'), 'unknown', 24),
                                       'meta': _clean_meta(rec.get('meta'))}

    equipment = raw.get('equipment')
    if isinstance(equipment, dict):
        for slot, ids in equipment.items():
            if isinstance(slot, str) and len(slot) <= 40:
                state['equipment'][slot] = _clean_id_list(ids, 8)

    state['armed'] = _clean_id_list(raw.get('armed'), 8)
    state['rotation'] = _clean_rotation(raw.get('rotation'))

    daily = raw.get('daily_rewards')
    if isinstance(daily, dict):
        last = as_str(daily.get('last_claim'), '', 10)
        state['daily_rewards'] = {'last_claim': last if len(last) == 10 and last[4:5] == '-' else '',
                                  'index': as_int(daily.get('index'), 0, 0, 10 ** 6),
                                  'total': as_int(daily.get('total'), 0, 0, 10 ** 7),
                                  'cycles': as_int(daily.get('cycles'), 0, 0, 10 ** 6)}

    state['history'] = _clean_history(raw.get('history'))
    stats = raw.get('stats')
    if isinstance(stats, dict):
        for key in STAT_KEYS:
            state['stats'][key] = as_int(stats.get(key), 0, 0, 10 ** 12)
    state['claimed'] = _clean_id_list(raw.get('claimed'), CLAIMED_MAX)
    state['requests'] = _clean_id_list(raw.get('requests'), REQUESTS_MAX)[-REQUESTS_MAX:]
    state['seen'] = _clean_id_list(raw.get('seen'), SEEN_MAX)
    state['usage'] = _clean_usage(raw.get('usage'))
    state['last_seen_ts'] = float(raw['last_seen_ts']) if is_num(raw.get('last_seen_ts')) and raw['last_seen_ts'] > 0 else 0.0
    state['last_level_credit'] = as_int(raw.get('last_level_credit'), 0, 0, 10 ** 5)
    state['welcomed'] = bool(raw.get('welcomed', False))
    ui = raw.get('ui')
    if isinstance(ui, dict):
        state['ui'] = {k: v for k, v in list(ui.items())[:12]
                       if isinstance(k, str) and (isinstance(v, (str, bool)) or is_num(v))}
    return state
