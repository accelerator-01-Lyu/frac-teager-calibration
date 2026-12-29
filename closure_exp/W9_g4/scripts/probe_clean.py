# -*- coding: utf-8 -*-
"""Orientation C: clean speech active frames (no added noise), alarm vs null."""
import sys, json
import numpy as np
sys.path.insert(0, r'D:\SCI_Agent_Workspace\15_Closure_Exp\shared')
import smfteo_shared as S
import run_e4_v2 as H

INV = S.load_inventory()
ROWS = [r for rows in INV['noise_pool'].values() for r in rows]
UTTS = INV['dev_utterances']
op01 = S.op_point(beta=0.01); op05 = S.op_point(beta=0.05)

rng = np.random.default_rng(2026122898)
frames = []
for u in UTTS:
    if len(frames) >= 1500: break
    s = H.load_audio(u['path'])
    fr = S.frame_signal(s)
    act = H.active_mask(fr)
    idx = np.where(act)[0]
    idx = H._even_pick(idx, H.MAX_ACTIVE_PER_UTT, rng)
    idx = idx[idx < fr.shape[0]]
    frames.extend(list(fr[idx]))
f = np.asarray(frames[:1500])
z = S.z_scores(f)
pools = np.load(r'D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4\results\logs\pools.npz')
z0 = S.z_scores(pools['null'])
out = {'clean_speech': {'n': len(z), 'mean': float(z.mean()), 'sd': float(z.std(ddof=1)),
                        'pd01': float((z > op01['tau']).mean()), 'pd05': float((z > op05['tau']).mean())},
       'null': {'n': len(z0), 'far01': float((z0 > op01['tau']).mean()), 'far05': float((z0 > op05['tau']).mean())}}
open(r'D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4\results\logs\probe_clean.json', 'w', encoding='utf-8').write(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
