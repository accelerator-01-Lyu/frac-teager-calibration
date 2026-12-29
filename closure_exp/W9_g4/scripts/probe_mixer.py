# -*- coding: utf-8 -*-
"""Compare two mixer orientations on h1 alarm rate vs null, frozen thresholds."""
import sys, os, json
import numpy as np
sys.path.insert(0, r'D:\SCI_Agent_Workspace\15_Closure_Exp\shared')
import smfteo_shared as S
import run_e4_v2 as H

INV = S.load_inventory()
ROWS = [r for rows in INV['noise_pool'].values() for r in rows]
UTTS = INV['dev_utterances']
op01 = S.op_point(beta=0.01); op05 = S.op_point(beta=0.05)

def collect(orientation, n=1500, seed=2026122899):
    rng = np.random.default_rng(seed)
    frames = []
    for u in UTTS:
        if len(frames) >= n: break
        row = ROWS[rng.integers(len(ROWS))]
        s = H.load_audio(u['path'])
        nseg = H.read_noise_segment(row['file'], len(s), rng)
        if len(nseg) < len(s): nseg = np.pad(nseg, (0, len(s)-len(nseg)), mode='wrap')
        if orientation == 'A':
            s_hat = s - s.mean(); sd = s_hat.std(ddof=1)
            if sd > 1e-12: s_hat /= sd
            pn = nseg.var(ddof=1)
            g = 10 ** (S_SNR/20) * np.sqrt(pn)
            y = g * s_hat + nseg
        else:
            y, _, real = H.mix_at_snr(s, nseg, S_SNR)
        fr = S.frame_signal(y)
        act = H.active_mask(S.frame_signal(s))
        idx = np.where(act)[0]
        idx = H._even_pick(idx, H.MAX_ACTIVE_PER_UTT, rng)
        idx = idx[idx < fr.shape[0]]
        frames.extend(list(fr[idx]))
    return np.asarray(frames[:n])

S_SNR = -20.0
out = {}
pools = np.load(r'D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4\results\logs\pools.npz')
z0 = S.z_scores(pools['null'])
out['null'] = {'n': len(z0), 'mean': float(z0.mean()), 'sd': float(z0.std(ddof=1)),
               'far01': float((z0 > op01['tau']).mean()), 'far05': float((z0 > op05['tau']).mean())}
for ori in ('A', 'B'):
    f = collect(ori)
    z = S.z_scores(f)
    out['ori_'+ori] = {'n': len(z), 'mean': float(z.mean()), 'sd': float(z.std(ddof=1)),
                       'pd01': float((z > op01['tau']).mean()), 'pd05': float((z > op05['tau']).mean())}
p = r'D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4\results\logs\probe_mixer.json'
open(p, 'w', encoding='utf-8').write(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
