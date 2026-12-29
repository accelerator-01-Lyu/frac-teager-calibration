# E4 REPORT — MS-SNSD speech presence detection (α_D* score-order TEO vs baselines)

> **EXPLORATORY (E0 gate FAIL; not confirmatory)**
>
> **E0 frame-level gate FAIL → E4 结果仅作 exploratory benchmark，不作为 DT3 帧级检测增益的确认证据。**
>
> **v2 full rerun verdict (2026-11-21, `run_v2_20261121_123205`): `EXPLORATORY`.**
> Coverage gate Scope B met (2,620 utt / 80 spk / 14 noise / 5 SNR), but the
> pre-registered OR success line is **not** met: vs the best baseline the
> α_D* score neither reaches AUC +0.02 nor EER −10% at any SNR, and the
> best-baseline paired 95% CI crosses 0. Full v2 detail is appended at the end
> (`## v2 复审`); the v1 numbers below are preserved unchanged.
>
> E0 full 20-seed run (`run_20261121_035618`): frame-level official gate FAIL
> 0/8 cells; instantaneous pure-tone口径 3/4 cells ≤0.05. Root cause: frame
> aggregation lowers the effective sample count at high α, shifting the frame-level
> AUC peak left; AM-FM carrier drift exceeds the constant-carrier FOC range.
> Independent MWU AUC diff 0.00, shuffle 0.500; variance calibration white
> 0.052 / butter 0.086 / pink 0.027 pass, two_band 0.117 fail. Per the parent
> directive the original "pilot fail → kill" hard gate is not executed, but the
> success line is still judged and reported below as an `exploratory verdict`.

- Run: `run_full_20261121_065830` (mode=full, time-boxed)
- Pilot: `run_pilot_20261121_063847` (30 utterances, seeds 0–2; exploratory loss)
- Date: 2026-11-21 (UTC+8) · harness `run_e4.py` · shared core from `experiments/common/`

## 1. Verdict

- **exploratory verdict: `tie`** (harness `summary.json`: `verdict=tie`).
- **Tag: `exploratory-negative`** — the EER success line fails: α_D* EER relative
  drop ≥10% in **0/5** SNR buckets. Per directive this triggers the seven-step
  audit (`NEGATIVE_AFTER_AUDIT.md`); the result must **not** be read as
  confirmatory evidence for a DT3 frame-level detection gain.
- Success-line counts (pooled, d_star vs teo_a1):
  - AUC gain ≥ 0.02: **4/5** buckets.
  - EER relative drop ≥ 10%: **0/5** buckets.
  - Paired bootstrap CI vs TEO excludes 0 in 3/5 buckets (`ci_vs_teo_clean=true`).
- Negative controls: shuffle-label AUC d_star 0.5021, teo_a1 0.5006
  (`controls_ok=true`); no leakage signal detected.

## 2. Formal data table

| field | value |
|---|---:|
| n_utterances (scored, held-out test) | **60** (first 60 of 1,100 clean_test; remaining 1,040 **not-run (time-boxed)**) |
| n_speakers (test) | **0 identifiable** — clean_test speaker labels unavailable (`clnsp<idx>`); split is utterance-level |
| n_noise_types (test) | **9** canonical noise_test categories |
| duration_hours (scored subset) | **0.1982** h (full clean_test 3.6399 h; unscored) |
| split | utterance-level held-out test; dev = 12 dev speakers from clean_train, train folds = 46 speakers; B̂/σ0/τ calibrated on dev noise_train only; noise_test is test-only |

Supporting inventory (read-only scan, `scratch/e4_inventory.json`): clean_train
23,075 unique stems / 58 speakers / 19.0309 h; clean_test 1,100 / 3.6399 h;
noise_train 128 / 3.2905 h / 15 canonical; noise_test 51 / 0.6588 h / 9
canonical. clean train/test stem intersection = 0; noise train/test share 42 stem
names but **0 identical SHA-256** (distinct recordings). All audio 16 kHz mono
PCM16, 0 header errors.

## 3. Frozen protocol

- fs 16 kHz; frame 25 ms / hop 10 ms; FFT 512–1024; edge_frac 0.20.
- α grid [0, 1.5] step 0.01; α_D* / α_SNR* selected on dev moment + dev carrier;
  B̂ / σ0 / threshold from dev noise-only; test never calibrated.
- SNR {-5, 0, 5, 10, 15} dB; **10 fixed mixing seeds** 0–9 (no seed swaps).
- Metrics: AUC (exact rank), EER, P_D@FAR 1%/5%, d′; utterance-cluster bootstrap
  1000 resamples (seed 20261121); paired bootstrap + Holm per SNR bucket.
- Detectors: energy, TEO α=1 (`teo_a1`), α_SNR* (`snr_star`), α_D* (`d_star`),
  GLRT matched-filter reference, HF energy, spectral flux.
- Selected orders (dev): **α_D*=0.24, α_SNR*=0.01, f0=220.0 Hz**.
  Dev empirical deflection/SNR argmax: α_D=0.80, α_SNR=0.62 (analytic vs
  empirical divergence — see Limitations and audit §1/§4).
- External VAD backends probed: webrtcvad=false, silero_vad=false, torch=false,
  librosa=false; recorded unavailable, not faked.
- Runtime: order selection 48.2 s; scoring 501.1 s (72,000 frames, ψ 1.02
  ms/frame); main aggregation 29.0 s; pooled bootstrap 220.7 s; paired bootstrap
  434.2 s; Holm/controls seconds; total 1008.9 s.

## 4. Pooled main table — AUC [95% cluster-bootstrap CI], EER, P_D@1%, P_D@5%, d′

60 utterance clusters, 14,400 frames per detector per SNR bucket (36,000 H1 /
36,000 H0 overall). Source: `pooled_by_snr.csv`.

### SNR = -5 dB

| detector | AUC [CI] | EER | P_D@1% | P_D@5% | d′ |
|---|---|---:|---:|---:|---:|
| energy | 0.615 [0.573, 0.659] | 0.433 | 0.013 | 0.083 | 0.087 |
| teo_a1 (α=1) | 0.590 [0.546, 0.635] | 0.437 | 0.011 | 0.056 | 0.021 |
| snr_star (α=0.01) | 0.527 [0.484, 0.573] | 0.463 | 0.011 | 0.054 | 0.018 |
| **d_star (α_D*=0.24)** | **0.615 [0.570, 0.662]** | **0.431** | 0.010 | 0.076 | 0.060 |
| glrt | 0.628 [0.591, 0.664] | 0.415 | 0.014 | 0.072 | 0.123 |
| hf_energy | 0.513 [0.466, 0.562] | 0.497 | 0.009 | 0.048 | -0.012 |
| spectral_flux | 0.577 [0.534, 0.618] | 0.438 | 0.011 | 0.061 | 0.126 |

### SNR = 0 dB

| detector | AUC [CI] | EER | P_D@1% | P_D@5% | d′ |
|---|---|---:|---:|---:|---:|
| energy | 0.687 [0.654, 0.722] | 0.377 | 0.031 | 0.189 | 0.328 |
| teo_a1 (α=1) | 0.648 [0.607, 0.690] | 0.385 | 0.012 | 0.066 | 0.025 |
| snr_star (α=0.01) | 0.552 [0.502, 0.600] | 0.434 | 0.013 | 0.062 | 0.014 |
| **d_star (α_D*=0.24)** | **0.688 [0.650, 0.725]** | **0.373** | 0.019 | 0.153 | 0.245 |
| glrt | 0.698 [0.660, 0.737] | 0.362 | 0.041 | 0.158 | 0.312 |
| hf_energy | 0.466 [0.421, 0.511] | 0.510 | 0.009 | 0.041 | -0.029 |
| spectral_flux | 0.628 [0.586, 0.668] | 0.402 | 0.010 | 0.109 | 0.286 |

### SNR = 5 dB

| detector | AUC [CI] | EER | P_D@1% | P_D@5% | d′ |
|---|---|---:|---:|---:|---:|
| energy | 0.757 [0.723, 0.790] | 0.316 | 0.123 | 0.362 | 0.643 |
| teo_a1 (α=1) | 0.742 [0.697, 0.783] | 0.323 | 0.018 | 0.113 | 0.129 |
| snr_star (α=0.01) | 0.576 [0.531, 0.624] | 0.411 | 0.021 | 0.107 | 0.020 |
| **d_star (α_D*=0.24)** | **0.761 [0.724, 0.798]** | **0.309** | 0.075 | 0.329 | 0.521 |
| glrt | 0.736 [0.694, 0.775] | 0.324 | 0.162 | 0.335 | 0.590 |
| hf_energy | 0.502 [0.444, 0.553] | 0.521 | 0.012 | 0.047 | -0.012 |
| spectral_flux | 0.696 [0.652, 0.734] | 0.364 | 0.035 | 0.221 | 0.535 |

### SNR = 10 dB

| detector | AUC [CI] | EER | P_D@1% | P_D@5% | d′ |
|---|---|---:|---:|---:|---:|
| energy | 0.825 [0.788, 0.856] | 0.270 | 0.325 | 0.516 | 0.766 |
| teo_a1 (α=1) | 0.779 [0.726, 0.822] | 0.281 | 0.038 | 0.246 | 0.225 |
| snr_star (α=0.01) | 0.629 [0.587, 0.677] | 0.382 | 0.032 | 0.176 | 0.041 |
| **d_star (α_D*=0.24)** | **0.815 [0.774, 0.849]** | **0.263** | 0.229 | 0.486 | 0.681 |
| glrt | 0.781 [0.747, 0.816] | 0.297 | 0.325 | 0.479 | 0.617 |
| hf_energy | 0.482 [0.431, 0.530] | 0.532 | 0.021 | 0.069 | 0.077 |
| spectral_flux | 0.720 [0.674, 0.758] | 0.335 | 0.106 | 0.360 | 0.755 |

### SNR = 15 dB

| detector | AUC [CI] | EER | P_D@1% | P_D@5% | d′ |
|---|---|---:|---:|---:|---:|
| energy | 0.850 [0.819, 0.879] | 0.225 | 0.480 | 0.636 | 0.786 |
| teo_a1 (α=1) | 0.819 [0.784, 0.854] | 0.236 | 0.139 | 0.410 | 0.290 |
| snr_star (α=0.01) | 0.655 [0.613, 0.700] | 0.352 | 0.112 | 0.318 | 0.118 |
| **d_star (α_D*=0.24)** | **0.852 [0.819, 0.884]** | **0.223** | 0.442 | 0.622 | 0.720 |
| glrt | 0.795 [0.758, 0.828] | 0.282 | 0.470 | 0.553 | 0.638 |
| hf_energy | 0.458 [0.416, 0.498] | 0.541 | 0.039 | 0.094 | 0.163 |
| spectral_flux | 0.740 [0.698, 0.782] | 0.310 | 0.259 | 0.478 | 0.908 |

## 5. α_D* vs α=1 TEO — per-SNR contrast

Source: `paired_diffs.csv`, `holm.csv`, `summary.json`. Paired CI over utterance
clusters (1000 resamples); Holm p from per-seed one-sample t-test on AUC diffs
(n=10 seeds, per SNR bucket).

| SNR (dB) | AUC d* | AUC TEO | AUC gain | EER d* | EER TEO | EER rel. drop | paired CI (d*−TEO) | Holm p |
|---:|---:|---:|---:|---:|---:|---:|---|---:|
| -5 | 0.615 | 0.590 | +0.0255 | 0.431 | 0.437 | 1.3% | [-0.0054, 0.0549] | 0.00122 |
| 0 | 0.688 | 0.648 | +0.0393 | 0.373 | 0.385 | 3.0% | [0.0151, 0.0657] | 3.39e-05 |
| 5 | 0.761 | 0.742 | +0.0187 | 0.309 | 0.323 | 4.3% | [-0.0053, 0.0454] | 1.58e-05 |
| 10 | 0.815 | 0.779 | +0.0356 | 0.263 | 0.281 | 6.5% | [0.0113, 0.0625] | 9.13e-07 |
| 15 | 0.852 | 0.819 | +0.0327 | 0.223 | 0.236 | 5.7% | [0.0146, 0.0503] | 1.17e-06 |

- Per-seed direction: **49/50** seed-SNR cells d_star AUC > teo_a1; mean
  per-cell difference +0.040, min -0.0007 (`per_seed.csv`).
- d_star vs energy: paired CI crosses 0 in all 5 buckets (AUC difference within
  ±0.002); d_star does not beat plain energy at the frame level here.
- d_star vs snr_star: positive in all buckets (CI above 0); note α_SNR*=0.01
  sits on the lower grid edge and this baseline is weak by construction.
- d_star vs hf_energy / spectral_flux: positive, CI above 0 in most buckets;
  hf_energy is near chance throughout.
- d_star vs glrt: mixed; CI crosses 0 at -5/0/5/10 dB, above 0 at 15 dB.

## 6. Noise-type stratification (SNR-pooled, mean over 10 seeds)

Source: `stratified_noise_pooled.csv`; full SNR × noise grid in
`stratified_by_noise.csv` (5 SNR × 9 cats × 2 detectors, all cells run; no
not-run cells inside the scored subset).

| noise category | AUC d* | AUC TEO | ΔAUC | EER d* | EER TEO | P_D@5% d* | P_D@5% TEO | d′ d* | d′ TEO |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| air_conditioner | 0.774 | 0.769 | +0.005 | 0.296 | 0.304 | 0.489 | 0.430 | 0.713 | 0.461 |
| announcements | 0.733 | 0.740 | -0.007 | 0.326 | 0.329 | 0.362 | 0.371 | 0.666 | 0.521 |
| copy_machine | 0.718 | 0.626 | +0.092 | 0.329 | 0.405 | 0.309 | 0.159 | 0.561 | 0.253 |
| door_shutting | 0.800 | 0.781 | +0.018 | 0.256 | 0.270 | 0.347 | 0.225 | 0.475 | 0.252 |
| eating_munching | 0.790 | 0.742 | +0.047 | 0.261 | 0.304 | 0.291 | 0.138 | 0.454 | 0.160 |
| multi_talker_babble | 0.727 | 0.714 | +0.013 | 0.330 | 0.339 | 0.343 | 0.292 | 0.572 | 0.408 |
| neighbor_speaking | 0.731 | 0.721 | +0.010 | 0.332 | 0.333 | 0.304 | 0.245 | 0.522 | 0.304 |
| typing | 0.793 | 0.708 | +0.086 | 0.272 | 0.336 | 0.334 | 0.180 | 0.612 | 0.272 |
| vacuum_cleaner | 0.694 | 0.560 | +0.134 | 0.367 | 0.472 | 0.334 | 0.125 | 0.585 | 0.197 |

ΔAUC favors d_star in 8/9 categories; announcements is the one cell where TEO
is slightly higher. Gains concentrate in impulsive/typing/vacuum/copy-machine
backgrounds; they are small against steady air-conditioner and babble.

## 7. Limitations (do not mask)

1. **Test speaker identity unavailable.** clean_test filenames are `clnsp<idx>`;
   speaker labels cannot be mapped, so the test split is **utterance-level**, not
   speaker-independent. A speaker could in principle appear across the test set;
   the train-side dev split (12 vs 46 speakers) is speaker-independent, but test
   independence cannot be verified from labels. clean train/test stem
   intersection = 0, and noise train/test SHA-256 intersection = 0.
2. **Time-boxed sample.** Only 60 of 1,100 clean_test utterances were scored
   (0.1982 h); the remaining 1,040 utterances are **not-run (time-boxed)**, not
   estimated. Cluster CIs and per-seed spread reflect this subset only.
3. **Analytic vs empirical order selection divergence.** Dev analytic choice
   α_D*=0.24 / α_SNR*=0.01, while the dev empirical deflection/SNR argmax lands
   at 0.80 / 0.62. α_SNR*=0.01 sits on the lower α-grid edge; the α_SNR*
   baseline is therefore a weak edge case, and the dev/test口径 mismatch is
   unresolved in this run.
4. **H1 label follows utterance boundaries.** Internal pauses in clean speech are
   labeled speech-active; no second VAD mask was applied (external VAD backends
   unavailable).
5. **GLRT reference is a white-noise matched filter.** No PSD whitening was
   applied; common.glrt_score PSD grid length mismatch is a known limitation.
6. **Frame-level context only.** One 25 ms frame per score; no temporal
   smoothing/hangover. E0's frame-aggregation N_eff issue is upstream and
   unresolved; this run cannot confirm any DT3 frame-level gain.
7. **Holm per-seed test n=10 seeds.** Small-sample t-test; Holm-adjusted p-values
   are reported but should be read alongside the cluster bootstrap CIs, not
   alone.

## 8. Audit disposition

Seven-step audit (code correctness, data integrity, seed sensitivity, baseline
fairness, independent metric recompute, power analysis, conclusion) is recorded
in `NEGATIVE_AFTER_AUDIT.md`. Outcome: **negative after audit on the EER success
line**; AUC direction is consistent but small and does not separate from energy.

## 9. Artifacts (`run_full_20261121_065830/`)

`results.csv`, `results.json`, `per_seed.csv`, `pooled_by_snr.csv`,
`paired_diffs.csv`, `holm.csv`, `dev_order_curve.csv`,
`stratified_by_noise.csv`, `stratified_noise_pooled.csv`, `summary.json`,
`roc_snr-5.png`, `roc_snr0.png`, `roc_snr5.png`, `roc_snr10.png`,
`roc_snr15.png`, `auc_vs_snr.png`, `stratified_bars.png`, `manifest.json`.
Per-file SHA-256 for source audio: `scratch/e4_inventory.json`.

CONTRACT-COMPLIANCE: shared_core=True, same_split=True, same_threshold_rule=True, same_alpha_grid=True, same_metric_implementation=True; operators/bias/grid/threshold/metrics/baselines imported from common; B̂/σ0/τ and α selection on dev noise_train + dev-speaker slice only; clean_test never calibrated; cluster bootstrap 1000 resamples seed 20261121; missing VAD backends recorded unavailable, not faked.

---

## v2 复审：speaker-independent 帧级 VAD benchmark（protocol v2）

> **v2 verdict: `EXPLORATORY`**（`summary.json`: `verdict=EXPLORATORY`,
> `scope_b_met=true`）。覆盖规模达标，但预注册成功线（OR）未过；按 2026-11-21
> 定稿指令，E4 进入 Limitations，不再迭代、不换基线、不调阈值。v1 以上数字原样保留。

- **v2 run**: `experiments/E4/run_v2_20261121_123205/`（mode=full；harness
  `run_e4_v2.py`；协议 `CONSTRUCTED_VAD_BENCHMARK.md`）
- **supersedes**: `run_full_20261121_065830`（旧目录与旧 REPORT 数字未改）
- **Pilot 证据保留**: `run_v2_20261121_120124`（200 句 / 4 spk / 3 SNR，
  exploratory tie；shuffle 0.5001/0.4981/0.5052，独立 AUC 复算差 0.0），未删。
- **Split**: LibriSpeech dev-clean 40 spk（仅校准）/ test-clean 40 spk（评估）；
  `build_inventory()` 脚本断言 speaker 交集 = 0（`inventory.json`
  `n_speaker_intersection=0`）。
- **Orders（dev 校准，test 未参与）**: α_D*=0.20，α_SNR*=0.01，ω_s=120.0 Hz，
  cv_corrected α=1.50；dev 经验 argmax D=1.50 / SNR=0.06（解析-经验分歧登记）。

### v2.1 覆盖规模（`summary.json` → `data_counts` / `manifest.json`）

| 项 | 值 |
|---|---:|
| test 句数（cluster） | 2,620（≥2,000 达标） |
| 说话人 | 80（dev 40 / test 40；交集 0） |
| 噪声类 | 14（MS-SNSD + DEMAND 映射） |
| SNR 档 | −5, 0, 5, 10, 15 dB（5 档全跑，未降 3 档） |
| 帧记录数 | 493,050（每 SNR 98,610；2,620 clusters/SNR） |
| 时长 | 0.6616 h（帧封顶后口径） |
| not-run 格 | `[]`；`deadline_hit=false` |
| 耗时 | 4,450.4 s；cell 均值 0.0364 s，p95 0.0579 s；bootstrap 1000，seed 20261121 |

### v2.2 成功线（预注册 OR：相对 best baseline，AUC +0.02 **或** EER 相对降 ≥10%；
配对 95% CI 不跨 0；Holm ≥1 条 p<0.05）

| SNR (dB) | best baseline | AUC d* | AUC base | ΔAUC | EER d* | EER base | EER 相对降 | 配对 CI low（d*−base） |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| −5 | fixed_05 | 0.7495 | 0.7586 | −0.0091 | 0.3169 | 0.3060 | −3.55% | −0.0258 |
| 0 | raw_psi_d | 0.8624 | 0.8624 | 0.0000 | 0.2092 | 0.2092 | 0.0% | 0.0000 |
| 5 | raw_psi_d | 0.9601 | 0.9601 | 0.0000 | 0.1147 | 0.1147 | 0.0% | 0.0000 |
| 10 | energy | 0.9881 | 0.9930 | −0.0049 | 0.0523 | 0.0489 | −6.97% | −0.0094 |
| 15 | energy | 0.9992 | 0.9997 | −0.0004 | 0.0214 | 0.0162 | −31.46% | −0.0010 |

**判定清单（`success_line`）**:

- `auc_gain_ge_0.02_vs_best_baseline`: **false**（5/5 档 ΔAUC ≤ 0，无 +0.02）
- `eer_rel_drop_ge_10pct_vs_best_baseline`: **false**（0/5 档达 10%；10/15 dB 反向变差）
- `paired_ci_excludes_0`: **false**（best-baseline CI 在 −5/10/15 跨 0 或为负；
  0/5 dB best baseline 即 raw_psi_d，差恒为 0）
- `holm_p_lt_0.05_at_least_one`: **true**，但显著对比均指向弱基线
  （teo_a1 / fixed_15 / snr_star / hf_energy）；对最强基线 energy / fixed_05，
  d* 的逐句 AUC 差为负且 Holm 后显著（−5 dB vs fixed_05 mean −0.0203,
  p_holm 1.45e-37；10 dB vs energy −0.0038, 1.71e-40；15 dB vs energy
  −0.0019, 7.06e-22），方向不利于 d*。
- **结论**: OR 两支（AUC / EER）均未达线，CI 跨 0 → **不满足确认条件**；
  Holm 显著不能弥补主指标未达 best baseline。Scope A 维持锁定，**不升 Scope B**。

### v2.3 审计与负控制

- **Speaker 交集**: `inventory.json` dev 40 / test 40，交集 0（脚本断言通过）。
- **负控制（shuffle 标签）**: d* 0.4996，teo_a1 0.5006，energy 0.5005；
  |AUC−0.5| ≤ 0.10，`controls_ok=true`。
- **独立复算**: air_conditioner @ −5 dB，7,068 帧；rank AUC 0.7638，
  手动 pairwise 0.7780，abs_diff 0.0142（pairwise 为每类 400 帧封顶子集，
  见 v2.4 注 3）。
- **dev-only 校准**: α/B̂/σ₀/τ 仅用 dev-clean + dev 噪声池；test-clean 未参与校准。

### v2.4 Limitations（不掩饰）

1. **d* 未超过最强基线**: −5 dB 输给 fixed_05，10/15 dB 输给 energy（AUC 与
   EER 双双偏弱）；0/5 dB 与 raw ψ_d 持平。帧级 FTEO 相对能量/固定阶 TEO 无
   可测增益。
2. **manifest 计数伪影（已独立复核）**: `data_counts.n_test_speakers=64` 为
   计数伪影；`inventory.json` 与 scored records 独立计数均为 **test 40 spk**
   （dev 40，合计 80），交集 0。**权威值 = 40，该伪影不影响覆盖门禁与判定**，
   任何指标结论不依赖此字段。
3. **d* 与 raw ψ_d 同构**: `score_d_star = ψ_d − B[a_d]`，相对 `raw_psi_d = ψ_d`
   仅常数平移；秩 AUC / EER 对单调平移不变，故两者逐档完全相等，
   `d_star − raw_psi_d` 对比恒为 0，不应视为独立基线增益。
4. **pairwise 复算为封顶子集**: 为规避 4 万×4 万外积的 >1.5 GiB 内存峰值，
   独立 pairwise AUC 在每类 400 帧随机子集上计算；0.0142 的偏差含子集抽样
   成分，非全量 pairwise 复算。
5. **帧封顶跨版本混用**: 早期缓存行 H1/H0 封顶 24/24，resume7 起改为 18/18；
   池化帧同时含两档封顶（记录于 run notes），不影响 cluster 级 AUC 口径。
6. **帧级上下文**: 单 25 ms 帧评分，无时域平滑/hangover；E0 帧聚合 N_eff
   上游问题未解，本跑不能确认任何 DT3 帧级检测增益。
7. **止损执行**: 按定稿指令，未达线即止；未做第二轮 full、未换基线、未调阈值，
   剩余未跑格在本跑为 0（`not_run=[]`）。

### v2.5 产物（`run_v2_20261121_123205/`）

`results.csv` / `results.json` / `pooled_by_snr.csv` / `paired_diffs.csv` /
`holm.csv` / `frames.csv` / `records_checkpoint.csv` / `dev_order_curve.csv` /
`inventory.json` / `summary.json` / `manifest.json`。

CONTRACT-COMPLIANCE v2: protocol_version=v2, supersedes=run_full_20261121_065830;
shared_core=True, same_split=True, same_threshold_rule=True, same_alpha_grid=True,
same_metric_implementation=True; α/B̂/σ₀/τ dev-only; test-clean never calibrated;
cluster bootstrap 1000 seed 20261121; speaker-disjoint split intersection 0;
shuffle controls ≈0.50; old v1 run and pilot run preserved unchanged; verdict
EXPLORATORY, Scope B not met on the success line.
