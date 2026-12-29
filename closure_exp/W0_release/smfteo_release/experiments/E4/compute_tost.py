import os  # injected by release builder
import pandas as pd, numpy as np, json
from scipy.stats import rankdata

p = (os.environ.get("SMFTEO_EXP_ROOT", "experiments") + r"\E4\run_v2_20261121_123205\records_checkpoint.csv")
cols = ['utt_id','speaker','snr_db','label','score_energy','score_teo_a1','score_d_star','score_raw_psi_d','score_fixed_05','score_energy']
df = pd.read_csv(p, usecols=cols)
print('rows', len(df))
methods = ['score_d_star','score_teo_a1','score_raw_psi_d','score_fixed_05','score_energy']

def auc_cell(g):
    y = g['label'].values
    out = {}
    npos = y.sum(); nneg = len(y)-npos
    for m in methods:
        r = rankdata(g[m].values)
        out[m] = (r[y==1].sum() - npos*(npos+1)/2)/(npos*nneg)
    return pd.Series(out)

cells = df.groupby(['utt_id','speaker','snr_db'], sort=False).apply(auc_cell).reset_index()
cells.to_csv((os.environ.get("SMFTEO_EXP_ROOT", "experiments") + r"\E4\e4_cell_auc_full.csv"), index=False)

best = {-5.0:'score_fixed_05', 0.0:'score_raw_psi_d', 5.0:'score_raw_psi_d', 10.0:'score_energy', 15.0:'score_energy'}
rng = np.random.default_rng(20261122)
res = {}
for snr, b in best.items():
    d = cells[cells.snr_db==snr].copy()
    d['diff'] = d['score_d_star'] - d[b]
    utts = d['utt_id'].unique()
    point = d['diff'].mean()
    boots = []
    for _ in range(2000):
        pick = rng.choice(utts, size=len(utts), replace=True)
        dd = d.set_index('utt_id').loc[pick]
        boots.append(dd['diff'].mean())
    lo95, hi95 = np.percentile(boots,[2.5,97.5])
    lo90, hi90 = np.percentile(boots,[5,95])
    res[str(snr)] = dict(baseline=b, point=float(point), ci95=[float(lo95),float(hi95)],
                         ci90=[float(lo90),float(hi90)], n_utt=int(len(utts)),
                         tost_pass_001=bool(lo90>-0.01 and hi90<0.01),
                         tost_pass_003=bool(lo90>-0.03 and hi90<0.03))
    print(snr, res[str(snr)])
json.dump(res, open((os.environ.get("SMFTEO_EXP_ROOT", "experiments") + r"\E4\e4_tost_full.json"),'w'), indent=1)
