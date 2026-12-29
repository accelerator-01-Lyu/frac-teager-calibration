# -*- coding: utf-8 -*-
"""G10 three worst-case bounds: rounding, accumulated quantization, saturation.

Rounding / accumulated-quantization bounds are supported by an n>=1e6 Monte
Carlo over random Q15 scalars (numpy), plus closed-form worst-case expressions.
The saturation bound is anchored to the measured clamp counts over the real
regenerated frame pool (work/sat_summary.json).

Q15: LSB = 2^-15 normalized; one product round-off is half-up to the nearest
LSB. All arithmetic here is the audit host's own model of the shipped C ops.
"""
import json, os, pathlib
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
W6 = HERE.parent
WORK = W6 / "work"

rng = np.random.default_rng(20261228)
N_TRIAL = 1_000_000
N_INTERIOR = 240
Q15_MAX = 32767
QSCALE = 32768.0
LSB = 2.0 ** -15

# ---- Rounding MC: random Q15 x Q15 -> Q15 half-up product ---------------
x = rng.integers(-32768, 32767, size=N_TRIAL, dtype=np.int64)
y = rng.integers(-32768, 32767, size=N_TRIAL, dtype=np.int64)
prod_exact = x * y                                  # Q30 exact
prod_fixed = ((prod_exact + 16384) >> 15)           # half-up round, Q15 lane
# exact rounded value in Q30 units before truncation
resid_q30 = prod_exact - (prod_fixed << 15)
resid_lsb = resid_q30 / 32768.0                     # in LSB (one LSB = 32768 Q30)
resid_norm = resid_q30 / (QSCALE ** 2)             # normalized product lane

rounding = {
    "analytic_worst_case_lsb": 0.5,
    "analytic_worst_case_normalized": 2.0 ** -16,
    "mc_n": N_TRIAL,
    "mc_max_abs_lsb": float(np.max(np.abs(resid_lsb))),
    "mc_mean_abs_lsb": float(np.mean(np.abs(resid_lsb))),
    "mc_p999_abs_lsb": float(np.quantile(np.abs(resid_lsb), 0.999)),
    "mc_max_abs_normalized": float(np.max(np.abs(resid_norm))),
}

# ---- Accumulated quantization MC: mean over N=240 interior summands -------
# Each summand round-off is uniform on [-0.5, 0.5] LSB (half-up round-off,
# worst case); the statistic is the mean over N=240 interior samples.
e = rng.uniform(-0.5, 0.5, size=(N_TRIAL, N_INTERIOR))
psi_err_lsb = e.mean(axis=1)                        # mean round-off, LSB
acc = {
    "analytic_worst_case_lsb": 0.5,                 # mean does not grow with N
    "analytic_worst_case_normalized": 2.0 ** -16,
    "analytic_rms_lsb": 0.5 / np.sqrt(N_INTERIOR),
    "analytic_rms_normalized": 2.0 ** -16 / np.sqrt(N_INTERIOR),
    "mc_n": N_TRIAL,
    "mc_N_interior": N_INTERIOR,
    "mc_max_abs_lsb": float(np.max(np.abs(psi_err_lsb))),
    "mc_mean_abs_lsb": float(np.mean(np.abs(psi_err_lsb))),
    "mc_std_lsb": float(np.std(psi_err_lsb)),
    "mc_p999_abs_lsb": float(np.quantile(np.abs(psi_err_lsb), 0.999)),
}

# ---- Saturation: measured over the real pool + analytic headroom ---------
sat = json.loads((WORK / "sat_summary.json").read_text(encoding="utf-8"))
# Analytic output-lane headroom: |psi| <= (1/N) sum |da^2 - x d2a|; with
# normalized |da|,|x|,|d2a| <= 1, each term <= 2, so |psi| <= 2 (normalized),
# i.e. pre-clamp Q15-lane magnitude <= 2*32767 in the loose worst case.
# Measured support replaces this loose bound on the real pool.
sat_out_max_ratio = sat["psi_max"] / 32767.0  # psi_min negative, use larger abs
sat_out_max_ratio = max(sat_out_max_ratio, abs(sat["psi_min"]) / 32767.0)
saturation = {
    "pool_frames_measured": sat["n_frames"],
    "target_frames": 493050,
    "coverage": sat["n_frames"] / 493050,
    "output": {
        "clamp_events": sat["out_clamp_events"],
        "clamp_frames": sat["out_clamp_frames"],
        "max_pre_clamp_ratio": sat["out_max_ratio"],
        "measured_max_abs_psi_over_32767": float(sat_out_max_ratio),
        "analytic_loose_bound": "|psi| <= 2 normalized (term <= 2, mean over N=240)",
        "clamp_frame_fraction": sat["out_clamp_frames"] / sat["n_frames"],
    },
    "fft_internal": {
        "clamp_events": sat["fft_clamp_events"],
        "clamp_frames": sat["fft_clamp_frames"],
        "clamp_frame_fraction": sat["fft_clamp_frames"] / sat["n_frames"],
        "max_pre_clamp_ratio": sat["fft_max_ratio"],
    },
    "mult_internal": {
        "clamp_events": sat["mult_clamp_events"],
        "clamp_frames": sat["mult_clamp_frames"],
        "clamp_frame_fraction": sat["mult_clamp_frames"] / sat["n_frames"],
        "max_pre_clamp_ratio": sat["mult_max_ratio"],
    },
    "decision_disagree_sat_vs_nosat": sat["decision_disagree_sat_vs_nosat"],
}

out = {
    "q15": {"lsb_normalized": LSB, "q": 2.0 ** -15},
    "bound_rounding": rounding,
    "bound_accumulated_quantization": acc,
    "bound_saturation": saturation,
    "existing_cor10": {
        "abs_delta_far": 2.7055e-6,
        "z": 2.32635, "phi_z": 0.0266521, "cv": 1.0, "p": 0.01,
        "note": "Existing Cor.10 folds PSD bias + fixed-point rounding into two "
                "relative channels each set to q; the three bounds above split "
                "out rounding, accumulation, saturation explicitly.",
    },
}
(WORK / "bounds.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
print(json.dumps(out, indent=1, default=str))
