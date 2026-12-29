# -*- coding: utf-8 -*-
"""W9 G4 contamination redo - shared helpers (closed experiment).

Protocol (hard spec, R4.19):
  * Noise: drawn from the E4 empirical inventory pool at its reference second
    moment; the SNR mixer never scales the noise side (old bug scaled noise to
    meet SNR, inflating the -20 dB noise variance ~100x).
  * Voice: unit-power speech, amplitude factor g_s = 10^{SNR/20} sqrt(P_n),
    SNR defined as a power ratio  SNR_dB = 10 log10(P_s/P_n).  The
    complementary noise-side factor is 10^{-SNR/20}; at -20 dB the speech
    power is 1% of the noise power (g_s = 0.1 on the unit-power reference).
"""
import sys
sys.path.insert(0, r'D:\SCI_Agent_Workspace\15_Closure_Exp\shared')
import numpy as np
import smfteo_shared as S
import run_e4_v2 as H

INV = S.load_inventory()
NOISE_ROWS = [r for rows in INV['noise_pool'].values() for r in rows]
UTTS = INV['dev_utterances']
WIN = S.WIN
SNR_DB = -20.0
MAX_ACTIVE = H.MAX_ACTIVE_PER_UTT


def draw_null_frames(n, rng):
    """Calibration-pool recipe: one WIN-length noise segment per frame."""
    frames = []
    while len(frames) < n:
        row = NOISE_ROWS[rng.integers(len(NOISE_ROWS))]
        seg, _, _ = H.draw_noise([row], WIN, rng)
        frames.append(seg)
    return np.asarray(frames[:n], dtype=float)


def _mixed_target(utt, row, snr_db, rng):
    """Corrected mixer: noise held at reference; speech placed at target SNR.

    y = g_s * s_hat + n,  s_hat = s / sd(s),  g_s = 10^{SNR/20} sqrt(var(n)).
    Returns (h1_frames, active_idx, realized_snr_db).
    """
    s = H.load_audio(utt['path'])
    n = H.read_noise_segment(row['file'], len(s), rng)
    if len(n) < len(s):
        n = np.pad(n, (0, len(s) - len(n)), mode='wrap')
    s = s.astype(float)
    n = n.astype(float)

    s_hat = s - s.mean()
    sd_s = s_hat.std(ddof=1)
    if sd_s > 1e-12:
        s_hat = s_hat / sd_s
    p_n = n.var(ddof=1)
    g_s = (10.0 ** (snr_db / 20.0)) * np.sqrt(p_n)
    y = g_s * s_hat + n

    y_frames = S.frame_signal(y)
    active = H.active_mask(S.frame_signal(s))
    idx = np.where(active)[0]
    idx = H._even_pick(idx, MAX_ACTIVE, rng)
    idx = idx[idx < y_frames.shape[0]]
    realized = 10.0 * np.log10(g_s ** 2 / p_n) if p_n > 1e-12 else float('nan')
    return y_frames[idx], realized


def build_target_pool(n_h1, snr_db, seed):
    rng = np.random.default_rng(seed)
    h1, snrs = [], []
    taken = 0
    for u in UTTS:
        if taken >= n_h1:
            break
        row = NOISE_ROWS[rng.integers(len(NOISE_ROWS))]
        yf, real = _mixed_target(u, row, snr_db, rng)
        if yf.size == 0:
            continue
        h1.append(yf)
        snrs.append(real)
        taken += yf.shape[0]
    return np.concatenate(h1), float(np.nanmean(snrs))


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return (float('nan'), float('nan'))
    p = k / n
    den = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / den
    half = z * np.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / den
    return (center - half, center + half)
