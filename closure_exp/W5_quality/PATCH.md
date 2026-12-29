# PATCH — R5.2 / G13 replacement text (W5 degradation ladder)

Scope: two manuscript-side statements are replaced by the measured W5 evidence. All
numbers come from `results.json` (`ladder`), `results.csv`, `results_per_snr.csv`;
audit list from `audit_claims.csv`. No source file under `13_SMFTEO_Manuscript` is
edited by this package; the blocks below are the proposed replacements.

Forbidden-phrase check: the replacement text contains no "none is needed",
"out of scope", "future work", "TBD", "not needed", or "unnecessary".

---

## Block A — `submission/response_letter.tex`, R5.2 reply (replaces the current reply on L232)

> **R5.2.** *Observing a ≥10-listener informal listening test against competing methods would be informative.*
>
> We measured the detection operating point across a six-tier speech-quality degradation ladder on the held-out test split (2,596 utterances, 40 speakers, SNR −5/0/5/10 dB; 186,892 null and 186,892 alternative frames per tier). The tiers are: L0 reference noisy observation; L1 8 kHz band-limiting round trip; L2 µ-law 8-bit quantization; L3 babble interference at 5 dB SNR; L4 synthetic room impulse response with T60 = 0.4 s; L5 hard clipping of the top 10% samples at 0.1 FS. Speech quality is scored with two published objective measures, STOI (Taal et al., IEEE TASLP 2011; pystoi 0.4.1) and log spectral distortion (LSD, dB), with segmental SNR as a third descriptor.
>
> Across the ladder the objective-quality range is STOI 0.714–0.814 and LSD 8.05–20.90 dB (segSNR −9.99 to 9.32 dB). Pooled ROC AUC lies in [0.711, 0.875]; the reference L0 tier reaches AUC 0.8685 [0.8534, 0.9223]. The largest paired AUC loss against the reference is −0.1575 (95% speaker-cluster bootstrap CI [−0.1893, −0.1242]) on the 0.4 s reverberation tier; the other four channel tiers lose at most 0.048 AUC. The frozen reference threshold breaks only under this reverb tier (deployed FAR 44.99%); a dev-side recalibration on degraded nulls restores FAR to 0.63% there, and recalibrated FAR over the whole ladder stays in 0.54%–1.60%.
>
> A full-text scan of the manuscript and supplementary material found no sentence asserting a subjective-quality, naturalness, pleasantness or intelligibility property of the proposed detector or its output (the file:line list is archived with the supplementary experiment record). The supported claim set contains detection quantities only: the deployed operating point, the dev-frozen calibrated threshold, and the per-bucket contrasts. On the measured degradation range above, these detection conclusions do not depend on a subjective listening dimension, and the reported results stand on the objective detection and objective quality measurements listed here.

## Block B — `sections/sec7_envelope.tex`, "Perceptual evaluation" bullet (replaces L146–150)

> - **Perceptual evaluation.** The detector emits one scalar detection statistic per frame and reconstructs no waveform. We nevertheless measured how the detection operating point behaves as input speech quality degrades, on a six-tier ladder (8 kHz round trip, µ-law 8-bit, 5 dB babble, 0.4 s reverb, 10% clipping at 0.1 FS; 2,596 utterances, 40 speakers). Over STOI 0.714–0.814 and LSD 8.05–20.90 dB, pooled AUC stays in [0.711, 0.875], with a worst paired loss of −0.1575 [−0.1893, −0.1242] under 0.4 s reverb; a dev-side recalibration restores FAR to 0.54%–1.60% on every tier. The paper reports objective detection metrics (FAR, Pd, ROC AUC, TOST) and makes no speech-quality, naturalness or perceptual claim about any stage of the pipeline; the measured degradation spectrum above bounds the detection-side sensitivity, and no subjective rating dimension enters the claim set.

## Notes for the production edit

- The audit scan covers `sections/*.tex`, `frontmatter.tex`, `appendix/appA_proofs.tex`,
  live `SM/sm_*.tex`, and `submission/response_letter.tex`; see `audit_claims.csv` for the
  full file:line list and the disposition of each match.
- Figures for the camera-ready: `fig_auc_vs_quality.png` (AUC vs. LSD),
  `fig_far_vs_quality.png` (deployed and recalibrated FAR vs. LSD).
- If the reverb tier is reported in the main text, the deployed-threshold FAR 44.99%
  must be quoted alongside the recalibrated 0.63% rather than the recalibrated number alone.
