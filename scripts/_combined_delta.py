import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.environ.setdefault('TESTING', '1')
import logging; logging.disable(logging.CRITICAL)

import copy, unittest.mock as m
from app.core.services.soulmate_service import _fetch_d1, _fetch_d9
from app.core.analysis import dignity_resolver as dr
import app.core.reports.loyalty as lm

KID = '699b73a61aab59f217e67458'
natal = _fetch_d1(KID)
d9    = _fetch_d9(KID, natal)

def noop(n, d9=None): pass

# Neither dignity nor affliction
bare = copy.deepcopy(natal)
bare.pop('dignity_resolved', None)
with m.patch.object(dr, 'enrich_natal_with_dignity', side_effect=noop), \
     m.patch.object(lm, 'aff_mult', return_value=1.0):
    rn = lm.generate_loyalty_report(bare, navamsa=d9)
sn = rn.get('summary', {})

# Both active (normal run)
rb = lm.generate_loyalty_report(natal, navamsa=d9)
sb = rb.get('summary', {})

print(f"Neither : overall={sn['overall_score']}  cheating_risk={sn['cheating_risk_pct']}")
print(f"Both    : overall={sb['overall_score']}  cheating_risk={sb['cheating_risk_pct']}")
print()
print(f"{'Dimension':<35} {'Neither':>9} {'Both':>9} {'Delta':>8}")
print('-' * 65)
for a, b in zip(sn.get('dimensions', []), sb.get('dimensions', [])):
    if isinstance(a, dict):
        k  = a.get('key', '?')
        vn = float(a.get('score', 0) or 0)
        vb = float(b.get('score', 0) or 0)
    else:
        k, vn, vb = str(a), 0.0, 0.0
    dl = vb - vn
    flag = '  <--' if dl != 0 else ''
    print(f"{k:<35} {vn:>9.1f} {vb:>9.1f} {dl:>+8.1f}{flag}")

d_ov = float(sb['overall_score']) - float(sn['overall_score'])
d_cr = float(sb['cheating_risk_pct']) - float(sn['cheating_risk_pct'])
print()
print(f"COMBINED DELTA: overall={d_ov:+.1f}  cheating_risk={d_cr:+.1f}")


def noop(n, d9=None): pass

# Neither dignity nor affliction
bare = copy.deepcopy(natal)
bare.pop('dignity_resolved', None)
with m.patch.object(dr, 'enrich_natal_with_dignity', side_effect=noop), \
     m.patch.object(lm, 'aff_mult', return_value=1.0):
    rn = lm.generate_loyalty_report(bare, navamsa=d9)
sn = rn.get('summary', {})

# Both active (normal run)
rb = lm.generate_loyalty_report(natal, navamsa=d9)
sb = rb.get('summary', {})

print(f"Neither : overall={sn['overall_score']}  cheating_risk={sn['cheating_risk_pct']}")
print(f"Both    : overall={sb['overall_score']}  cheating_risk={sb['cheating_risk_pct']}")
print()
print(f"{'Dimension':<35} {'Neither':>9} {'Both':>9} {'Delta':>8}")
print('-' * 65)
for a, b in zip(sn.get('dimensions', []), sb.get('dimensions', [])):
    if isinstance(a, dict):
        k  = a.get('key', '?')
        vn = float(a.get('score', 0) or 0)
        vb = float(b.get('score', 0) or 0)
    else:
        k, vn, vb = str(a), 0.0, 0.0
    dl = vb - vn
    flag = '  <--' if dl != 0 else ''
    print(f"{k:<35} {vn:>9.1f} {vb:>9.1f} {dl:>+8.1f}{flag}")

d_ov = float(sb['overall_score']) - float(sn['overall_score'])
d_cr = float(sb['cheating_risk_pct']) - float(sn['cheating_risk_pct'])
print()
print(f"COMBINED DELTA: overall={d_ov:+.1f}  cheating_risk={d_cr:+.1f}")
