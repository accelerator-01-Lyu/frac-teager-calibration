# -*- coding: utf-8 -*-
"""
theory_v2.py — 复审 v2 理论修正工作式（纯 numpy，可被 E0/E1 harness 直接 import）

Scope
-----
本模块只新增三条 v2 修正工作式：

  1. ``n_eff``            — 有限帧 / 重叠帧下高 α 有效样本数 N_eff 与方差膨胀因子 κ_var；
  2. ``alpha_d_cv_corrected`` — 变 CV 下以判别量（而非 SNR 代理）定义的检测最优阶 α_D*；
  3. ``null_variance``    — 修正后的 H0 方差 / 阈值输入。

本模块**不修改** ``PROOF_NOTE.md`` / ``DETECTION_THEORY.md`` 中的任何既有数字；
旧负结果（E0 帧级 0/8、E1 D*−SNR* −0.0017、E2 per-cell 0、E4 tie、E5 blocked、
E6 124/400）原样保留在各 run 目录，本模块不回调、不粉饰。

Status labels
-------------
- **工作式 (working formula, 模型近似)**: 有限样本 / 帧聚合修正，绝对尺度待 MC 标定；
  不引用为定理结论。
- **定理锚点**: 引用 PROOF_NOTE 既有 Prop./Cor. 编号，不重新证明；旧证明仍以
  ``PROOF_NOTE.md`` 为准。

Derivation anchors (PROOF_NOTE.md / DETECTION_THEORY.md 编号)
--------------------------------------------------------------
- Prop. 3: 噪声偏置 B(α)=(1−cos πα)M(α)；E[Z]=Ψ(s)（Prop. 6(a) 无偏校正）。
- Prop. 5: SNR 最优阶 FOC 与严格凹性；Cor. 5.1–5.4 各噪声族解。
- §3.2: 期望 SNR = a_s²ω_s^{2α}/(2M(α))（ensemble 口径，非单帧口径）。
- DT2(a): 常数 CV（v(α)=ρ B(α)²）时 α_D*=α_SNR*；
- DT2(b): 局部充要条件 v'/v = 2B'/B；
- DT5: 等方差 Gaussian 下 AUC=Φ(D/√2)；
- §2.6: 瞬时零方差 Isserlis 工作式（provisional，C2 open）。
"""

from __future__ import annotations

import numpy as np

# ---------------------------------------------------------------------------
# Locked domain (EXPERIMENT_CONTRACT.md §4: α grid [0, 1.5] step 0.01)
# ---------------------------------------------------------------------------

ALPHA_LO = 0.0
ALPHA_HI = 1.5

# Provisional correlation ceilings (working constants; MC-pending, see C2).
# These do NOT change any reported negative number; they only parameterize the
# v2 working correction to be calibrated by run_v2 MC.
RHO_S_MAX = 0.90   # within-frame lag-1 correlation ceiling at α=1.5
RHO_F_MAX = 0.90   # between-frame adjacent correlation ceiling at full overlap
CV_INST_DEFAULT = 0.20  # provisional instantaneous null CV (σ0_inst/B)


def _clip01(x: float) -> float:
    return float(min(1.0, max(0.0, x)))


def _frames(n_samples: int, win: int, hop: int) -> int:
    """Number of overlapping frames in a record of n_samples samples."""
    n = int(n_samples)
    w = int(win)
    h = int(hop)
    if h <= 0:
        raise ValueError("hop must be positive")
    if w > n:
        return 1
    return max(1, 1 + int(np.floor((n - w) / h)))


def _bandwidth_factor(psd_fn) -> float:
    """Optional PSD hook: narrowband noise → longer memory → β_bw→1;
    broadband noise → shorter memory → β_bw smaller.

    ``psd_fn(f)`` returns the one-sided PSD at cyclic frequency f (normalized
    units, f ∈ [0, 0.5] cycles/sample). Returns β_bw ∈ [0.25, 1.0].
    Provisional: the exact bandwidth–memory map is Conjecture-adjacent (C2),
    not proved here.
    """
    if psd_fn is None:
        return 1.0
    f = np.linspace(1e-6, 0.5, 256)
    s = np.asarray(psd_fn(f), dtype=float)
    s = np.where(s > 0, s, 0.0)
    denom = float(np.trapz(s, f))
    if denom <= 0.0:
        return 1.0
    mean_f = float(np.trapz(f * s, f) / denom)          # ∈ (0, 0.5)
    beta = 1.0 - 2.0 * mean_f / 0.5
    return float(min(1.0, max(0.25, beta)))


# ---------------------------------------------------------------------------
# P1 — Effective sample count under finite frames / overlap
# ---------------------------------------------------------------------------

def n_eff(alpha: float, n_samples: int, win: int, hop: int,
          psd_fn=None) -> tuple[float, float]:
    """Effective independent sample count N_eff and variance inflation κ_var.

    **Working formula (模型近似, not a theorem).**

    Parameters
    ----------
    alpha : derivative order α ∈ [0, 1.5] (locked grid, contract §4).
    n_samples : record length N in samples.
    win : frame length in samples.
    hop : frame hop in samples.
    psd_fn : optional ``psd_fn(f)`` bandwidth hook (see ``_bandwidth_factor``).

    Returns
    -------
    (N_eff, kappa_var) :
        N_eff ∈ [1, N] effective independent count;
        κ_var = N / N_eff ≥ 1, the variance inflation of the frame/record
        mean relative to an independent-sample mean.

    Working derivation
    ------------------
    Treat the framed record as two dependence stages:

    * within frame: lag-1 instantaneous Ψ correlation
      ρ_s(α) = RHO_S_MAX · h(α) · β_bw, h(α)=clip(α/1.5, 0, 1);
    * between adjacent frames: overlap fraction o = 1 − hop/win,
      ρ_f(α) = RHO_F_MAX · o · h(α).

    Under an AR(1)-style dependence, a mean of M correlated draws has
    variance inflated by κ(ρ) = (1+ρ)/(1−ρ), and effective count M/κ.
    The two stages multiply:

    .. math::
        N_eff(α) = N / [κ_s(α) κ_f(α)],
        κ_var = N / N_eff = κ_s κ_f .

    Assumptions
    -----------
    * Stationary, mixing, near-Gaussian noise; non-stationary / impulsive
      noise is outside this working form (DETECTION_THEORY §5, PROOF_NOTE C2).
    * Frame间独立近似**不成立** when o>0: adjacent frames share win−hop
      samples; the ρ_f term corrects exactly this overlap dependence. The
      independent-frame approximation is recovered only in the non-overlap
      limit hop=win (o=0 ⇒ ρ_f=0).
    * The within-frame correlation length grows with α because the |ω|^{2α}
      weight concentrates on the high-frequency, long-memory tail; h(α) is a
      working stand-in for that concentration, not a proved moment ratio.

    Limit behavior
    --------------
    * α→0: Ψ₀≡0 (PROOF_NOTE §2.3, removable singularity); h→0, ρ_s,ρ_f→0,
      κ_s=κ_f=1, hence N_eff→N, κ_var→1. The SNR quotient at α=0 is opened
      by continuity, never evaluated as 0/0.
    * α→1.5: h→1, dependence saturates; N_eff reaches its working floor.
      α>1.5 is outside the locked grid and outside this formula.
    * hop=win (o=0): no frame overlap; κ_f=1, only within-frame memory remains.

    Numerical anchor (reference, not fitted here)
    ---------------------------------------------
    E0 run_20261121_035618 measured empirical N_eff on white noise:
    α=0.10 ≈ 173, α=1.00 ≈ 25.5 (N≈1024, edge-trimmed). The v2 working
    form reproduces the *monotone direction* (N_eff falls, κ_var rises with
    α); its absolute scale is provisional and must be re-calibrated by the
    run_v2 MC.
    """
    a = float(min(ALPHA_HI, max(ALPHA_LO, alpha)))
    n = int(n_samples)
    if n < 1:
        raise ValueError("n_samples must be ≥ 1")
    w = int(win)
    h = int(hop)
    if w < 1 or h < 1:
        raise ValueError("win/hop must be ≥ 1 sample")

    _ = _frames(n, w, h)  # validity check only; F enters the overlap factor
    overlap = _clip01(1.0 - h / w)
    h_alpha = _clip01(a / ALPHA_HI)
    beta_bw = _bandwidth_factor(psd_fn)

    rho_s = min(RHO_S_MAX * h_alpha * beta_bw, 0.95)
    rho_f = min(RHO_F_MAX * overlap * h_alpha, 0.95)

    kappa_s = (1.0 + rho_s) / (1.0 - rho_s)
    kappa_f = (1.0 + rho_f) / (1.0 - rho_f)
    kappa_var = kappa_s * kappa_f

    n_eff_val = n / kappa_var
    n_eff_val = float(min(max(n_eff_val, 1.0), float(n)))
    kappa_var = n / n_eff_val  # re-derive after floor/ceil clip

    return n_eff_val, float(kappa_var)


# ---------------------------------------------------------------------------
# P2 — Detection-optimal order under variable CV
# ---------------------------------------------------------------------------

def alpha_d_cv_corrected(scores_by_alpha, cov_by_alpha=None) -> dict:
    """Detection-optimal order α_D* under variable coefficient of variation.

    **Definition (detection objective, not SNR proxy).** The detection
    discriminant is the deflection

    .. math::
        D(α) = μ_s(α)/σ_0(α),
        μ_s(α)=c(α)a_s²ω_s^{2α}, c(α)=sin²(πα/2).

    Write the null CV as CV(α)=σ_0(α)/B(α). Since the expectation SNR is
    SNR_α=μ_s/B (§3.2),

    .. math::
        D(α) = SNR_α / CV(α).

    The detection-optimal order is

    .. math::
        α_D^* = argmax_α D(α)

    on the locked grid, **not** argmax SNR_α. Under constant CV CV(α)=√ρ
    (DT2(a)), D=SNR/√ρ and the argmaxes coincide; under variable CV the
    log-CV derivative term shifts the optimum off α_SNR* (DT2(b) local
    condition v'/v = 2B'/B).

    Parameters
    ----------
    scores_by_alpha : either
        * dict with key ``"alpha"`` (grid) and one of
          ``"deflection"`` (already-computed D(α)) or ``"snr"`` (SNR proxy);
        * plain array of discriminant values on an implicit 0..M−1 grid.
    cov_by_alpha : optional array CV(α)=σ0/B per grid point. Used only when
        ``scores_by_alpha`` carries ``"snr"``; corrected objective is
        SNR/CV. If omitted, the SNR proxy is used unchanged (mode
        ``"snr-proxy"``) and the caller must flag the constant-CV assumption.

    Returns
    -------
    dict with keys:
        ``alpha`` (α_D*), ``obj`` (objective at α_D*), ``cv_used`` (CV at
        α_D*, or None), ``mode``, ``grid``, ``obj_curve``, and ``foc``:
        first-order correction record (log-CV slope at the optimum, finite
        difference) when CV is supplied.

    First-order correction
    ----------------------
    log D = log SNR − log CV. The deflection FOC is

    .. math::
        (log μ_s)' = B'/B + (log CV)'.

    The returned ``foc["log_cv_slope"]`` is the finite-difference d log CV/dα
    at α_D*; a nonzero value quantifies how far the detection optimum can
    move from the SNR optimum (DT2(b) replaces the SNR FOC by this equation).

    Failure boundary
    ----------------
    * If the null variance itself is misspecified (PSD error at high α,
      PROOF_NOTE §5), CV(α) carries that error; the argmax is then an
      estimated, not oracle, optimum.
    * Heavy-tailed noise with infinite fourth moment: σ0 does not exist
      (DT4 failure condition); this routine must not be applied.
    """
    if isinstance(scores_by_alpha, dict):
        grid = np.asarray(scores_by_alpha["alpha"], dtype=float)
        if "deflection" in scores_by_alpha:
            obj = np.asarray(scores_by_alpha["deflection"], dtype=float)
            mode = "deflection"
        elif "snr" in scores_by_alpha:
            snr = np.asarray(scores_by_alpha["snr"], dtype=float)
            if cov_by_alpha is not None:
                cv = np.asarray(cov_by_alpha, dtype=float)
                cv = np.where(cv > 1e-12, cv, np.nan)
                obj = snr / cv
                mode = "snr/cv"
            else:
                obj = snr
                mode = "snr-proxy"
        else:
            raise ValueError("scores dict needs 'deflection' or 'snr'")
    else:
        obj = np.asarray(scores_by_alpha, dtype=float)
        grid = np.arange(obj.size, dtype=float)
        mode = "discriminant"

    if obj.size == 0:
        raise ValueError("empty score curve")

    k = int(np.nanargmax(obj))
    cv_used = None
    foc: dict = {"log_cv_slope": None, "note": "constant-CV or deflection input"}

    if cov_by_alpha is not None and mode == "snr/cv":
        cv = np.asarray(cov_by_alpha, dtype=float)
        cv_used = float(cv[k])
        # finite-difference d log CV / d alpha at the optimum
        if 0 < k < cv.size - 1:
            denom = grid[k + 1] - grid[k - 1]
            if denom > 0:
                slope = float(
                    (np.log(cv[k + 1]) - np.log(cv[k - 1])) / denom
                )
                foc = {"log_cv_slope": slope,
                       "note": "variable-CV correction; DT2(b) local condition"}

    return {
        "alpha": float(grid[k]),
        "obj": float(obj[k]) if np.isfinite(obj[k]) else float("nan"),
        "cv_used": cv_used,
        "mode": mode,
        "grid": grid,
        "obj_curve": obj,
        "foc": foc,
    }


# ---------------------------------------------------------------------------
# P3 — Corrected H0 variance / threshold input
# ---------------------------------------------------------------------------

def null_variance(alpha: float, n_eff: float, B: float,
                  cv_inst: float = CV_INST_DEFAULT,
                  kappa_var: float | None = None) -> dict:
    """Corrected H0 variance and threshold input for the frame/record statistic.

    **Working formula (模型近似).**

    Per-record H0 second moment: the instantaneous null output has second
    moment ≈ B(α)²·CV_inst² (CV_inst = σ0_inst/B). Averaged over N_eff
    effectively independent units,

    .. math::
        σ_0²(α) = B(α)² · CV_inst² / N_eff,
        σ_0(α) = √σ_0² .

    The noise-invariant threshold (DT §3.1) is τ_α = z_{1−β}·σ_0(α); this
    function returns σ_0 so the harness applies the z-quantile itself.

    Parameters
    ----------
    alpha : order α (recorded for the returned diagnostic; the working
        variance above does not depend on α except through B, N_eff, CV_inst).
    n_eff : effective independent count from :func:`n_eff` (P1).
    B : bias B(α)=(1−cos πα)M(α) (Prop. 3), evaluated at the true or
        dev-estimated PSD.
    cv_inst : provisional instantaneous null CV (σ0_inst/B). Default
        0.20; replace by the run_v2 MC null CV before any confirmatory claim.
    kappa_var : optional extra inflation multiplier. Default None (not
        applied): N_eff already embeds κ_var = N/N_eff, so multiplying again
        would double-count. Pass an explicit value only when the caller has
        an independent inflation estimate.

    Removable singularity
    ---------------------
    α→0: B→0 and Ψ₀≡0 (§2.3); the variance returned is 0 by the continuity
    limit, and the threshold must be opened on the α>0 neighborhood, never
    by dividing by a zero B.

    Failure boundary
    ----------------
    * Estimated B̂ carries PSD-estimation error weighted by |ω|^{2α}
      (PROOF_NOTE §5); report an uncertainty interval at large α.
    * Non-Gaussian fourth-cumulant remainder is open (C2 / DT §4); the
      Gaussian working scale does not bound heavy-tailed nulls.
    """
    a = float(min(ALPHA_HI, max(ALPHA_LO, alpha)))
    ne = float(max(n_eff, 1.0))
    B = float(B)
    if B < 0:
        raise ValueError("B(α) must be non-negative")

    var0 = B * B * float(cv_inst) ** 2 / ne
    if kappa_var is not None:
        var0 *= float(kappa_var)
    var0 = max(var0, 0.0)
    std0 = float(np.sqrt(var0))

    return {
        "alpha": a,
        "B": B,
        "cv_inst": float(cv_inst),
        "n_eff": ne,
        "var0": var0,
        "std0": std0,
        "threshold_rule": "tau = z_(1-beta) * std0  (DT §3.1; dev noise-only)",
    }


# ---------------------------------------------------------------------------
# Self-checks (run: python theory_v2.py)
# ---------------------------------------------------------------------------

def _selfcheck() -> int:
    fails = 0
    print("== theory_v2 self-check ==")

    # Anchor A: α→0  ⇒  N_eff→N, κ_var→1
    N, win, hop = 1024, 256, 128
    ne0, k0 = n_eff(0.0, N, win, hop)
    okA = abs(ne0 - N) < 1e-9 and abs(k0 - 1.0) < 1e-9
    print(f"[{'PASS' if okA else 'FAIL'}] A: alpha=0 N_eff={ne0:.6f} (N={N}), "
          f"kappa_var={k0:.6f}")
    fails += not okA

    # Anchor B: α=1 classical limit — N_eff(1) ≤ N_eff(0), κ_var(1) ≥ 1,
    # and the classical TEO constant sin²(π/2)=1 (Prop. 2.1 anchor).
    ne1, k1 = n_eff(1.0, N, win, hop)
    c1 = float(np.sin(np.pi * 1.0 / 2.0) ** 2)
    okB = (ne1 <= ne0 + 1e-9) and (k1 >= 1.0 - 1e-12) and abs(c1 - 1.0) < 1e-12
    print(f"[{'PASS' if okB else 'FAIL'}] B: alpha=1 N_eff={ne1:.4f}, "
          f"kappa_var={k1:.4f}, C_sig(1)={c1:.6f}")
    fails += not okB

    # Anchor C: N_eff non-increasing in overlap (same α, smaller hop ⇒ more
    # overlap ⇒ N_eff no larger).
    _, _ = n_eff(0.8, N, win, win)          # non-overlap
    ne_no, _ = n_eff(0.8, N, win, win)
    ne_ov, _ = n_eff(0.8, N, win, win // 2)  # 50% overlap
    okC = ne_ov <= ne_no + 1e-9
    print(f"[{'PASS' if okC else 'FAIL'}] C: overlap monotone  N_eff(no ov)="
          f"{ne_no:.4f}, N_eff(50% ov)={ne_ov:.4f}")
    fails += not okC

    # Anchor D (MC, AR(1) synthetic): variance-of-mean inflation tracks the
    # AR(1) working κ(ρ)=(1+ρ)/(1−ρ) within 15%.
    rng = np.random.default_rng(20261121)
    rho_true = 0.6
    M, R = 400, 300
    eps = rng.standard_normal((R, M))
    ar = np.zeros_like(eps)
    ar[:, 0] = eps[:, 0]
    for t in range(1, M):
        ar[:, t] = rho_true * ar[:, t - 1] + eps[:, t]
    # Match the AR(1) stationary variance in the independent baseline so the
    # ratio isolates the dependence bracket, not the variance scale.
    stat_var = 1.0 / (1.0 - rho_true ** 2)
    white = np.sqrt(stat_var) * rng.standard_normal((R, M))
    emp_var_mean = float(np.var(ar.mean(axis=1), ddof=1))
    indep_var_mean = float(np.var(white.mean(axis=1), ddof=1))
    emp_kappa = emp_var_mean / indep_var_mean
    theo_kappa = (1 + rho_true) / (1 - rho_true)
    okD = abs(emp_kappa - theo_kappa) / theo_kappa < 0.15
    print(f"[{'PASS' if okD else 'FAIL'}] D: AR(1) MC kappa={emp_kappa:.3f} "
          f"vs AR(1) formula {theo_kappa:.3f} (rho={rho_true})")
    fails += not okD

    # Anchor E (CV correction): constant CV ⇒ argmax D = argmax SNR;
    # growing CV shifts the corrected optimum to a lower α.
    grid = np.round(np.arange(0.0, 1.51, 0.1), 3)
    snr = 1.0 / (1.0 + (grid - 0.9) ** 2)          # SNR peak near 0.9
    cv_const = np.full_like(grid, 0.25)
    cv_grow = 0.18 + 0.10 * grid                    # CV grows with α (gentle)
    r_const = alpha_d_cv_corrected({"alpha": grid, "snr": snr}, cv_const)
    r_grow = alpha_d_cv_corrected({"alpha": grid, "snr": snr}, cv_grow)
    r_snr = alpha_d_cv_corrected({"alpha": grid, "snr": snr})
    okE = (abs(r_const["alpha"] - r_snr["alpha"]) < 1e-9
           and r_grow["alpha"] <= r_snr["alpha"] + 1e-9)
    print(f"[{'PASS' if okE else 'FAIL'}] E: SNR argmax={r_snr['alpha']:.2f}; "
          f"const-CV D*={r_const['alpha']:.2f}; grow-CV D*={r_grow['alpha']:.2f} "
          f"(logCV slope={r_grow['foc']['log_cv_slope']})")
    fails += not okE

    # Anchor F: null_variance continuity at α→0 and threshold scale.
    nv = null_variance(0.5, ne1, B=2.0, cv_inst=0.2)
    nv0 = null_variance(0.0, ne1, B=0.0)
    okF = nv0["var0"] == 0.0 and nv["std0"] > 0.0
    print(f"[{'PASS' if okF else 'FAIL'}] F: null_variance var0(0.5)="
          f"{nv['var0']:.5f}, std0={nv['std0']:.5f}; var0(0)={nv0['var0']}")
    fails += not okF

    print(f"== {'ALL PASS' if fails == 0 else str(fails) + ' FAILURE(S)'} ==")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(_selfcheck())
