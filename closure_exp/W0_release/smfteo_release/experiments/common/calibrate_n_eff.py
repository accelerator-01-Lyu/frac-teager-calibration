# -*- coding: utf-8 -*-
"""
calibrate_n_eff.py — P1b empirical calibration of N_eff / kappa_var.

Scope (复审 v2, 只标定 P1 工作式的尺度；不改旧 P1 记录、不改阈值)
------------------------------------------------------------------
The P1 provisional constants (rho_s_max=rho_f_max=0.90) over-estimate the
effective sample count by 2.7–3.3× in the E0 v2 run
(`experiments/E0/run_v2_20261121_120221/`). This script re-estimates the
frame-level dependence directly by Monte Carlo on the locked harness framing,
then fits a per-family correction.

MC definition (mirrors `E0/e0_harness.py` sweep_psi_inst /
regenerate_null_variance):

* N_FRAME=1024, edge trim 20% -> n_inner=614; fs=16 kHz; win=400 (25 ms),
  hop=160 (10 ms); FFT 1024 zero-padded.
* For each noise family and order in CAL_ALPHAS, R null realizations:
  inst[r, j, k] = (D^a n)^2 - n D^{2a} n on interior samples.
  var_inst(a) = pooled instantaneous second moment minus pooled mean^2.
  var_frame(a) = variance across realizations of the interior mean.
  N_eff_emp = var_inst / var_frame ;  kappa_emp = n_inner / N_eff_emp.
* SE of N_eff via the delta method on var_frame (normal, ddof=1):
  SE(N_eff)/N_eff ~= sqrt(2/(R-1)); the pooled instantaneous variance is
  averaged over R*n_inner samples and its fluctuation is the smaller term.

Per-family fits
---------------
* Model A:  kappa_emp(a) = 1 + c a^p   (log-linear LS on a > 0)
* Model B:  empirical table only, when Model A mean relative residual > 20%
  or the empirical N_eff is non-monotone in alpha (no unified closed form).

Outputs (written next to this module)
-------------------------------------
* calibrate_n_eff.json — MC values, SE, fit params, residuals, analytic
  varRel projection under the calibrated N_eff (no full rerun).
* calibrate_n_eff.png  — 2x2 N_eff vs alpha panels.

Run:  python calibrate_n_eff.py
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np

# numpy 2.x compat (same in-process shim as run_e0_v2.py; common source untouched)
if not hasattr(np, "trapz"):
    np.trapz = np.trapezoid

HERE = pathlib.Path(__file__).resolve().parent
EXPERIMENTS_ROOT = HERE.parent
if str(EXPERIMENTS_ROOT) not in sys.path:
    sys.path.insert(0, str(EXPERIMENTS_ROOT))

from common import smfteo_core as core  # noqa: E402
from common import synth  # noqa: E402
from common import theory_v2 as T2  # noqa: E402

# --- locked harness parameters (E0 v2 manifest) ---------------------------
FS = core.FS_TARGET                 # 16000 Hz
N_FRAME = 1024
EDGE_FRAC = 0.20
K_EDGE = int(round(EDGE_FRAC * N_FRAME))
N_INNER = N_FRAME - 2 * K_EDGE      # 614
FP = core.frame_params()
WIN = FP["win_len"]                 # 400
HOP = FP["hop_len"]                 # 160

NOISE_PARAMS = {
    "white": {"f_band_hz": 600.0},
    "butterworth": {"order": 2, "cutoff_hz": 450.0},
    "pink": {"f_lo_hz": 50.0, "f_hi_hz": 600.0},
    "two_band": {"f_a_hz": 200.0, "f_b_hz": 400.0, "bandwidth_hz": 40.0},
}
KINDS = ("white", "butterworth", "pink", "two_band")
CAL_ALPHAS = np.array([0.1, 0.3, 0.5, 0.7, 1.0, 1.3, 1.5])

R_REAL = 200                        # null realizations per family
SEED_BASE = 5000                    # mirrors harness base+5000+j
V2_RUN = EXPERIMENTS_ROOT / "E0" / "run_v2_20261121_120221"

FIT_RESIDUAL_TOL = 0.20             # >20% mean rel residual -> table only


def _multipliers(alphas: np.ndarray):
    omega = core._freq_angular(N_FRAME, 1.0 / FS)
    ma = np.stack([core._multiplier(omega, float(a)) for a in alphas])
    m2 = np.stack([core._multiplier(omega, float(2.0 * float(a))) for a in alphas])
    return ma, m2


def _noise(kind: str, seed: int) -> np.ndarray:
    raw = synth.synthesize_noise(kind, N_FRAME, fs=FS, seed=seed,
                                 params=NOISE_PARAMS[kind], variance=1.0)
    v = float(np.var(raw))
    if v > 0:
        raw = raw * np.sqrt(1.0 / v)
    return raw


def _psd_hook(kind: str):
    """theory_v2 bandwidth hook: f in cycles/sample -> P(f) (one-sided)."""
    omega = core._freq_angular(N_FRAME, 1.0 / FS)
    s2 = np.maximum(synth.noise_s2(kind, omega, NOISE_PARAMS[kind]), 0.0)
    pos = omega >= 0
    f_hz = omega[pos] / (2.0 * np.pi)
    P = 2.0 * s2[pos]
    m0 = float(np.sum(P) * float(f_hz[1] - f_hz[0])) if f_hz.size > 1 else 1.0
    P = P / m0 if m0 > 0 else P

    def psd_fn(fcyc):
        f_q = np.atleast_1d(np.asarray(fcyc, dtype=float)) * FS
        return np.interp(f_q, f_hz, P, left=P[0], right=0.0)

    return psd_fn


def mc_family(kind: str, ma: np.ndarray, m2: np.ndarray) -> dict:
    """MC estimate of var_inst, var_frame, N_eff_emp, kappa_emp per alpha."""
    n_a = CAL_ALPHAS.size
    inst_sum = np.zeros(n_a)
    inst_sq = np.zeros(n_a)
    frame_means = np.zeros((R_REAL, n_a))
    n_samp = 0

    for j in range(R_REAL):
        x = _noise(kind, SEED_BASE + j)
        X = np.fft.fft(x)
        U = np.fft.ifft(ma * X[None, :], axis=1).real
        V = np.fft.ifft(m2 * X[None, :], axis=1).real
        inst = U ** 2 - x[None, :] * V
        inst = inst[:, K_EDGE:N_FRAME - K_EDGE]
        n_samp = inst.shape[1]
        inst_sum += inst.sum(axis=1)
        inst_sq += (inst ** 2).sum(axis=1)
        frame_means[j, :] = inst.mean(axis=1)

    n_total = R_REAL * n_samp
    mean_inst = inst_sum / n_total
    var_inst = inst_sq / n_total - mean_inst ** 2
    var_frame = frame_means.var(axis=0, ddof=1)

    n_eff_raw = var_inst / np.maximum(var_frame, 1e-300)
    # Physical bound: N_eff <= n_sample (kappa >= 1). Points with kappa < 1
    # are finite-sample second-moment breakdown at high alpha (moments span
    # ~1e20); they are capped and flagged unstable rather than trusted.
    n_eff_emp = np.minimum(n_eff_raw, float(n_samp))
    kappa_emp = n_samp / np.maximum(n_eff_emp, 1e-300)
    unstable = (n_eff_raw > n_samp * 1.05).tolist()
    se_rel = np.sqrt(2.0 / (R_REAL - 1))       # delta-method relative SE
    return {
        "var_inst": var_inst.tolist(),
        "var_frame": var_frame.tolist(),
        "n_eff_emp": n_eff_emp.tolist(),
        "n_eff_raw": n_eff_raw.tolist(),
        "kappa_emp": kappa_emp.tolist(),
        "unstable": unstable,
        "se_rel": float(se_rel),
        "n_inner": int(n_samp),
        "n_real": R_REAL,
    }


def fit_power_law(alphas: np.ndarray, kappa_emp: np.ndarray) -> dict:
    """Model A: kappa = 1 + c a^p. Returns params + fitted N_eff on grid."""
    y = np.log(np.maximum(kappa_emp - 1.0, 1e-6))
    x = np.log(alphas)
    # LS: y = log c + p x
    p, log_c = np.polyfit(x, y, 1)
    c = float(np.exp(log_c))
    kappa_fit = 1.0 + c * alphas ** p
    return {"c": float(c), "p": float(p),
            "kappa_fit": kappa_fit.tolist()}


def _table_lookup(alpha: float, table_a: np.ndarray, table_neff: np.ndarray) -> float:
    return float(np.interp(alpha, table_a, table_neff,
                           left=table_neff[0], right=table_neff[-1]))


def calibrate() -> dict:
    ma, m2 = _multipliers(CAL_ALPHAS)
    report: dict = {"meta": {
        "fs": FS, "n_frame": N_FRAME, "n_inner": N_INNER,
        "win": WIN, "hop": HOP, "fft": N_FRAME,
        "alphas": CAL_ALPHAS.tolist(), "n_real": R_REAL,
        "se_rel_delta_method": None,
        "provisional_p1": {"rho_s_max": T2.RHO_S_MAX,
                           "rho_f_max": T2.RHO_F_MAX},
    }}
    families: dict = {}

    for kind in KINDS:
        mc = mc_family(kind, ma, m2)
        ne = np.array(mc["n_eff_emp"])
        ke = np.array(mc["kappa_emp"])
        psd_fn = _psd_hook(kind)

        # P1 provisional working-form prediction (unchanged reference)
        ne_work, k_work = [], []
        for a in CAL_ALPHAS:
            nw, kw = T2.n_eff(float(a), N_INNER, WIN, HOP, psd_fn)
            ne_work.append(nw)
            k_work.append(kw)
        ne_work = np.array(ne_work)

        fit = fit_power_law(CAL_ALPHAS, ke)
        ne_fit = N_INNER / np.array(fit["kappa_fit"])

        rel_work = np.abs(ne_work - ne) / ne
        rel_fit = np.abs(ne_fit - ne) / ne
        monotone = bool(ne[-1] <= ne[0] + 1e-9 or np.all(np.diff(ne) <= 1e-9))
        use_table = bool(np.mean(rel_fit) > FIT_RESIDUAL_TOL or not monotone)

        families[kind] = {
            "mc": mc,
            "n_eff_work_p1": ne_work.tolist(),
            "kappa_work_p1": k_work,
            "n_eff_fit_p1b": ne_fit.tolist(),
            "rel_err_work": rel_work.tolist(),
            "rel_err_fit": rel_fit.tolist(),
            "fit": {**fit, "model": "kappa=1+c*alpha^p",
                    "mean_rel_resid_fit": float(np.mean(rel_fit)),
                    "max_rel_resid_fit": float(np.max(rel_fit)),
                    "mean_rel_err_work": float(np.mean(rel_work)),
                    "non_monotone": not monotone,
                    "table_only": use_table},
        }
        mode = "table-only (Model A rejected)" if use_table else "power-law"
        print(f"[{kind:12s}] mean rel err P1 work={np.mean(rel_work):.2f} | "
              f"P1b {mode} resid={np.mean(rel_fit):.3f} "
              f"(c={fit['c']:.3f}, p={fit['p']:.3f})", flush=True)

    report["families"] = families
    report["meta"]["se_rel_delta_method"] = float(np.sqrt(2.0 / (R_REAL - 1)))
    return report


def project_varrel(report: dict) -> dict:
    """Analytic varRel projection under calibrated N_eff (no full rerun).

    var_rel(a) = |var_null_frame - var0_pred| / var_null_frame, with
    var0_pred = var_inst_mc / N_eff. Empirical N_eff at the full v2 grid is
    var_inst_mc / var_null_frame. Replacing the P1 provisional N_eff by the
    P1b calibrated curve gives

        var_rel_cal(a) = |N_eff_emp / N_eff_cal(a) - 1|.

    Only orders a >= 0.10 enter the gate average (same mask as run_e0_v2.py).
    """
    if not V2_RUN.exists():
        return {"available": False, "reason": f"missing {V2_RUN}"}
    with open(V2_RUN / "results.json", encoding="utf-8") as f:
        v2 = json.load(f)
    rows = [r for r in v2["rows"] if r["signal"] == "tone"]

    proj: dict = {}
    for kind in KINDS:
        fam = report["families"][kind]
        table_a = np.array(CAL_ALPHAS)
        if fam["fit"]["table_only"]:
            table_ne = np.minimum(np.array(fam["mc"]["n_eff_emp"]), N_INNER)
            ne_cal = lambda a: _table_lookup(a, table_a, table_ne)
        else:
            c, p = fam["fit"]["c"], fam["fit"]["p"]
            ne_cal = lambda a, c=c, p=p: min(N_INNER, N_INNER / (1.0 + c * a ** p))

        rel_work, rel_cal = [], []
        for r in rows:
            if r["kind"] != kind:
                continue
            a = float(r["alpha"])
            if a < 0.10:
                continue
            vi = r["var_inst_mc"]
            vf = r["var_null_frame"]
            if vf <= 0 or vi <= 0:
                continue
            ne_emp = vi / vf
            ne_w = r["n_eff"]
            rel_work.append(abs(ne_emp / ne_w - 1.0))
            rel_cal.append(abs(ne_emp / ne_cal(a) - 1.0))

        # v2 measured varRel from manifest gates (reported alongside)
        proj[kind] = {
            "var_rel_v2_measured": None,
            "var_rel_work_p1_projected": float(np.mean(rel_work)) if rel_work else None,
            "var_rel_p1b_projected": float(np.mean(rel_cal)) if rel_cal else None,
            "n_alpha": len(rel_cal),
        }

    manifest_p = V2_RUN / "manifest.json"
    if manifest_p.exists():
        manifest = json.load(open(manifest_p, encoding="utf-8"))
        for cell in manifest["gates"]["per_cell"]:
            k = cell["kind"]
            if k in proj:
                proj[k]["var_rel_v2_measured"] = float(cell["var_rel_v2"])
    return {"available": True, "projection": proj}


def write_outputs(report: dict, proj: dict) -> tuple[pathlib.Path, pathlib.Path]:
    report["varrel_projection"] = proj
    json_p = HERE / "calibrate_n_eff.json"
    with open(json_p, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(11, 8), sharex=True)
    for ax, kind in zip(axes.ravel(), KINDS):
        fam = report["families"][kind]
        a = CAL_ALPHAS
        ne = np.array(fam["mc"]["n_eff_emp"])
        se = ne * fam["mc"]["se_rel"]
        ax.errorbar(a, ne, yerr=se, fmt="o-", color="black",
                    label="MC empirical N_eff", capsize=3)
        ax.plot(a, fam["n_eff_work_p1"], "s--", color="tab:red",
                label="P1 provisional work form")
        if not fam["fit"]["table_only"]:
            ax.plot(a, fam["n_eff_fit_p1b"], "^--", color="tab:blue",
                    label="P1b power-law fit")
        else:
            ax.plot(a, fam["n_eff_fit_p1b"], "^:", color="tab:gray",
                    label="P1b fit rejected (table only)")
        ax.set_title(kind)
        ax.set_xlabel("alpha")
        ax.set_ylabel("N_eff")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7)
    fig.suptitle("P1b N_eff calibration (E0 v2 framing, R=%d)" % R_REAL)
    fig.tight_layout()
    png_p = HERE / "calibrate_n_eff.png"
    fig.savefig(png_p, dpi=130)
    plt.close(fig)
    return json_p, png_p


def main() -> None:
    report = calibrate()
    proj = project_varrel(report)
    json_p, png_p = write_outputs(report, proj)
    print(f"\nJSON: {json_p}")
    print(f"PNG : {png_p}")
    if proj.get("available"):
        for k, v in proj["projection"].items():
            print(f"  {k:12s} varRel v2 measured={v['var_rel_v2_measured']} "
                  f"work-P1 projected={v['var_rel_work_p1_projected']:.3f} "
                  f"P1b projected={v['var_rel_p1b_projected']:.3f}")


if __name__ == "__main__":
    main()
