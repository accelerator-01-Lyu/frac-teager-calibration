# W10 — calibration resolution vs "transfer drift" (G3 re-qualification)

Run: 2026-12-28, interpreter `D:\新建文件夹 (3)\python.exe` (3.10.11).
Gates frozen before the run in `audit\verify_1228\GATES_W10_resolution.md`.
Raw: `results.json`, `w10c_w11.json`, `RUN_LOG_final.txt`, `RUN_LOG_overlap.txt`,
`RUN_LOG_w10c_w11.txt`, `run_w10.py`, `w10c_w11.py`.

## Verdict

G3 is a **calibration-resolution** limit, not transfer drift. The headline defect is
arithmetic: a 1 % quantile estimated from 30 null frames can only return an extreme
order statistic, so its expected CDF position is 30/31 = 0.9677 and the false-alarm
floor is 1/31 = 3.23 %. Every persisted arm sits on that floor, including the arm that
transfers nothing.

| arm (persisted, α=0.20, 340 cells × 30 frames) | FAR@1% | − floor (3.2258 %) |
|---|---|---|
| transfer_uncal (Gaussian rule) | 2.8235 % | −0.402 pp |
| noise_recal (30-frame empirical quantile) | 3.5490 % | +0.323 pp |
| same_family (no transfer at all) | 2.7941 % | −0.432 pp |

−0.402 + 0.323 = +0.725 pp = the measured recal-minus-transfer gap, exactly.

## Controlled replay (independent frame draw, same held-out frames for every arm)

170 independent null cells (17 DEMAND environments × 10 seeds), 320 calibration +
320 held-out frames per cell, non-overlapping 25 ms tiles, 54,400 held-out frames.
(The revA grid counts 340 = 170 × 2 SNR labels, but null frames are SNR-independent,
so 170 is the number of independent null draws.)

| arm | rule | α=0.20 FAR | α=0.45 FAR | gate | verdict |
|---|---|---|---|---|---|
| B1 cell_quantile30 (codebase `quantile`) | per-cell 1 % quantile, n=30, linear interp | **3.5533 %** | 3.6471 % | repro 2.5–4.0 | PASS |
| B1max cell_quantile30_max | per-cell 1 % quantile, n=30, inverse ECDF (= max) | **3.0882 %** | 3.2059 % | repro 2.5–4.0 | PASS |
| B2 cell_gauss30 | Gaussian B̂,σ̂ refit on the same 30 frames | 3.0294 % | 4.4816 % | (W11 probe) | — |
| C1 cell_quantile320 | per-cell 1 % quantile, n=320 | **1.2978 %** | **1.2812 %** | 0.5–1.5 | PASS |
| D1 pooled320_offset | pooled 1 % quantile (54,400 frames) + per-cell median offset | **0.8346 %** | **0.7996 %** | 0.7–1.3 | PASS |
| A1 transfer_gauss510 | dev-pool Gaussian, absolute level | 0.0074 % | 0.0000 % | — | level-mismatched |

Reproduction of the persisted arms: the 30-frame empirical quantile gives 3.5533 %
against the persisted recalibrated 3.5490 % (Δ = +0.04 pp), and a Gaussian refit on
the same 30 frames gives 3.0294 % against the persisted transferred 2.8235 %
(Δ = +0.21 pp). Two rules pinned at the same floor reproduce both arms from an
unrelated frame draw.

A1/A2 are reported as a negative control on absolute-level transfer: the shared dev
pool's ψ scale is ~17× the DEMAND per-cell scale (B_src = 0.034 at α=0.20 versus a
pooled DEMAND null median of 0.0098), so an unnormalized threshold fires almost never
(0.0074 %). This is why the persisted transfer arm must have carried a per-cell level
normalization; the four calibration rules above are the like-for-like comparison.

## W10c — cluster bootstrap replaces the i.i.d. DKW radius

340 cells resampled as clusters, 4000 reps, percentile 95 %:

| arm | FAR | cluster 95 % | cluster half-width | i.i.d. Wilson half-width | design effect | DKW radius |
|---|---|---|---|---|---|---|
| transfer_uncal | 2.824 % | [2.38, 3.28] | 0.451 pp | 0.321 pp | 1.40× | 1.355 pp |
| noise_recal | 3.549 % | [3.03, 4.06] | 0.515 pp | 0.359 pp | 1.43× | 1.355 pp |
| same_family | 2.794 % | [1.84, 3.82] | 0.990 pp | 0.320 pp | 3.10× | 1.355 pp |

The pre-registered W10c inequality (cluster half-width > DKW radius for all three
arms) is **NOT MET**, and the gate file keeps that verdict. The reason is structural,
not empirical: the DKW radius is a uniform band over the whole CDF, which is far wider
than any pointwise interval at one point, so the two are not comparable quantities.
What the data does establish is the i.i.d. under-statement that matters: cell
clustering widens the pointwise interval by 1.40–3.10× over the i.i.d. binomial
interval, so an i.i.d. radius under-states the tolerance where the decision is made.
Consequence adopted in the text: FAR tolerances are quoted as cluster bootstrap
intervals; the DKW radius is kept as a design reference only and is no longer used to
certify a deviation.

## W11 — why recalibration is 0.73 pp worse

Two mechanisms, both tied to numbers:

1. **Rule placement relative to the floor.** The floor is 1/31 = 3.2258 %. The
   transferred arm's Gaussian tail extrapolation sits 0.402 pp *below* it, the
   recalibrated arm's 30-frame empirical quantile sits 0.323 pp *above* it; the sum is
   the observed 0.725 pp. A quantile taken from 30 frames has expectation k/(n+1) by
   construction and cannot go below the floor; a Gaussian rule read off an
   independently estimated σ can.
2. **Variance inflation from re-estimation.** noise_recal re-estimates bias and scale
   inside each cell (n_dev_null = 30 in every row), so its threshold scatter is 7.80×
   the transferred arm's (τ₁% s.d. 7.5596 vs 0.9694). Because the exceedance
   probability is convex in the threshold near the tail, E[FAR] = k/(n+1) +
   ½|f′(τ)|Var(τ̂) > k/(n+1): the extra scatter converts into extra false alarms.
   The controlled replay reproduces the ordering (B1 3.5533 % > B2 3.0294 %,
   +0.524 pp against the persisted +0.726 pp, |Δ| = 0.20 pp ≤ 0.30 pp gate).

**Consequence:** no text may claim that per-environment recalibration improves FAR.
At n = 30 both rules are pinned at the resolution floor; recalibration only adds
estimation variance. The claim survives only where the dev pool is large (E3-T:
28,800 frames, E4: 246,525 frames), where it is already stated with those sizes.

## Gate summary

| gate | metric | threshold | measured | verdict |
|---|---|---|---|---|
| W10a | held-out FAR@1 %, pooled 54,400 calib frames + per-cell offset | 0.70–1.30 % | 0.8346 % (α=0.20) / 0.7996 % (α=0.45) | **PASS** |
| W10b | held-out FAR@1 %, per-cell n=320 | 0.50–1.50 % and consistent with W10a | 1.2978 % / 1.2812 % | **PASS** |
| W10-repro | held-out FAR@1 %, per-cell n=30 | 2.50–4.00 % | 3.0882 % (max rule) / 3.5533 % (codebase rule) | **PASS** |
| W10c | cluster CI vs DKW radius | cluster half-width > DKW radius | 0.451 / 0.515 / 0.990 pp vs 1.355 pp | **NOT MET as written** (structural; see above) |
| W11 | mechanism accounts for +0.725 pp | within ±0.30 pp, sign correct | −0.402 + 0.323 = +0.725 pp; replay +0.524 pp | **PASS** |
