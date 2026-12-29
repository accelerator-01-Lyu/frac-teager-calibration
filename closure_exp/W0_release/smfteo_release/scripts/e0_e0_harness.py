# -*- coding: utf-8 -*-
"""
E0 synthetic theory self-check — shared harness.

Boundary (EXPERIMENT_CONTRACT.md):
- Only imports experiments/common; the operator law, multiplier principal
  branch, bias law, alpha grid and metrics come from common. This module only
  vectorizes the per-alpha evaluation loop and assembles synthetic cells.
- Does NOT touch experiments/common, the manuscript tree, or the contract.

Operator reuse map
------------------
- multiplier principal branch / DC=0 : common.smfteo_core._multiplier
- Psi_alpha assembly (D^a x)^2 - x D^{2a} x : mirrors core.psi_alpha exactly
  (verified to bitwise match in scratch/bench_batch.py)
- B(alpha) = (1-cos pi a) M(a)        : common.smfteo_core.bias_B
- working null variance §2.6          : common.smfteo_core.null_variance_working
- alpha grid [0,1.5] step 0.01        : common.smfteo_core.alpha_grid
- alpha_D* / alpha_SNR*               : common.baselines
- AUC / EER / P_D / d' / bootstrap    : common.metrics
- synthesis                           : common.synth
"""
from __future__ import annotations

import pathlib
import sys

import numpy as np
from scipy import stats

# --- path bootstrap: import experiments/common only -------------------------
EXPERIMENTS_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(EXPERIMENTS_ROOT) not in sys.path:
    sys.path.insert(0, str(EXPERIMENTS_ROOT))

from common import smfteo_core as core  # noqa: E402
from common import synth  # noqa: E402
from common import baselines  # noqa: E402
from common import metrics  # noqa: E402

# ---------------------------------------------------------------------------
# Frozen protocol configuration (recorded in every manifest)
# ---------------------------------------------------------------------------
FS = core.FS_TARGET                      # 16000 Hz
N_FRAME = 1024                           # 64 ms; 19.2 carrier periods at 300 Hz
DT = 1.0 / FS
EDGE_FRAC = 0.20                         # trim FFT wrap-around transients
# Carrier on an exact FFT bin: fs/N = 15.625 Hz, k=20 -> 312.5 Hz,
# exactly 20.0 carrier periods per frame (bin alignment avoids spectral
# leakage; audit item c). 300 Hz fell on bin 19.2 and was not aligned.
F_S_HZ = 20.0 * FS / N_FRAME
OMEGA_S = 2.0 * np.pi * F_S_HZ
A_S = 1.0                                # tone amplitude
SNR_DB = 0.0
GRID = core.alpha_grid()                 # [0, 1.5] step 0.01, locked
BETA = 0.05

# Band ratios mirror DETECTION_THEORY §6 (carrier/band-edge ~ 1/2) so the
# deflection/SNR optima are interior rather than clamped to the alpha=0
# boundary (COUNTEREXAMPLES §3(e)). Values recorded in every manifest.
NOISE_PARAMS = {
    "white": {"f_band_hz": 600.0},
    "butterworth": {"order": 2, "cutoff_hz": 450.0},
    "pink": {"f_lo_hz": 50.0, "f_hi_hz": 600.0},
    "two_band": {"f_a_hz": 200.0, "f_b_hz": 400.0, "bandwidth_hz": 40.0},
}
NOISE_KINDS = ("white", "butterworth", "pink", "two_band")
SIGNAL_KINDS = ("tone", "amfm")

# Realization counts (recorded in manifest; synthetic split: dev null for
# bias/variance calibration only, held-out null + H1 for scoring).
COUNT_PILOT = {"dev_null": 120, "test_null": 150, "test_h1": 150}
COUNT_FULL = {"dev_null": 80, "test_null": 120, "test_h1": 120}


# ---------------------------------------------------------------------------
# Precomputed multiplier matrices (shared branch law from core._multiplier)
# ---------------------------------------------------------------------------
def build_multipliers(n: int):
    omega = core._freq_angular(n, DT)
    ma = np.stack([core._multiplier(omega, float(a)) for a in GRID])
    m2 = np.stack([core._multiplier(omega, float(2.0 * float(a))) for a in GRID])
    return ma, m2


def sweep_psi(x: np.ndarray, ma: np.ndarray, m2: np.ndarray) -> np.ndarray:
    """Per-alpha interior-mean Psi_alpha(x), vectorized over GRID.

    Assembly mirrors core.psi_alpha: inst = (D^a x)^2 - x D^{2a} x; the
    interior mean trims EDGE_FRAC at each endpoint.
    """
    x = np.asarray(x, dtype=float)
    n = x.size
    X = np.fft.fft(x)
    U = np.fft.ifft(ma * X[None, :], axis=1).real
    V = np.fft.ifft(m2 * X[None, :], axis=1).real
    inst = U ** 2 - x[None, :] * V
    k = int(round(EDGE_FRAC * n))
    if k > 0:
        inst = inst[:, k:n - k]
    return inst.mean(axis=1)


# ---------------------------------------------------------------------------
# Oracle PSD and spectral moments (design S2, normalized to variance 1)
# ---------------------------------------------------------------------------
def oracle_moment_fn(kind: str, params: dict | None = None,
                     n: int = N_FRAME):
    """Return moment_fn(q)=M(q) and (f, P) one-sided cyclic oracle PSD.

    Discrete-bin口径 (audit item a): the realized noise lives on the N-point
    FFT grid; the oracle moment is a one-sided bin sum with Nyquist folding,
    normalized so M(0)=E[n^2]=1. The continuous-grid integral is kept only as
    a cross-check in the report. Production moment helper is
    core.moment_one_sided_cyclic.
    """
    params = dict(params or NOISE_PARAMS[kind])
    omega = core._freq_angular(n, DT)
    s2 = np.maximum(synth.noise_s2(kind, omega, params), 0.0)
    pos = omega >= 0
    w = omega[pos]
    s = s2[pos]
    f = w / (2.0 * np.pi)
    df = float(f[1] - f[0]) if f.size > 1 else 1.0
    P = 2.0 * s
    m0 = float(np.sum(P) * df)
    Pn = P / m0 if m0 > 0 else P

    def moment_fn(q: float) -> float:
        return core.moment_one_sided_cyclic(Pn, f, float(q))

    return moment_fn, f, Pn


def theory_curves(kind: str, params: dict | None = None) -> dict:
    """Predicted theory curves on GRID: B, working var, D, AUC_th, argmaxes."""
    moment_fn, f, P = oracle_moment_fn(kind, params)
    M = np.array([moment_fn(float(a)) for a in GRID])
    B = np.array([core.bias_B(float(a), moment_fn(float(a))) for a in GRID])
    var_work = np.array([core.null_variance_working(moment_fn, float(a))
                         for a in GRID])
    c = np.array([core.signal_constant(float(a)) for a in GRID])
    mu_s = c * EFF_A_S ** 2 * OMEGA_S ** (2.0 * GRID)
    sigma0 = np.sqrt(np.maximum(var_work, 1e-300))
    D = mu_s / sigma0
    auc_th = stats.norm.cdf(D / np.sqrt(2.0))
    d_star = baselines.alpha_d_star(moment_fn, OMEGA_S, EFF_A_S, GRID)
    snr_star = baselines.alpha_snr_star(moment_fn, OMEGA_S, EFF_A_S, GRID)
    return {
        "kind": kind,
        "grid": GRID,
        "M": M, "B": B, "var_work": var_work, "mu_s": mu_s,
        "D": D, "auc_th": auc_th,
        "alpha_D_star": d_star["alpha"], "D_at_Dstar": d_star["D"],
        "alpha_SNR_star": snr_star["alpha"], "snr_at_SNRstar": snr_star["snr"],
        "moment_fn": moment_fn, "f": f, "P": P,
    }


# ---------------------------------------------------------------------------
# Realization generation
# ---------------------------------------------------------------------------
def _noise(kind: str, seed: int, params: dict | None = None) -> np.ndarray:
    raw = synth.synthesize_noise(kind, N_FRAME, fs=FS, seed=seed,
                                 params=params or NOISE_PARAMS[kind],
                                 variance=1.0)
    # E0-side empirical variance normalization.
    # ISSUE E0-ISS-001 (logged, common untouched): synthesize_noise estimates
    # its analytic second moment with the discrete FFT bin spacing; the
    # realized Parseval variance differs by a sampling-rate factor, leaving
    # Var(n)=variance/fs instead of `variance`. We rescale each realization
    # to its measured second moment here; the shared common code is not
    # modified. Oracle moments are normalized to M(0)=1 to match.
    v = float(np.var(raw))
    if v > 0.0:
        raw = raw * np.sqrt(1.0 / v)
    return raw


def mix_signal_scale(signal: np.ndarray, noise: np.ndarray,
                     snr_db: float) -> np.ndarray:
    """Mix at target SNR keeping the noise level unchanged.

    Detection protocol: the H1 mixture carries the same noise level as the
    H0 null, so the null bias B(alpha) subtracted by Z matches the mixture
    noise bias. The signal is scaled to reach target SNR; scaling the noise
    instead would leave a residual -(1-c^2)B in Z that grows with alpha
    (found in pilot iteration preflight-002).
    """
    noi_p = float(np.var(noise))
    sig_p = float(np.var(signal))
    if noi_p <= 0 or sig_p <= 0:
        return signal.copy()
    target_sig_p = noi_p * (10.0 ** (snr_db / 10.0))
    scale = np.sqrt(target_sig_p / sig_p)
    return signal * scale + noise


# Effective signal amplitude after the signal-scaling mix (noise var = 1).
_TONE_POWER = A_S ** 2 / 2.0
_SIG_SCALE = float(np.sqrt(1.0 * (10.0 ** (SNR_DB / 10.0)) / _TONE_POWER))
EFF_A_S = A_S * _SIG_SCALE


def _signal(signal_kind: str, seed: int) -> np.ndarray:
    if signal_kind == "tone":
        return synth.make_tone(N_FRAME, FS, F_S_HZ, amplitude=A_S,
                               phase=0.0)
    if signal_kind == "amfm":
        return synth.make_amfm(N_FRAME, FS, f0_hz=F_S_HZ, amplitude=A_S,
                               f_mod_hz=5.0, depth_fm=30.0, depth_am=0.3,
                               f_am_hz=3.0, seed=seed)
    raise ValueError(signal_kind)


def sweep_psi_inst(x: np.ndarray, ma: np.ndarray, m2: np.ndarray) -> np.ndarray:
    """Interior instantaneous Psi matrix (n_alpha, n_interior), for the
    §2.6 instantaneous-variance Monte-Carlo calibration."""
    x = np.asarray(x, dtype=float)
    n = x.size
    X = np.fft.fft(x)
    U = np.fft.ifft(ma * X[None, :], axis=1).real
    V = np.fft.ifft(m2 * X[None, :], axis=1).real
    inst = U ** 2 - x[None, :] * V
    k = int(round(EDGE_FRAC * n))
    if k > 0:
        inst = inst[:, k:n - k]
    return inst


def build_design_s2_fft(kind: str, n: int,
                        params: dict | None = None) -> np.ndarray:
    """Two-sided design S2 on the N-point FFT grid (GLRT whitening reference)."""
    params = params or NOISE_PARAMS[kind]
    omega = core._freq_angular(n, DT)
    return np.maximum(synth.noise_s2(kind, omega, params), 0.0)


def generate_cell(kind: str, signal_kind: str, seed: int, counts: dict,
                  ma: np.ndarray, m2: np.ndarray,
                  s2_fft: np.ndarray | None = None) -> dict:
    """One (noise, signal, seed) cell: dev null calibration + held-out scoring.

    Returns per-alpha Psi matrices and calibrated Z scores, plus reference
    baseline scores (energy, whitened GLRT) on the same realizations.
    """
    params = NOISE_PARAMS[kind]
    base = seed * 100000
    # dev noise-only: bias B_hat and null sigma estimated here ONLY
    dev_psi = np.array([
        sweep_psi(_noise(kind, base + j, params), ma, m2)
        for j in range(counts["dev_null"])
    ])
    B_hat = dev_psi.mean(axis=0)
    sigma0_hat = dev_psi.std(axis=0, ddof=1)

    null_psi = []
    energy_null, glrt_null = [], []
    inst_sum = np.zeros(GRID.size)
    inst_sq = np.zeros(GRID.size)
    inst_n = 0
    for j in range(counts["test_null"]):
        n = _noise(kind, base + 5000 + j, params)
        inst = sweep_psi_inst(n, ma, m2)
        inst_sum += inst.sum(axis=1)
        inst_sq += (inst ** 2).sum(axis=1)
        inst_n += inst.shape[1]
        null_psi.append(sweep_psi(n, ma, m2))
        energy_null.append(baselines.energy(n))
        glrt_null.append(baselines.glrt_score(
            n, FS, F_S_HZ, noise_psd=s2_fft,
            freqs=core._freq_angular(N_FRAME, DT)))
    null_psi = np.array(null_psi)
    h1 = []
    energy_h1, glrt_h1 = [], []
    for j in range(counts["test_h1"]):
        n = _noise(kind, base + 8000 + j, params)
        s = _signal(signal_kind, base + 9000 + j)
        x = mix_signal_scale(s, n, SNR_DB)
        h1.append(x)
        energy_h1.append(baselines.energy(x))
        glrt_h1.append(baselines.glrt_score(
            x, FS, F_S_HZ, noise_psd=s2_fft,
            freqs=core._freq_angular(N_FRAME, DT)))
    h1_psi = np.array([sweep_psi(x, ma, m2) for x in h1])

    Z_null = null_psi - B_hat[None, :]
    Z_h1 = h1_psi - B_hat[None, :]
    return {
        "kind": kind, "signal": signal_kind, "seed": seed,
        "B_hat": B_hat, "sigma0_hat": sigma0_hat,
        "null_psi": null_psi, "h1_psi": h1_psi,
        "Z_null": Z_null, "Z_h1": Z_h1,
        "n_dev": counts["dev_null"], "n_null": counts["test_null"],
        "n_h1": counts["test_h1"],
        "inst_sum": inst_sum, "inst_sq": inst_sq, "inst_n": inst_n,
        "energy_null": np.array(energy_null),
        "energy_h1": np.array(energy_h1),
        "glrt_null": np.array(glrt_null),
        "glrt_h1": np.array(glrt_h1),
    }


# ---------------------------------------------------------------------------
# Per-alpha metrics for a cell
# ---------------------------------------------------------------------------
def cell_alpha_metrics(Z_null: np.ndarray, Z_h1: np.ndarray) -> dict:
    """AUC / EER / P_D@FAR / d' / empirical deflection per alpha."""
    n0, n1 = Z_null.shape[0], Z_h1.shape[0]
    labels = np.concatenate([np.ones(n1), np.zeros(n0)])
    auc, eer, pd05, pd01, dp, D_emp = [], [], [], [], [], []
    for j in range(Z_null.shape[1]):
        scores = np.concatenate([Z_h1[:, j], Z_null[:, j]])
        auc.append(metrics.auc_rank(scores, labels))
        eer.append(metrics.eer(scores, labels))
        pd05.append(metrics.pd_at_far(scores, labels, 0.05))
        pd01.append(metrics.pd_at_far(scores, labels, 0.01))
        dp.append(metrics.dprime(scores, labels))
        mu0 = float(np.mean(Z_null[:, j]))
        mu1 = float(np.mean(Z_h1[:, j]))
        sd0 = float(np.std(Z_null[:, j], ddof=1))
        D_emp.append((mu1 - mu0) / sd0 if sd0 > 0 else np.nan)
    return {
        "auc": np.array(auc), "eer": np.array(eer),
        "pd05": np.array(pd05), "pd01": np.array(pd01),
        "dprime": np.array(dp), "D_emp": np.array(D_emp),
    }


def pooled_metrics(Z_null_list, Z_h1_list) -> dict:
    """Pool realizations across seeds before scoring (primary gate curve)."""
    Z_null = np.vstack(Z_null_list)
    Z_h1 = np.vstack(Z_h1_list)
    return cell_alpha_metrics(Z_null, Z_h1)


def index_of_alpha(a: float) -> int:
    return int(np.argmin(np.abs(GRID - a)))
