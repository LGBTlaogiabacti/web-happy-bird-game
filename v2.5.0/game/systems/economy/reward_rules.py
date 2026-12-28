"""RewardEngine: how the game pays the player (data/shop/economy.json + data/shop/reward_rules.json).

* run payout   coins after every run, from pipes, medal, new best, events survived, power-ups. Capped per run
               and only paid once per run id (a run can never pay twice).
* rules        "when X happens give Y": achievements by tier, first weather discoveries by rarity, first random
               events, level milestones, secret pages, hidden birds. Each rule carries a "once" key template, so
               the same discovery can never pay twice - even if the game replays the event after a restart.
* loot         a small chance of a fragment at the end of a good run.

Nothing here knows how the game works: the integration layer translates game events into
    on_event('achievement', key=..., tier=...), on_event('weather_discovered', weather=..., rarity=...), ...
"""
import random

from systems.common.util import as_int, is_num
from systems.economy.transaction_manager import Transaction


class RunPayout(object):
    def __init__(self):
        self.eligible = False
        self.coins = 0
        self.lines = []            # [(label, amount)] for the game over screen
        self.fragments = {}
        self.bonus_percent = 0
        self.paid = False
        self.reason = ''

    @property
    def total_lines(self):
        return self.lines


class RewardEngine(object):
    def __init__(self, config, currency, transactions, store, rng=None):
        self.config = config
        self.currency = currency
        self.transactions = transactions
        self.store = store
        self.rng = rng or random.Random()
        self.rules = [r for r in config.reward_rules if self._rule_ok(r)]
        self.cfg = config.economy['run_rewards']
        self.loot = config.loot
        self.errors = []

    def _rule_ok(self, rule):
        grant = rule.get('grant')
        return (isinstance(rule.get('on'), str) and isinstance(grant, dict) and grant
                and all(c in self.currency.ids and is_num(a) and a > 0 for c, a in grant.items()))

    # -- run payout -------------------------------------------------------------------------------------------
    def compute_run(self, summary, bonus_percent=0):
        """The payout a finished run is worth (no side effects)."""
        cfg = self.cfg
        out = RunPayout()
        out.bonus_percent = int(bonus_percent)
        mode_cfg = cfg.get('modes', {}).get(summary.get('mode'), {'enabled': True, 'multiplier': 1.0})
        if not cfg.get('enabled', True) or not mode_cfg.get('enabled', True):
            out.reason = 'disabled'
            return out
        pipes, secs = int(summary.get('pipes', 0)), float(summary.get('secs', 0.0))
        if pipes < cfg.get('min_pipes', 3) and secs < cfg.get('min_secs', 10):
            out.reason = 'too_short'
            return out
        out.eligible = True
        base = cfg.get('base', 0)
        cap = cfg.get('pipe_cap', 80)
        pipe_coins = min(pipes, cap) * cfg.get('per_pipe', 1.0) + max(0, pipes - cap) * cfg.get('over_cap_rate', 0.5)
        lines = [('RUN', base + pipe_coins)]
        medal = summary.get('medal')
        if medal and cfg.get('medal_bonus', {}).get(medal):
            lines.append((medal.upper() + ' MEDAL', cfg['medal_bonus'][medal]))
        if summary.get('new_best') and cfg.get('new_best_bonus'):
            lines.append(('NEW BEST', cfg['new_best_bonus']))
        survived = int(summary.get('events_survived', 0))
        if survived and cfg.get('event_survived_bonus'):
            lines.append(('EVENTS', survived * cfg['event_survived_bonus']))
        powerups = min(int(summary.get('powerups', 0)), cfg.get('powerup_cap', 20))
        if powerups and cfg.get('powerup_bonus'):
            lines.append(('POWER-UPS', powerups * cfg['powerup_bonus']))
        multiplier = float(mode_cfg.get('multiplier', 1.0))
        raw = sum(a for _l, a in lines) * multiplier
        raw = min(raw, cfg.get('total_cap', 200))
        coins = int(round(raw))
        if bonus_percent:
            extra = int(round(coins * bonus_percent / 100.0))
            coins += extra
            if extra:
                lines.append(('BONUS +%d%%' % bonus_percent, extra))
        out.coins = max(0, coins)
        out.lines = [(label, int(round(amount))) for label, amount in lines if int(round(amount)) > 0]
        loot = self.loot.get('run_fragments') if isinstance(self.loot.get('run_fragments'), list) else []
        for drop in loot:
            if (drop.get('fragment') in self.currency.ids and pipes >= as_int(drop.get('min_pipes'), 0)
                    and summary.get('mode') in drop.get('modes', [summary.get('mode')])
                    and self.rng.random() < float(drop.get('chance', 0))):
                out.fragments[drop['fragment']] = out.fragments.get(drop['fragment'], 0) + as_int(drop.get('amount'), 1, 1, 9)
                break                                              # at most one fragment per run
        return out

    def pay_run(self, summary, bonus_percent=0):
        """Compute and pay. Safe to call twice for the same run id: the second call pays nothing."""
        payout = self.compute_run(summary, bonus_percent)
        if not payout.eligible or not (payout.coins or payout.fragments):
            return payout
        credits = dict(payout.fragments)
        if payout.coins:
            credits['coins'] = payout.coins
        tx = Transaction('reward', 'RUN REWARD', credits=credits, once_key='run:%s' % summary.get('run_id', 'x'),
                         stat='runs_rewarded')
        result = self.transactions.execute(tx)
        payout.paid = result.ok
        if not result.ok:
            payout.coins, payout.lines, payout.fragments = 0, [], {}
            payout.reason = result.code
        return payout

    # -- rules ----------------------------------------------------------------------------------------------------
    @staticmethod
    def _matches(rule, data):
        for key, want in (rule.get('match') or {}).items():
            have = data.get(key)
            if isinstance(want, list):
                if have not in want:
                    return False
            elif have != want:
                return False
        if rule.get('every') and (not isinstance(data.get('level'), int) or data['level'] % int(rule['every'])):
            return False
        if rule.get('min_level') and (data.get('level') or 0) < int(rule['min_level']):
            return False
        return True

    def rewards_for(self, name, data):
        """[(rule, once key, grant)] that an event is worth, without paying."""
        out = []
        for rule in self.rules:
            if rule['on'] != name or not self._matches(rule, data):
                continue
            template = rule.get('once') or '%s:%s' % (rule.get('id', name), '{id}')
            try:
                key = template.format(**{k: v for k, v in data.items() if isinstance(k, str)})
            except (KeyError, IndexError, ValueError):
                continue
            out.append((rule, key[:60], dict(rule['grant'])))
        return out

    def on_event(self, name, **data):
        """Pay every matching rule once. Returns the list of TxResults that were paid."""
        paid = []
        for rule, key, grant in self.rewards_for(name, data):
            if self.store.has_claimed(key):
                continue
            tx = Transaction('reward', rule.get('label', rule.get('id', name)).upper()[:40],
                             credits={c: int(a) for c, a in grant.items()}, once_key=key)
            result = self.transactions.execute(tx)
            if result.ok:
                paid.append(result)
        return paid

    def pay_batch(self, events, label='EARLIER PROGRESS'):
        """Pay many events in ONE transaction (used once, to credit what an old save already proves).
        events: [(name, data dict)]. Returns the TxResult or None when nothing was owed."""
        credits, keys = {}, []
        for name, data in events:
            for _rule, key, grant in self.rewards_for(name, data):
                if key in keys or self.store.has_claimed(key):
                    continue
                keys.append(key)
                for cid, amount in grant.items():
                    credits[cid] = credits.get(cid, 0) + int(amount)
        if not keys:
            return None
        tx = Transaction('reward', label, credits=credits, once_keys=keys)
        return self.transactions.execute(tx)
