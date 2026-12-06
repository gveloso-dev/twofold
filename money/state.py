"""What /api/state returns: the plan months, transactions, recurring, alerts and settings, for one person viewing."""
import datetime as dt
from . import store, plan, budget, recurring, notify


def build(con, preview=None, viewer=None):
    real = dt.date.today()
    P = plan.compute(con, preview=preview, viewer=viewer)
    today = dt.date.fromisoformat(P['today'])
    B = budget.build(con, P, today, real, viewer)
    R = recurring.view(con, P, today, P['bills'])
    alerts = notify.build(con, P, B, R, today)
    S = lambda k, d=None: store.setting(con, k, d)
    names = S('names', []) or []
    household = S('household') or {}
    people = [dict({'name': n, 'initial': n[:1].upper(), 'color': ['#0A84FF', '#FF375F', '#30D158', '#BF5AF2'][i % 4]},
                   **(household.get(n) or {})) for i, n in enumerate(names)]
    keep = ('today', 'totals', 'accounts', 'all_accounts', 'items', 'monthly', 'txns', 'last_sync', 'has_keys', 'manual', 'bills', 'pay')
    out = {k: P[k] for k in keep}
    drop = ('pfc', 'pfc_detail', 'category', 'user_category', 'item_id', 'subtype_', 'reviewed_')
    out['txns'] = [{k: v for k, v in t.items() if k not in drop and v is not None} for t in P['txns']]
    fun = S('fun') or {}
    fun = dict(fun, rules={m: w for m, w in (fun.get('rules') or {}).items() if w == viewer})  # only your own fun rules
    out['settings'] = dict(P['settings'], fun=fun, alerts=S('alerts', {}) or {}, money_dates=S('money_dates', []) or [],
                           extra=S('extra', {}) or {}, onboarded=S('onboarded'), mode=S('mode') or ('bank' if P['items'] else 'manual'),
                           hysa_match=S('hysa_match') or 'SAVINGS', income=S('income'))
    out.update(months=B['months'], lines=B['lines'], pay=B['pay'], recurring=R, alerts=alerts,
               household={'names': names, 'people': people}, who=viewer if viewer in names else None,
               demo=store.DEMO, kinds=notify.KINDS, fresh=not B['lines'])
    return out
