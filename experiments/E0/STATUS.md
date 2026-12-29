# E0 STATUS — synthetic theory self-check

**Current state: `pilot-fail` → `full-complete / FAIL (frame gate)`.**
Full run `run_20261121_035618`, 20 seeds (0–19), 4 noises × tone/amfm,
pre-registered expansion 10→20. Official contract gate (frame-level deployed
detector): **FAIL**, 0/8 cells pass all three gates. Instantaneous §2.6
theory-calibration口径: tone 3/4 within 0.05; AM-FM outside tone-FOC scope.
Split outcome reported, not merged into a PASS. Per contract §82/§92, E4/E5/E8
should be frozen and reported blocked. See `REPORT.md`, `NEGATIVE_AFTER_AUDIT.md`.

## Full-run actual numbers — run_20261121_035618 (20 seeds pooled)

SNR 0 dB, N=1024, fs=16 kHz, carrier 312.5 Hz (bin 20, 20 periods/frame),
edge_frac 0.20.

| noise | signal | α_D* | α_AUC frame | \|diff\| frame | α_Dinst | \|diff\| inst | AUC(D*) | AUC(α=1) | AUC(peak) | gain | varRel | frame ≤0.05 | inst ≤0.05 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| white | tone | 0.43 | 0.21 | 0.220 | 0.41 | 0.020 | 0.9978 | 0.9829 | 0.9987 | 0.0158 | 0.052 | 0/20 | 20/20 |
| white | amfm | 0.43 | 0.25 | 0.180 | 0.68 | 0.250 | 0.9988 | 0.9962 | 0.9990 | 0.0028 | 0.052 | 0/20 | 0/20 |
| butterworth | tone | 0.35 | 0.24 | 0.110 | 0.32 | 0.030 | 0.9991 | 0.9785 | 0.9993 | 0.0208 | 0.086 | 1/20 | 20/20 |
| butterworth | amfm | 0.35 | 0.29 | 0.060 | 0.38 | 0.030 | 0.9999 | 0.9970 | 0.9999 | 0.0029 | 0.086 | 0/20 | 20/20 |
| pink | tone | 0.62 | 0.23 | 0.390 | 0.59 | 0.030 | 0.9993 | 0.9970 | 0.9997 | 0.0027 | 0.027 | 0/20 | 13/20 |
| pink | amfm | 0.62 | 0.40 | 0.220 | 0.92 | 0.300 | 1.0000 | 0.9999 | 1.0000 | 0.0001 | 0.027 | 0/20 | 0/20 |
| two_band | tone | 0.39 | 0.06 | 0.330 | 0.40 | 0.010 | 0.9991 | 0.9924 | 0.9996 | 0.0072 | 0.117 | 0/20 | 7/20 |
| two_band | amfm | 0.39 | 0.44 | 0.050 | 1.16 | 0.770 | 0.9888 | 0.9869 | 0.9888 | 0.0019 | 0.117 | 2/20 | 0/20 |

Per-seed mean/SD/95% CI and bootstrap gain CIs: see REPORT.md §2.1/§2.2.
Controls: label-shuffle AUC 0.5002 (SD 0.0079) ✓; random-α ablation 0.793.
Baselines: energy ≈1.000 all cells; GLRT tone ≈1.000, amfm 0.874–0.909
(two_band amfm 0.991). 160/160 seeds show an AUC plateau (≥5 bins, ΔAUC<1e-3);
no grid-edge hit in any cell.

## Audit item-by-item (directive 2a–2e)

- **(a) Theory formula** — §2.6 Isserlis working variance re-derived and matched
  to `core.null_variance_working` term by term; sin²(πα/2), |ω|^{2α}, one-sided
  cyclic PSD, DFT bin 2πk/N bin-sum with Nyquist folding all verified. MC
  instantaneous D tracks theory D across α (see REPORT §6).
- **(b) Grid** — ✓ 151 points, step 0.01, [0,1.5]; not 0.05, not truncated.
- **(c) Frame / alignment** — ✓ N=1024, 20.0 carrier periods, exact bin 20.
- **(d) Estimator / plateau** — AUC saturated >0.95 over 83–150 consecutive
  bins; frame AUC argmax non-unique. Localization reported from two D curves:
  frame-mean D (deployed) and MC-instantaneous D (theory口径).
- **(e) Boundary** — no peak at α=0 or 1.5 in any cell; no monotone high-α
  dominance.

## Root cause (documented scope boundaries, not patched as bugs)

1. AUC ceiling at 0 dB: empirical separation far above Gaussian theory
   (AUC_th 0.73–0.81 vs empirical 0.99+); rank scores compress the α=1 vs peak
   gap to 0.000–0.021.
2. Frame aggregation: §2.6 variance is instantaneous; frame averaging reduces
   high-α variance less (longer Ψ correlation, N_eff drops with α), shifting
   the frame-level optimum left. Measured N_eff white α=0.10 ≈173, α=1.00 ≈25.5.
3. AM-FM is outside the constant-carrier FOC: μ_s = sin²(πα/2)a²ω_s^{2α} does
   not hold under instantaneous FM; inst D moves to high α.
4. two_band variance calibration 11.7%: narrow-band moment on the N=1024 bin
   grid; design PSD vs realized moment system bias. common unchanged, pending
   organizer ruling (E0-ISS-001 related).

## Independent recomputation

- scipy Mann–Whitney U AUC matches `metrics.auc_rank` to 0.00e+00 at 12 sampled
  α per noise; d′ ordering confirms the AUC curve.
- Variance rel>0.10 bins concentrate at α≤0.12 (removable singularity).

## Artifacts

- `run_20261121_035618/`: results.csv/json (25368 rows), per_seed.csv (160
  rows), manifest.json (`seed_expansion`, `n_seeds: 20`), curves.json,
  fig_alpha_auc.png, fig_alpha_deflection.png, fig_pred_vs_emp.png.
- `REPORT.md`, `NEGATIVE_AFTER_AUDIT.md`, `ITERATION_LOG.md`.

## Theory predictions (discrete bin moments, 312.5 Hz)

| noise | α_D* | α_SNR* | AUC_th(D*) | AUC_th(1) | theory gain |
|---|---|---|---|---|---|
| white | 0.43 | 0.26 | 0.7510 | 0.7013 | 0.0497 |
| butterworth | 0.35 | 0.22 | 0.7263 | 0.5650 | 0.1613 |
| pink | 0.62 | 0.66 | 0.8097 | 0.7854 | 0.0243 |
| two_band | 0.39 | 0.40 | 0.7629 | 0.7412 | 0.0216 |

---

## v2 复审（2026-11-21，run_v2_20261121_120221）

**State: `done(partial)`** — v2 theory-upgrade rerun complete; negative result retained.

- **Timebox**: started_at 2026-11-21 11:56 (CST) · deadline 13:06 (70 min) · stopped_at 12:14:26 (CST) · compute elapsed 519.9 s.
- **Verdict**: 旧判据 **0/8 FAIL**（复算与 v1 一致）；新判据（N_eff 修正输入，阈值不变）**0/8 FAIL** → `negative-after-audit (v2)`。
- **Gate counts (v2)**: err ≤0.05 4/8；gain ≥0.02 1/8 点估计（butterworth tone 0.0208，CI [0.0178, 0.0238] 跨线）；varRel ≤10% **0/8**。
- **Root cause (v2 audit)**: ① P1 N_eff 工作式方向正确、绝对尺度偏大约 3 倍（provisional ρ̄=0.90，C2 未闭合），帧方差标定 0/8；② 0 dB AUC 天花板压缩阶间增益，理论修正不改变秩饱和；③ AM-FM 时变载频仍出恒定载频 FOC 域外；④ pink/two_band 窄带长记忆未被 β_bw 钩子刻画；⑤ ρ_f 帧间重叠项在单帧合成统计量上缺对应实现（o=0 敏感性已登记，非门禁口径）。
- **Independent recompute**: white tone seed 0 重生成，MWU vs auc_rank 差 0.00e+00，峰值 α=0.18 与旧 per_seed 一致；shuffle AUC 0.5002 ✓。
- **Partial / not-run**: H1 与 energy/GLRT baseline 未重跑（冻结自旧 run 同批实现）；CV_inst 取 Isserlis 工作式比值，未用新鲜 dev-null MC CV 重标；ρ_f 单帧适用性、N_eff 绝对尺度标定留待 C2 闭合。
- **Disposition**: D1 帧级 claim 继续不进正文；C7 瞬时/解析口径维持正文（限瞬时纯音）；E4/E5/E8 维持 exploratory/blocked 降级。旧 run `run_20261121_035618` 与全部旧数字原样保留。
- **Artifacts**: `run_v2_20261121_120221/{results.csv, results.json, per_seed_v2.csv, manifest.json}`；REPORT.md §v2.1–v2.6；V2_ROW.md。
