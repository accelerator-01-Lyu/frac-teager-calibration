# -*- coding: utf-8 -*-
import sys, numpy as np, csv, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import q15replica as Q

rows = list(csv.reader(open(r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\rev\rev_bitcompare_v4_inputs.csv", encoding="utf-8")))
fr = np.array([int(x) for x in rows[0][1:]], dtype=np.int64)
w = np.array([Q.q15_mul(fr[i], int(Q.TABLES["FTQ_WIN"][i])) for i in range(400)])

spec = np.zeros((512, 2), dtype=np.int64)
for i in range(400): spec[i] = [w[i], 0]

# manual trace, mirror C source exactly
n = 512
# bitrev
j = 0
for i in range(1, n):
    bit = n >> 1
    while j & bit: j ^= bit; bit >>= 1
    j ^= bit
    if i < j: spec[[i, j]] = spec[[j, i]]

cos = Q.TABLES["FTQ_TW_COS"]; sin = Q.TABLES["FTQ_TW_SIN"]
stage = 2
while stage <= n:
    half = stage >> 1; step = n // stage
    for k in range(0, n, stage):
        for jj in range(half):
            tw = (jj * step) & (n // 2 - 1)
    # recompute properly
    for k in range(0, n, stage):
        for jj in range(half):
            tw = (jj * step) & (n // 2 - 1)
            cw = int(cos[tw]); sw = int(sin[tw])
            u_re, u_im = spec[k + jj]
            vr, vi = spec[k + jj + half]
            wr = (cw * vr - sw * vi) >> 15
            wi = (cw * vi + sw * vr) >> 15
            spec[k + jj] = [u_re + wr, u_im + wi]
            spec[k + jj + half] = [u_re - wr, u_im - wi]
    if True:
        for k in range(n):
            spec[k][0] >>= 1; spec[k][1] >>= 1
    print(f"level stage={stage} DC={spec[0]}")
    stage <<= 1
