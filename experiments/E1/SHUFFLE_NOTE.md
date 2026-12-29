# F-9 note — E1 shuffle-label control (legacy value retained; NOT rerun in v2)

## Decision: retain legacy shuffle AUC 0.526; no v2 shuffle arm was run.

## Why the v2 harness cannot produce a shuffle number
- `run_e1_v2.py` fixes `METHODS = ("alpha_SNR*", "alpha_D_foc",
  "alpha_D_cv", "TEO_a1")`; there is no shuffle / permuted-label control arm
  and no CLI switch for one. The only CLI argument is `--mode {smoke,full}`.
- The v2 runner writes only per-cell AUC aggregates to `results.csv`;
  per-utterance scores and labels are not persisted, so a post-hoc label
  permutation cannot be reconstructed from the v2 archive.
- Adding a shuffle arm would require modifying the v2 harness and
  regenerating realizations (the legacy control lives in `run_e1.py`
  `negative_controls`, lines 374-399: reuse a D* cell, permute its labels with
  `rng.permutation`, score with `metrics.auc_rank`). The v2 full run took
  620.5 s; this is not a config switch, so per the audit criterion the legacy
  value is retained rather than approximated.

## Provenance of the retained 0.526
- Run: `run_full_20261121_040555` (legacy v1 protocol).
- File: `run_full_20261121_040555\results.csv`,
  `control_tag == negative_control`, `detector == control_shuffle_labels`,
  seed 0, SNR -5 dB. Four realizations:

  | noise_kind | shuffle AUC |
  |---|---:|
  | white | 0.4867 |
  | butterworth | 0.5056 |
  | pink | 0.4833 |
  | two_band | 0.5258 |

- `run_full_20261121_040555\summary.json`,
  `negative_controls_auc.control_shuffle_labels = 0.5258333`; this scalar is
  the two_band realization, not a four-cell pooled mean (mean of the four is
  approx 0.4999). REPORT.md rounds it to 0.526.
- The random-alpha control (legacy 0.677 pooled: 0.6986 / 0.6569 / 0.6175 /
  0.6769) was likewise not rerun in v2; see legacy REPORT section 6 for its
  residual-energy interpretation.

## Impact on v2 conclusions
- The shuffle label is a leakage diagnostic, not a contrast baseline; no v2
  main contrast (`cv_minus_TEO`, `cv_minus_SNR`, `foc_minus_*`,
  `snr_minus_TEO`) uses the shuffle arm.
- Legacy shuffle AUCs cluster near 0.5 (0.4833-0.5258), consistent with no
  label leakage. The v2 run reused the same generators, split, and threshold
  rule; the in-process regression check reports max AUC abs diff 0.0 against
  the old path. This carries the leakage rationale over qualitatively, but
  the 0.526 number must NOT be quoted as a v2-protocol measurement: no v2
  shuffle realization was produced, and no v2 shuffle CI exists.
