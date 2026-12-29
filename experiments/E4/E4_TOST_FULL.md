# E4 full-scale TOST equivalence analysis

Run: `run_v2_20261121_123205`, checkpoint `records_checkpoint.csv`.
Frames: 493,050; utterance/SNR cells: 13,100; utterances: 2,620; speakers: 40;
SNR buckets: -5, 0, 5, 10, 15 dB.

## Method

- Cell-level AUC (Mann-Whitney rank statistic) is computed for each of the five
  detectors on every (utt_id, speaker, snr_db) cell.
- Cluster bootstrap: resampling unit is the utterance (all frames of one
  utterance stay together); 2,000 resamples; random seed 20261122; percentile
  confidence intervals.
- TOST equivalence, margin 0.01: equivalent iff the 90% bootstrap CI of the
  paired difference (D* minus baseline) is contained in (-0.01, 0.01). The 90%
  CI is the standard TOST confidence level (two one-sided tests at alpha=0.05);
  the 95% CI is reported alongside for reference.
- Oracle baseline rule (ex-post, fixed before looking at D*): in each bucket,
  pick the candidate with the highest mean cell AUC among fixed alpha=0.5,
  raw Psi_d, and energy. This portfolio selects per bucket using test labels;
  it is an oracle comparison, not a deployable method.
- Point estimates are means over all 13,100 cells; the cell-level mean and the
  utterance-level aggregated mean agree to machine precision (asserted in the
  script). A 200-cell brute-force rankdata cross-check matches the vectorized
  AUC to 0.0 max absolute error.

## Main result: D* vs oracle baseline portfolio

Paired difference = D* AUC minus oracle baseline AUC (cell-level mean).

| SNR (dB) | Oracle baseline | D* mean AUC | Oracle mean AUC | Point delta | 95% CI | 90% CI | TOST equiv. (margin 0.01) |
|---:|---|---:|---:|---:|---|---|---|
| -5 | fixed alpha=0.5 | 0.8226 | 0.8429 | -0.0203 | [-0.0233, -0.0173] | [-0.0229, -0.0177] | No: 90% CI outside (-0.01, 0.01) |
| 0 | raw Psi_d | 0.9217 | 0.9217 | 0.0000 | [0.0000, 0.0000] | [0.0000, 0.0000] | Yes (degenerate: raw Psi_d cell ranking coincides with D*) |
| 5 | energy | 0.9737 | 0.9798 | -0.0061 | [-0.0073, -0.0051] | [-0.0071, -0.0053] | Yes: 90% CI inside (-0.01, 0.01) |
| 10 | energy | 0.9926 | 0.9965 | -0.0038 | [-0.0044, -0.0033] | [-0.0043, -0.0034] | Yes: 90% CI inside (-0.01, 0.01) |
| 15 | energy | 0.9977 | 0.9996 | -0.0019 | [-0.0023, -0.0016] | [-0.0023, -0.0016] | Yes: 90% CI inside (-0.01, 0.01) |

Oracle selection per bucket: -5 dB fixed alpha=0.5; 0 dB raw Psi_d; 5, 10, and
15 dB energy.

## Auxiliary: D* vs fixed alpha=0.5

| SNR (dB) | Point delta | 95% CI |
|---:|---:|---|
| -5 | -0.0203 | [-0.0233, -0.0173] |
| 0 | +0.0112 | [0.0091, 0.0132] |
| 5 | +0.0172 | [0.0157, 0.0188] |
| 10 | +0.0098 | [0.0088, 0.0108] |
| 15 | +0.0028 | [0.0023, 0.0034] |

The analytic order earns its margin over the fixed mid order at 0-15 dB; at
-5 dB the fixed 0.5 prior leads.

## Auxiliary: D* vs classical TEO, alpha=1

| SNR (dB) | Point delta | 95% CI |
|---:|---:|---|
| -5 | +0.0144 | [0.0099, 0.0189] |
| 0 | +0.0557 | [0.0519, 0.0596] |
| 5 | +0.0588 | [0.0555, 0.0624] |
| 10 | +0.0407 | [0.0378, 0.0434] |
| 15 | +0.0216 | [0.0197, 0.0236] |

## Method mean cell AUC per bucket

| SNR (dB) | D* | TEO a=1 | raw Psi_d | fixed 0.5 | energy |
|---:|---:|---:|---:|---:|---:|
| -5 | 0.8226 | 0.8082 | 0.8226 | 0.8429 | 0.7968 |
| 0 | 0.9217 | 0.8660 | 0.9217 | 0.9105 | 0.9180 |
| 5 | 0.9737 | 0.9149 | 0.9737 | 0.9565 | 0.9798 |
| 10 | 0.9926 | 0.9519 | 0.9926 | 0.9828 | 0.9965 |
| 15 | 0.9977 | 0.9761 | 0.9977 | 0.9949 | 0.9996 |

## Notes

- At 0 dB the oracle candidate raw Psi_d ranks cells identically to D*, so the
  paired difference is exactly zero in every cell and the bootstrap interval
  collapses to a point; this is an identity, not a narrow interval.
- At -5 dB equivalence is not claimed: the 90% CI [-0.0229, -0.0177] lies
  below the -0.01 bound, and the point difference (-0.0203) is also outside the
  margin.
- At 5, 10, and 15 dB the point difference is slightly negative (D* marginally
  below energy), but the 90% CI stays inside (-0.01, 0.01), so TOST passes at
  the 0.01 margin.

## Speaker count adjudication

- Checkpoint CSV (`records_checkpoint.csv`): 40 unique speakers over 2,620
  utterances; every SNR bucket has 40 speakers; one speaker per utterance; the
  speaker id equals the LibriSpeech utterance prefix (fraction match 1.0).
- `inventory.json`: n_dev_speakers=40, n_test_speakers=40, speaker
  intersection=0. The 40 checkpoint speakers are a subset of the inventory test
  list and have zero overlap with the dev list.
- `summary.json` / `manifest.json` `data_counts.n_test_speakers=64` is a stale
  field: it matches neither the inventory split (40) nor the checkpoint (40).
  The evaluation data support 40 test speakers; the manuscript figure 40 is
  retained, and 64 is not used.

## Empirical FAR at the reused frozen threshold

E4 did not persist the operating threshold in the checkpoint. The threshold was
rebuilt from the frozen dev calibration: null scale sigma0=0.0660568, bias
B=0.0336249, selected order alpha*=0.20, and tau0.01 = z_{0.99} sigma0 =
2.3263 x 0.0660568 = 0.15367. False alarms are noise frames (label=0) with
score_d_star > tau, recomputed directly from the checkpoint.

| SNR (dB) | FA / noise frames | FAR | Wilson 95% CI |
|---:|---:|---:|---|
| -5 | 2,276 / 49,305 | 4.62% | [4.43%, 4.81%] |
| 0 | 400 / 49,305 | 0.81% | [0.74%, 0.89%] |
| 5 | 66 / 49,305 | 0.13% | [0.11%, 0.17%] |
| 10 | 5 / 49,305 | 0.010% | [0.004%, 0.024%] |
| 15 | 1 / 49,305 | 0.002% | [0.000%, 0.011%] |
| overall | 2,748 / 246,525 | 1.11% | [1.07%, 1.16%] |

A single global threshold reused across SNR drifts substantially: it over-fires
at low SNR and under-fires at high SNR. This is threshold/FAR drift; the AUC
match above is threshold-free and does not imply a matched operating point.
The overall 1.11% is close to the nominal 1% only in aggregate, not per bucket.
