# W9 R4.19 · PATCH（替换句与表行；数字全部来自 `results.json#g4_contam`）

口径：SNR 为功率比 `SNR_dB=10 log10(P_s/P_n)`；噪声保持参考二阶矩，mixer 不缩放噪声；语音单位功率化后按 `g_s=10^{SNR/20}√P_n` 缩放；三档污染 0 / 0.1% / 1%，n_null=20,000，n_h1=5,004，Wilson 95%。旧值 294σ₀、Pd=1.0、FAR=0.0、0.0665/0.0666/0.0669 σ₀、1.1%/6.6%/1.4%/5.5%、1.0%/6.8% 全部作废。

> 以下每条替换句后标注证据 key；PATCH 落地前不要手改 tex，本文件供 organizer 背诵替换。

---

## 1. `sections\abstract.tex:27`（整句替换）

旧：
> Contaminating dev frames with a $1\%$ weak target moves the $1\%$ threshold by $0.067\,\sigma_0$, with the realized false-alarm rate at $1.1\%$ and $6.6\%$ for the $1\%$ and $5\%$ targets.

新：
> Contaminating up to $1\%$ of calibration null frames with a $-20$ dB weak target leaves the deployed false-alarm rate at $4.4\%$ ($1\%$ threshold) and $6.5\%$ ($5\%$ threshold), with Pd@$5\%$ at $7.8\%$; the $1\%$ threshold drift remains within $0.005\,\sigma_0$.
%% evidence: g4_contam.levels[0.010].far01; g4_contam.levels[0.010].far05; g4_contam.levels[0.010].pd05; g4_contam.levels[0.010].drift.drift01_sigma0

---

## 2. `sections\sec6_experiments.tex:1124-1132`（g4-robust 表，Dev null contaminated 行，两列整体替换）

旧条件列：
> $0$/$0.1\%$/$1\%$ of dev frames carry a $-20$ dB weak target; noise held at unit sample variance, tone scaled to the target SNR, $R=1000$ repeats; dev and test nulls on the same unit-variance distribution (sample variance $1.00053$ / $0.99908$)

新条件列：
> $0$/$0.1\%$/$1\%$ of the shared null pool carries a $-20$ dB weak target; noise held at its reference second moment, voice scaled by $g_s=10^{\mathrm{SNR}/20}\sqrt{P_n}$; $n_{\text{null}}=20{,}000$, $n_{\text{H1}}=5{,}004$, fixed seeds

旧结果列：
> Three levels are tabulated in Table~\ref{tab:g4-contam}; the $1\%$ threshold drift stays within $0.067\,\sigma_0$, and the FAR@$5\%$ observation $6.6\%$ is slightly above the nominal $5\%$. This check runs under the clean-reference $\sigma_0$ scale; the dev pool should nevertheless be screened for target leakage before calibration.

新结果列：
> Three levels are tabulated in Table~\ref{tab:g4-contam}; FAR@$1\%$ stays at $4.4\%$/$4.4\%$/$4.5\%$, FAR@$5\%$ at $6.5\%$/$6.5\%$/$6.5\%$, Pd@$5\%$ is $7.8\%$ throughout, and the largest $1\%$ threshold drift is $0.005\,\sigma_0$. The dev pool should nevertheless be screened for target leakage before calibration.
%% evidence: g4_contam.levels[0.000].far01; g4_contam.levels[0.001].far01; g4_contam.levels[0.010].far01; g4_contam.levels[0.000].far05; g4_contam.levels[0.001].far05; g4_contam.levels[0.010].far05; g4_contam.levels[0.010].pd05; g4_contam.levels[0.010].drift.drift01_sigma0

---

## 3. `sections\sec6_experiments.tex:1176-1185`（tab:g4-contam 表 caption 整体替换）

旧：
> Weak-target contamination of the dev null pool --- G4 synthetic protocol: a $-20$ dB tone planted in unit-variance synthetic noise, $R=1000$ repeats; noise held at unit sample variance, dev and test nulls on the same unit-variance distribution, sample variance $1.00053$/$0.99908$. Both the FAR and the Pd columns are G4 synthetic readings on the planted-tone frames and are not comparable with the E3-D deployment rates of Table~\ref{tab:pd} or the E4 replay rates of Table~\ref{tab:baseline}. Drift is in clean-reference $\sigma_0$. The FAR@$5\%$ observation $6.6\%$ is slightly above the nominal $5\%$ (Wilson $95\%$ CI $5.2$--$8.3\%$, $n=1{,}000$ null frames). The contamination sensitivity holds only under the clean-sd0 scale.

新：
> Weak-target contamination of the calibration null pool at $-20$ dB (power-ratio SNR). Noise is held at its reference second moment and the voice is scaled by $g_s=10^{\mathrm{SNR}/20}\sqrt{P_n}$; the shared null pool has $20{,}000$ frames and the H1 reference pool $5{,}004$ frames, with fixed replacement seeds. Readings use the frozen dev-calibrated threshold; Wilson $95\%$ intervals. Drift is in clean-reference $\sigma_0$. The Pd column is scored on the fixed H1 reference pool and is independent of the null contamination level.
%% evidence: g4_contam.protocol; g4_contam.levels[0.000].seeds; g4_contam.levels[0.010].seeds

---

## 4. `sections\sec6_experiments.tex:1194-1196`（表行三行替换）

旧三行：
```
$0$ & $0.0665\,\sigma_0$ & $0.0364\,\sigma_0$ & $1.1\%$ & $6.6\%$ & $1.4\%$ & $5.5\%$ \\
$0.1\%$ & $0.0666\,\sigma_0$ & $0.0365\,\sigma_0$ & $1.1\%$ & $6.6\%$ & $1.4\%$ & $5.5\%$ \\
$1\%$ & $0.0669\,\sigma_0$ & $0.0367\,\sigma_0$ & $1.1\%$ & $6.6\%$ & $1.4\%$ & $5.5\%$ \\
```

新三行：
```
$0$ & $0.000\,\sigma_0$ & $0.000\,\sigma_0$ & $4.4\%$ & $6.5\%$ & $5.2\%$ & $7.8\%$ \\
$0.1\%$ & $0.000\,\sigma_0$ & $0.000\,\sigma_0$ & $4.4\%$ & $6.5\%$ & $5.2\%$ & $7.8\%$ \\
$1\%$ & $0.005\,\sigma_0$ & $0.011\,\sigma_0$ & $4.5\%$ & $6.5\%$ & $5.2\%$ & $7.8\%$ \\
```
%% evidence: g4_contam.levels[0.000].drift.drift01_sigma0; g4_contam.levels[0.000].drift.drift05_sigma0; g4_contam.levels[0.000].far01; g4_contam.levels[0.000].far05; g4_contam.levels[0.000].pd01; g4_contam.levels[0.000].pd05; g4_contam.levels[0.001].drift.drift01_sigma0; g4_contam.levels[0.001].far01; g4_contam.levels[0.010].drift.drift01_sigma0; g4_contam.levels[0.010].drift.drift05_sigma0; g4_contam.levels[0.010].far01; g4_contam.levels[0.010].far05; g4_contam.levels[0.010].pd01; g4_contam.levels[0.010].pd05

Wilson 95%（供正文散文/脚注，不入表行）：
- 0：FAR@1% 4.43% [4.15, 4.72]；FAR@5% 6.49% [6.16, 6.84]；Pd@5% 7.77% [7.06, 8.55]
- 0.1%：FAR@1% 4.43% [4.15, 4.72]；FAR@5% 6.49% [6.16, 6.84]；Pd@5% 7.77% [7.06, 8.55]
- 1%：FAR@1% 4.47% [4.19, 4.76]；FAR@5% 6.54% [6.20, 6.89]；Pd@5% 7.77% [7.06, 8.55]
%% evidence: g4_contam.levels[0.000].far01.ci95; g4_contam.levels[0.001].far01.ci95; g4_contam.levels[0.010].far01.ci95; g4_contam.levels[0.000].far05.ci95; g4_contam.levels[0.010].far05.ci95; g4_contam.levels[0.010].pd05.ci95

---

## 5. `submission\response_letter.tex:220`（R4.19 答复段整体替换）

旧段：
> The sensitivity proposition applies to small relative bias and scale errors in the operating quantile, under the Gaussian central-region null tail; it does not bound detection probability under $\mathcal H_1$, and for non-Gaussian noise the fourth-cumulant terms must be accounted for before the relative budgets are read. In the contamination sweep (target SNR $-20$ dB; noise held at unit variance, tone scaled to the target SNR; dev and test nulls on the same unit-variance distribution; contaminated fractions $0$/$0.1\%$/$1\%$), in clean-reference $\sigma_0$ units the $1\%$ threshold drifts by about $0.067\,\sigma_0$ ($0.0665$/$0.0666$/$0.0669$) across the three levels; FAR@$1\%$ is $1.1\%$, FAR@$5\%$ $6.6\%$, Pd@$1\%$ $1.4\%$, Pd@$5\%$ $5.5\%$ (dev-quantile FAR $1.0\%$/$6.8\%$) throughout. The dev pool should nevertheless be screened for target leakage before calibration. One run scaled the noise to meet the target SNR and reported FAR $0.0$ / Pd $1.0$ with a $294\sigma_0$ threshold drift; that is a scale-mismatch artifact, and the scoring protocol now normalizes each frame by its second-moment power before the statistic is formed.

新段：
> The sensitivity proposition applies to small relative bias and scale errors in the operating quantile, under the Gaussian central-region null tail; it does not bound detection probability under $\mathcal H_1$, and for non-Gaussian noise the fourth-cumulant terms must be accounted for before the relative budgets are read. We re-ran the contamination sweep on the deployed operating point (alpha $0.45$, $16$ kHz, $400/160$ frames) with noise held at its reference second moment and the voice scaled by $g_s=10^{\mathrm{SNR}/20}\sqrt{P_n}$ at $-20$ dB; the shared null pool has $20{,}000$ frames and the H1 pool $5{,}004$ frames, with fixed replacement seeds for the $0$/$0.1\%$/$1\%$ levels. FAR@$1\%$ is $4.43\%$/$4.43\%$/$4.47\%$ (Wilson $95\%$ [4.15,4.72]/[4.15,4.72]/[4.19,4.76]), FAR@$5\%$ is $6.49\%$/$6.49\%$/$6.54\%$, Pd@$1\%$ stays at $5.20\%$ and Pd@$5\%$ at $7.77\%$ on the fixed H1 reference pool; the largest $1\%$ threshold drift is $0.005\,\sigma_0$ and the $5\%$ threshold drift $0.011\,\sigma_0$. The null standard deviation stays within $1.288\,\sigma_0$, with no multi-order scale blow-up and no saturated Pd readout. The dev pool should nevertheless be screened for target leakage before calibration. The earlier run that scaled the noise to meet the target SNR reported FAR $0.0$ / Pd $1.0$ and a $294\sigma_0$ drift; that was a scale-mismatch artifact and is not cited here.
%% evidence: g4_contam.levels[0.000].far01; g4_contam.levels[0.001].far01; g4_contam.levels[0.010].far01; g4_contam.levels[0.000].far05; g4_contam.levels[0.010].far05; g4_contam.levels[0.000].pd01; g4_contam.levels[0.010].pd05; g4_contam.levels[0.010].drift.drift01_sigma0; g4_contam.levels[0.010].drift.drift05_sigma0; g4_contam.scale_check

---

## 6. `submission\response_letter.tex:270`（R8.2 散文中的 0.067 σ₀ 引用替换）

旧：
> ... the recorded $1\%$ threshold drift of $0.067\,\sigma_0$ across the contamination sweep.

新：
> ... the recorded $1\%$ threshold drift stays within $0.005\,\sigma_0$ across the contamination sweep.
%% evidence: g4_contam.levels[0.010].drift.drift01_sigma0

---

## 7. `submission\response_letter.tex:468`（backfill 行替换）

旧：
> Same-PSD different-fourth-order-statistic comparison (own dev-pool thresholds); weak-target contamination sweep with noise at unit variance and tone scaled to target SNR; the withdrawn FAR $0.0$ / Pd $1.0$ run is a scale-mismatch artifact.

新：
> Same-PSD different-fourth-order-statistic comparison (own dev-pool thresholds); weak-target contamination sweep at $-20$ dB with noise held at its reference second moment and voice scaled by $10^{\mathrm{SNR}/20}\sqrt{P_n}$ (20,000 null frames, 5,004 H1 frames, fixed seeds); the withdrawn FAR $0.0$ / Pd $1.0$ / $294\sigma_0$ run is a scale-mismatch artifact and is superseded.
%% evidence: g4_contam.protocol; g4_contam.levels[0.010].n_null; g4_contam.levels[0.010].target.n_h1; g4_contam.superseded

---

## 8. 内部备忘（非正文，organizer 视需要同步）

`submission\response_letter_notes.md:70` 与 `:118` 记录的旧值（0.067、0.0665/0.0666/0.0669、1.1%/6.6%/1.4%/5.5%、1.0%/6.8%、294σ₀、Pd 1.0）与上表作废值一致；同步到新读数即可。该文件不进编译。

## 9. 0 命中核对

PATCH 落地后，live 文本（`sections/ SM/ appendix/ deliverables/ submission/ figures/ tools/ refs/ firmware/`，排除 `out/ scratch/ audit/ _pre_1228*/`）应不再出现：`294`、`0.0665`、`0.0666`、`0.0669`、`0.067 σ₀`、`1.1%`、`6.6%`、`1.4%`、`5.5%`、`6.8%`、`1.00053`、`0.99908`（G4 语境）。扫描脚本：`scripts\scan_old.py`。
