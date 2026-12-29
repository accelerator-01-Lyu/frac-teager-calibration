# F-8 provenance note — E9 paired AUC bootstrap CI

Artifact: `e9_paired_ci.json` (recomputed 2026-11-22).

## Reconstructability: YES
Per-utterance scores are persisted in
`run_20261121_130744\real_utterances.csv`: 204 utterances, 39 speakers,
17 DEMAND environments, one H1 mean Z and one H0 mean Z per utterance for the
float64 gold path and fixed Q15/Q13/Q11/Q9. Recomputed pooled AUCs reproduce
REPORT.md section 3.2 exactly: float 0.6998, Q15 0.7008, Q13 0.7011,
Q11 0.7008, Q9 0.7064.

## Method
- Cluster unit: speaker (39 clusters); all utterances of a drawn speaker move
  together. Each utterance contributes one H1 and one H0 mean Z.
- Paired statistic: `AUC_fixed - AUC_float` on the same speaker resample.
- Bootstrap: 2,000 resamples, fixed seed 20261122, clusters drawn with
  replacement (cluster count kept equal to the observed 39).
- AUC: `common.metrics.auc_rank`, average-rank AUC with ties averaged.
- CIs: percentile bootstrap, 95% [2.5, 97.5] and 90% [5, 95].

## Recomputed paired delta (fixed - float)
| Width | point | 95% CI (recomputed) | 90% CI (recomputed) | archived 95% CI (REPORT 3.2) |
|---|---:|---|---|---|
| Q15 | +0.0011 | [-0.0002, +0.0029] | [-0.0001, +0.0025] | [-0.0001, +0.0029] |
| Q13 | +0.0013 | [+0.0001, +0.0033] | [+0.0003, +0.0029] | [+0.0001, +0.0033] |
| Q11 | +0.0010 | [-0.0002, +0.0030] | [-0.0000, +0.0026] | [-0.0003, +0.0030] |
| Q9  | +0.0066 | [+0.0022, +0.0123] | [+0.0028, +0.0114] | [+0.0020, +0.0119] |

Archived CIs came from a 1,000-rep speaker bootstrap with seed 20261121
(`scratch\final_stats.py`); small percentile differences are bootstrap
sampling variability, not a changed point estimate.

## Scope and boundary
- Recomputable scope: utterance-level mean Z scores, speaker-cluster paired
  AUC delta for float vs each fixed width.
- NOT reconstructable: frame-level scores and frame-cluster resampling are not
  persisted; the archived AUCs are utterance-level pooled. Per-SNR Q15 deltas
  in REPORT 3.3 are point estimates only (no archived CI).
- Conclusion unchanged: Q15/Q13/Q11 paired deltas sit inside the +/-0.01
  margin; Q9 point +0.0066 is inside 0.01 but both archived and recomputed
  95% upper bounds exceed 0.01, so Q9 remains a non-recommended width.
