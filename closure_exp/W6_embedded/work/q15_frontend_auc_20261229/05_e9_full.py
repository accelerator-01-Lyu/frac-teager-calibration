# -*- coding: utf-8 -*-
"""E9 stage-wise emulation (fixed_point.FixedDetector) on the FULL replay pool.
Chunked; outputs pooled + per-SNR AUC for float vs Q15-emulation on 628,580 frames.
Input scale: q/32768 (K=0 domain, E9 native); float reference dequantized q*4/32768.
"""
import sys, glob, json, numpy as np, pandas as pd
sys.path.insert(0, r'D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments')
sys.path.insert(0, r'D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E9')
from common import smfteo_core as core
import fixed_point as fp

D = r'D:\SCI_Agent_Workspace\15_Closure_Exp\W6_embedded\work'
OUT = D + r'\q15_frontend_auc_20261229'

def float_batch_psi(frames, alpha):
    n = frames.shape[1]
    omega = core._freq_angular(n, 1.0/16000)
    m1 = core._multiplier(omega, alpha); m2 = core._multiplier(omega, 2.0*alpha)
    F = np.fft.fft(frames, axis=1)
    da = np.fft.ifft(F * m1[None, :], axis=1).real
    d2a = np.fft.ifft(F * m2[None, :], axis=1).real
    inst = da * da - frames * d2a
    k = int(round(0.20 * n))
    return inst[:, k:n-k].mean(axis=1)

def auc_rank(s, y):
    s = np.asarray(s, dtype=float); y = np.asarray(y)
    n1 = int((y == 1).sum()); n0 = int((y == 0).sum())
    r = pd.Series(s).rank(method='average').to_numpy()
    u = r[y == 1].sum() - n1 * (n1 + 1) / 2.0
    return u / (n0 * n1)

import re
chunks = sorted(glob.glob(D + r'\frames_chunk_*.bin'),
                key=lambda p: int(re.search(r'chunk_(\d+)', p).group(1)))
det = fp.FixedDetector(bits=15, policy='saturate', edge_frac=0.20,
                        out_scale=None, prod_bound=None)
res = {'frames': 0, 'pooled': {}, 'per_snr': {}}
acc = {'f': [], 'e9': [], 'snr': [], 'y': []}
CHUNK_FRAMES = 20000
for c in chunks:
    x = np.fromfile(c, dtype=np.int16)
    n = (len(x) // 400) * 400
    q = x[:n].reshape(-1, 400)
    fr_full = q.astype(np.float64) * 4.0 / 32768.0
    fr_e9 = q.astype(np.float64) / 32768.0
    n_frames = fr_full.shape[0]
    for s in range(0, n_frames, CHUNK_FRAMES):
        e = min(s + CHUNK_FRAMES, n_frames)
        psi_f = float_batch_psi(fr_full[s:e], 0.20)
        psi_e9 = det.frames_psi_batch(fr_e9[s:e], 0.20)[0] * 16.0
        acc['f'].append(psi_f); acc['e9'].append(psi_e9)
        print(f'{c.split(chr(92))[-1]} [{s}:{e}] done', flush=True)
f = np.concatenate(acc['f']); e9 = np.concatenate(acc['e9'])
print('frames scored:', len(f), 'corr:', float(np.corrcoef(f, e9)[0, 1]), flush=True)
np.save(OUT + r'\scores_e9_full.npy', e9)
# labels: aligned order = numeric chunk order; use the subagent's aligned part CSVs
df = pd.concat([pd.read_csv(p) for p in sorted(glob.glob(OUT + r'\scores_float_q15_part*.csv'))],
               ignore_index=True)
y = df['label'].to_numpy(); snr = df['snr_db'].to_numpy()
f_ref = df['score_float'].to_numpy()
print('alignment sanity corr(my_float, csv_float):',
      float(np.corrcoef(f, f_ref)[0, 1]), flush=True)
if len(y) != len(f):
    raise SystemExit(f'length mismatch: my={len(f)} csv={len(y)}')
res['frames'] = int(len(f))
res['pooled'] = {'auc_float': float(auc_rank(f, y)), 'auc_e9': float(auc_rank(e9, y)),
                 'delta': float(auc_rank(e9, y) - auc_rank(f, y))}
for s in sorted(set(snr.tolist())):
    m = snr == s
    res['per_snr'][str(s)] = {'n': int(m.sum()),
                              'auc_float': float(auc_rank(f[m], y[m])),
                              'auc_e9': float(auc_rank(e9[m], y[m])),
                              'delta': float(auc_rank(e9[m], y[m]) - auc_rank(f[m], y[m]))}
with open(OUT + r'\e9_full_auc.json', 'w', encoding='utf-8') as fh:
    json.dump(res, fh, indent=2, ensure_ascii=False)
print(json.dumps(res, indent=2))
