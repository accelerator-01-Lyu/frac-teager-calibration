# Experiment Specification — SM-FTEO Detector (entry point for future model/data rounds)

> One-page protocol. This file does not run any experiment; it fixes the
> datasets, metrics, threshold rule, seeds, and success/stop-loss bars so a
> future round can evaluate the detection layer in `DETECTION_THEORY.md`
> without re-deriving the protocol. Main-line proof files are unchanged.

## 1. Stages

- **Stage 0 — synthetic (already specified in `DETECTION_THEORY.md` §6).**
  Stationary Gaussian colored noise, tone/AM-FM signal; sweep $\alpha$; report
  SNR / deflection / AUC argmaxes and gain over $\alpha=1$. Gate before Stage 1.
- **Stage 1 — real speech presence.** Speech-vs-noise detection on mixtures.
- **Stage 2 — whisper vs normal.** Frame/utterance classification on whispered
  and normal read speech.

## 2. Datasets

| Stage | Dataset | Task | $\mathcal H_1$ | $\mathcal H_0$ |
|---|---|---|---|---|
| 1 | MS-SNSD (or equivalent public speech-presence mixture set) | speech presence in noise | speech-active frame/utterance | noise-only frame/utterance |
| 2 | wTIMIT (whispered TIMIT) paired with normal TIMIT reads | whisper vs normal | whispered utterance | normal-voiced utterance |

- Fixed train/validation/test splits by speaker (no speaker leakage across
  splits); document utterance counts per split in the experiment report.
- Noise-only segments for bias $B(\alpha)$ and $\sigma_0$ estimation come from
  the training split only; test statistics never calibrate on test labels.
- Report results per SNR bucket (e.g. $-5,0,5,10,15$ dB where the dataset
  allows) and per noise type; do not report only the pooled average.

## 3. Front-end and statistic

- Frame: fixed window length $T_w$ and frame rate (report values); quasi-stationary
  assumption per `DETECTION_THEORY.md` §1.3.
- Operator: DFT-multiplier $D^\alpha=(i\omega)^\alpha$ (main-line Prop. 7);
  record $D^\alpha$ definition in every result table.
- Per-frame statistic $Z_\alpha=\Psi_\alpha(x)-\widehat B(\alpha)$; bias and
  null standard deviation estimated from noise-only training segments.
- Order sweep: $\alpha\in[0,1.5]$ on a fixed grid; report both the grid-selected
  $\hat\alpha^*$ and the main-line FOC prediction
  $\mathbb E_{p_\alpha}[\log|\omega|]=\log\omega_s$ where a target carrier is
  estimable.

## 4. Metrics

- **AUC** (rank discrimination, threshold-free).
- **EER** (equal-error operating point).
- **$P_{\mathrm D}$ at fixed FAR** $\beta=0.05$ and $\beta=0.01$.
- Report 95% confidence intervals (utterance-level bootstrap by speaker);
  paired comparisons against baselines on the same splits.

## 5. Threshold rule

- Threshold $\tau_\alpha=z_{1-\beta}\widehat\sigma_0(\alpha)$ on validation
  negatives (Gaussian form, `DETECTION_THEORY.md` §3.1); also report the
  nonparametric validation-quantile threshold as a robustness check.
- No truncation $\max(Z,0)$ in the primary detector; if used as a post-filter,
  report its positive bias $\delta=\mathbb E[Z^-]$ separately (main-line
  Prop. 6(b)).

## 6. Baselines

1. Classical TEO, $\alpha=1$ (primary comparison).
2. Plain frame energy / squared-energy operator.
3. Whitened matched-filter / GLRT on the known estimated carrier (DT6 reference
   detector).
4. For Stage 2: standard TEO cepstral features (TECC-family) as the occupied
   prior-art baseline (`NOVELTY_AUDIT.md` Axis 3).

## 7. Seeds and reproducibility

- Synthetic Stage 0: master seed `20261120` (same as the main-line audit);
  realization count and window settings recorded in the result JSON.
- Real-data splits and any learned preprocessing: separate fixed seed
  `20261121`; split file and random generator state committed with results.
- All scripts write result JSON alongside outputs; no number reported from an
  interactive run.

## 8. Success bar and stop-loss

**Success (fractional detector adopted over TEO):**

- AUC and $P_{\mathrm D}@\mathrm{FAR}\,0.05$ exceed the $\alpha=1$ TEO baseline
  on Stage 1 at the majority of SNR buckets, with paired 95% CI excluding zero
  gain; EER does not worsen.
- The selected $\hat\alpha^*$ is stable across noise types and splits (not a
  single-grid spike); bias-corrected $Z$ stays unbiased on held-out noise-only
  segments within the reported tolerance.
- Stage 2 improvement over the TEO cepstral baseline is reported per condition;
  the whisper task remains an application case study, not a novelty claim.

**Stop-loss (report negative, do not tune past it):**

- No reproducible gain over $\alpha=1$ after speaker-level cross-validation; or
- gain appears in one noise type/SNR bucket only and reverses elsewhere; or
- threshold calibration fails under matched/mismatched noise (FAR drifts outside
  the target band); or
- the GLRT/matched baseline dominates the Teager detector by a wide margin,
  indicating the quadratic form is the limiting factor rather than the order.

## 9. Boundaries carried from the theory

- Results apply to stationary, zero-mean, independent noise and narrowband
  AM-FM signals; non-stationary and impulsive noise, overlapping-band medium-SNR
  records, and short windows are listed failure modes in
  `DETECTION_THEORY.md` §5 and `COUNTEREXAMPLES.md`.
- Non-Gaussian fourth-cumulant corrections (C2) and the deflection-optimizer
  concavity (DT4) remain open; do not claim detection optimality that the
  theory does not yet support.
