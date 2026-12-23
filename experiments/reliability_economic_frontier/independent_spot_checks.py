"""Independent spot checks of headline claims (direct engine calls, not the experiment's evaluate())."""
import sys, json
from pathlib import Path; HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parents[1])); sys.path.insert(0, str(HERE))
import numpy as np
from suryasetu.experiments.fullsite import engine as EN
from suryasetu.experiments.stage13 import diagnose as DG
import relecon as R, run_experiments as RX
ctx = EN.Context(); j = R.judge_cfg()
S = json.load(open(HERE / 'scenario_results.json'))
base = R.LG.solve_raw(ctx, j)
orders = RX.enrolment_orders(ctx, ctx.prices['P-DAM'], base['base']['flows']['FDR-01'])
o = orders['network_contribution']['order']
def mv(cfg, order=None):
    saved = ctx.home_order
    if order: ctx.home_order = list(order)
    try: return DG.min_violation(ctx, cfg)
    finally: ctx.home_order = saved
out = {}
# 1 threshold minimality (targeted 48 %, random 88 %)
out['targeted_47'] = mv(R.with_(j, bess=0, res_pct=47), o); out['targeted_48'] = mv(R.with_(j, bess=0, res_pct=48), o)
out['random_87'] = mv(R.with_(j, bess=0, res_pct=87)); out['random_88'] = mv(R.with_(j, bess=0, res_pct=88))
# 2 max feasible margin bracket
out['m99.06'] = mv(R.with_(j, bess=0, res_pct=100, margin_pct=99.06)); out['m99.05'] = mv(R.with_(j, bess=0, res_pct=100, margin_pct=99.05))
# 3 BESS-1 has zero effect on FDR-01: delta of BESS components aggregated at FDR-01
bl = {d['leaf']: d['delta'] for d in R.LG.deltas(base) if d['sector'] == 'bess'}
fl = R.NW.aggregate(base['inp'].net, bl) if bl else {'FDR-01': np.zeros(96)}
out['bess_fdr01_max_abs_kw'] = float(np.abs(fl['FDR-01']).max())
# 4 net value of targeted FLEX recomputed from its components in comparison rows
r = next(x for x in S['rows'] if x['strategy'] == 'FLEX order=network_contribution')
out['tgt_net_A_recalc'] = r['A_procurement_reduction_rs'] - r['programme_cost_rs_day_eq'] - r['transaction_rs'] - r['rewards_paid_A_rs'] - r['bess1_annualised_rs_day_eq']
out['tgt_net_A_reported'] = r['net_value_A_rs_day_eq']
# 5 targeted run re-solved directly through the engine
saved = ctx.home_order; ctx.home_order = list(o)
eo = EN.run(ctx, R.with_(j, bess=0, res_pct=48, name='relecon order network_contribution p48')); ctx.home_order = saved
out['tgt_engine_status'] = eo['plan']['status']; out['tgt_engine_A'] = eo['economics']['modelled_procurement_cost_reduction_rs']
out['tgt_engine_prog'] = eo['economics']['residential_programme_rs_day_eq']
(HERE / 'independent_spot_checks.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))
