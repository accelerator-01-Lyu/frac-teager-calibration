# W2 · PATCH（给 organizer 背诵用的精确替换句与表行）

所有数字来自 `results.json`；每条后标 `%% evidence:` 路径。正文/答复信一律不直接改 tex，由 organizer 落稿。

## 1. Table 10 替换行（`tab:ablation`，pooled，n=471,550，40 speakers / 14 noise classes / 5 SNR）

```latex
\begin{tabularx}{\linewidth}{@{}l X ccccc cc@{}}
\toprule
Config & Step held fixed / removed & AUC [95\% CI] & EER & Pd@1\% & Pd@5\% & $d'$ & dev-FAR@1\% & $n$ \\
\midrule
C1 & Order fixed at $\alpha=1$ (classical TEO); no bias correction &
0.8396 [0.8175, 0.8886] & 0.2331 & 0.0209 & 0.1652 & 0.0917 & 1.17\% & 471{,}550 \\
C2 & Adaptive $\alpha=0.45$, raw $\Psi_\alpha$ (no bias subtraction) &
0.8897 [0.8680, 0.9261] & 0.1810 & 0.0313 & 0.2750 & 0.2486 & 1.23\% & 471{,}550 \\
C3 & Adaptive, $Z=\Psi_\alpha-\widehat B$ (no $\widehat\sigma_0$ scaling) &
0.8897$^{\dagger}$ & 0.1810$^{\dagger}$ & 0.0313$^{\dagger}$ & 0.2750$^{\dagger}$ & 0.2486$^{\dagger}$ & 1.23\% & 471{,}550 \\
C4 & Adaptive, $Z/\widehat\sigma_0$ z-score (no dev-frozen threshold) &
0.8897$^{\dagger}$ & 0.1810$^{\dagger}$ & 0.0313$^{\dagger}$ & 0.2750$^{\dagger}$ & 0.2486$^{\dagger}$ & 1.23\% & 471{,}550 \\
C5 & Full deployment: order + bias + dev-null Gaussian threshold &
0.8897 [0.8680, 0.9261] & 0.1810 & 0.0313 & 0.2750 & 0.2486 & 1.23\% & 471{,}550 \\
\bottomrule
\end{tabularx}
```

表注（替换 `tab:ablation` caption 末段）：

> $^{\dagger}$ C3 and C4 are rank-equivalent to C2/C5: subtracting $\widehat B>0$ and dividing by $\widehat\sigma_0>0$ are a constant shift and a positive scale, so frame order, AUC, EER, Pd at fixed FAR and $d'$ are invariant; the columns are repeated for the audit chain, and the two arms separate only at the threshold layer (uncalibrated zero-threshold FAR 8.02\% for C3/C4 against 1.23\% for the calibrated C5). The deployed order gain C5−C1 is AUC $+0.0438$ $[0.0291, 0.0620]$ (speaker-cluster bootstrap, 1000 resamples). %% evidence: results.json#ablation.paired_auc_contrasts.C5_minus_C1

## 2. 逐 SNR 附录行（SM 用；AUC / dev-FAR，完整 8 指标见 results.csv）

| SNR | C1 AUC / FAR | C2 AUC / FAR | C3–C5 AUC / FAR |
| --- | --- | --- | --- |
| −5 dB | 0.7154 / 4.29% | 0.7561 / 4.72% | 0.7561 / 4.72% |
| 0 dB | 0.7926 / 1.27% | 0.8561 / 1.19% | 0.8561 / 1.19% |
| 5 dB | 0.8643 / 0.22% | 0.9321 / 0.22% | 0.9321 / 0.22% |
| 10 dB | 0.9218 / 0.04% | 0.9748 / 0.02% | 0.9748 / 0.02% |
| 15 dB | 0.9612 / 0.00% | 0.9925 / 0.00% | 0.9925 / 0.00% |

%% evidence: results.json#ablation.rows (snr_db ∈ {-5,0,5,10,15})

## 3. R4.18 答复信替换段（替换 `response_letter.tex` L210 整段）

> **C18.** The five-config ablation was re-run on one shared test frame pool (2,620 utterances, 40 speakers, 14 noise classes, five SNR buckets; 471,550 frames, H1 = H0 = 235,775), with every configuration scored on the same frames and the dev-frozen Gaussian threshold recalibrated only on the 510 dev-null segments. Fixing the order at $\alpha=1$ (C1) reaches pooled AUC 0.8396 [0.8175, 0.8886] and dev-FAR 1.17\%; the adaptive $\alpha=0.45$ arms (C2–C5) reach AUC 0.8897 [0.8680, 0.9261] and dev-FAR 1.23\%, a paired speaker-cluster bootstrap gain of $+0.0438$ $[0.0291, 0.0620]$ over C1. Bias subtraction and $\widehat\sigma_0$ scaling are a constant shift and a positive scale of the same $\Psi_\alpha$, so they preserve frame order exactly: pairwise Spearman $\rho=1.0000$, Kendall $\tau\approx1.0000$, $\Delta$AUC $=0$ on all adaptive pairs, and the bootstrap interval is $[0,0]$. Their effect appears at the threshold layer: the uncalibrated zero-threshold FAR is 97.97\% for raw $\Psi_\alpha$ (C2), 8.02\% after bias subtraction/standardization (C3/C4), and 1.23\% under the deployed dev-null Gaussian rule (C5). C3 and C4 are decision-equivalent under the zero threshold and are reported as one rank-equivalent group in the main table; the five rows are retained in the Supplementary audit chain. %% evidence: results.json#ablation.rows, results.json#ablation.pairwise_discriminability

## 4. R1.7 答复信替换段（替换 `response_letter.tex` L90 中"dividing by B(α) does not change within-cell ordering"一句的量化支撑）

> The diagnostic role of the relative statistic $R_\alpha=Z_\alpha/\widehat B$ was verified on the real test pool (13,100 cells, 4,243,585 H1–H0 frame pairs): division by $\widehat B>0$ reorders 0 pairs (0.0000\%) in 0 cells; the per-cell AUC difference has mean 0 and maximum absolute value 0; pooled Spearman $\rho(Z,R)=1.0000$ and Kendall $\tau=1.0000$; pooled AUC, EER, Pd@1\%, Pd@5\% and dev-FAR are bit-identical between $Z$ and $R$ (AUC 0.8897, dev-FAR 1.23\% [1.19, 1.27]\%), and the paired speaker-cluster bootstrap $\Delta$AUC and $\Delta$Pd@1\% are both 0.0 $[0,0]$. Because $R_\alpha$ is a positive constant rescaling of $Z_\alpha$, it changes neither within-cell nor cross-cell order; it is retained as a diagnostic only, and the primary decision statistic remains the untruncated corrected $Z_\alpha$. %% evidence: results.json#bias_norm.rank_check, results.json#bias_norm.paired_delta

## 5. 落点核对

- Table 10 / Sec. 6.3 散文：§1 表行 + §3 答复段。
- R1.7：§4 答复段；Sec. 4.5 Eq. (15)–(16) 不动。
- 旧 `not computable` dev-FAR 列：全部作废，以 §1 表内 dev-FAR 为准。
