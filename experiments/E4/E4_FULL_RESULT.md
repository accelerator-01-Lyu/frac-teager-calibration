# E4 v2 full run — 2,620-utterance speech-presence benchmark

Run: `run_v2_20261121_123205`
Checkpoint: `records_checkpoint.csv` (493,050 frames; 13,100 utterance/SNR cells)
Postprocess: `postprocess_e4_full.py` -> `e4_full_pooled_auc.csv`,
`e4_full_summary.csv`

## Scale

- 2,620 test-clean LibriSpeech utterances, 40 speakers (speaker-disjoint from
  the 40 dev-clean calibration speakers; intersection asserted 0).
- 14 canonical noise classes, one class per utterance, balanced by sorted index.
- 5 SNR buckets (-5, 0, 5, 10, 15 dB); 13,100 utterance/SNR cells.
- Frame: 25 ms / 10 ms, 16 kHz; 493,050 labelled frames.
- Order, bias, null scale and threshold are dev-only; test is never used for
  calibration.

## Pooled results (full checkpoint; point AUC, no cap)

| SNR | d* AUC | d* EER | TEO AUC | d* - TEO | best baseline | best AUC | d* - best |
|---:|---:|---:|---:|---:|---|---:|---:|
| -5 | 0.7468 | 0.3169 | 0.7187 | +0.0281 | fixed alpha=0.5 | 0.7567 | -0.0099 |
| 0 | 0.8686 | 0.2092 | 0.7962 | +0.0724 | raw Psi_d | 0.8686 | 0.0000 |
| 5 | 0.9501 | 0.1147 | 0.8658 | +0.0843 | raw Psi_d | 0.9501 | 0.0000 |
| 10 | 0.9857 | 0.0523 | 0.9244 | +0.0613 | energy | 0.9886 | -0.0029 |
| 15 | 0.9961 | 0.0214 | 0.9625 | +0.0336 | energy | 0.9982 | -0.0022 |

Paired utterance-cluster 95% CIs for d* - TEO (from
`summary.json`, 1,000 bootstrap draws):

| SNR | point | 95% CI |
|---:|---:|---|
| -5 | +0.0281 | [0.0111, 0.0622] |
| 0 | +0.0724 | [0.0478, 0.0878] |
| 5 | +0.0843 | [0.0575, 0.0944] |
| 10 | +0.0613 | [0.0438, 0.0730] |
| 15 | +0.0336 | [0.0239, 0.0450] |

Against the strongest non-fractional baseline in each bucket, the paired CI
always includes zero (best-baseline CI low: -0.0258 at -5 dB, 0 at 0/5 dB,
-0.0094 at 10 dB, -0.0010 at 15 dB).

## Verdict

- **Scale criterion: met.** 2,620 utterances, 40 speakers, 14 noise classes,
  5 SNRs, 13,100 cells.
- **Pre-registered superiority line: not met.** No +0.02 AUC gain and no 10%
  EER relative drop against the strongest non-fractional baseline; the
  differences are within the 0.01 tie margin.
- **Disposition: bounded tie, not confirmatory superiority.** The result is a
  real-data tie against the best baseline and a consistent win over the
  classical TEO operator (+0.028 to +0.084 AUC) at all five SNRs.

## Note on the existing `summary.json`

`summary.json` was written before the pooled table and reports
`dstar_vs_best_baseline` AUC values from the capped bootstrap point
(800 frames), not the full 493,050-frame point AUC. The full pooled values are
in `e4_full_summary.csv`; the paired differences coincide with the paired
points in `summary.json`. This file is the authoritative full-scale record.
