# E4 TOST / utterance-cluster bootstrap — final report

Status: all 5 SNR buckets FULL. No pending buckets.
Run: seed 20261122, n_boot=2000, cluster unit = utt_id, TOST margin 0.01.
Source CSV: D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E4\run_v2_20261121_123205\records_checkpoint.csv
(493,050 frames, 13,100 cells, 2,620 utterances, 40 speakers; labels balanced 246,525 / 246,525.)

## 1. Artifact status

| Artifact | Path | Size | Status |
|---|---|---:|---|
| Cell AUC CSV | D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E4\e4_cell_auc_full.csv | 1,170,470 bytes, 13,101 lines (header + 13,100 cells) | written |
| TOST JSON | D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E4\e4_tost_full.json | 9,100 bytes | written |
| v2 script | D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E4\compute_tost_v2.py | 8,944 bytes | written |
| Narrative md | D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E4\E4_TOST_FULL.md | 5,837 bytes | written |

The originally referenced D:\SCI_Agent_Workspace\13_SMFTEO_Proof\ tree does not
exist on disk; all E4 products live under the 12_SMFTEO_Proof tree above. A copy
of this report is also placed under the 13 tree and under scratch\agents\e4 as
the downstream marker.

## 2. Per-bucket oracle comparison (D* minus per-bucket strongest fixed baseline)

Oracle rule: ex-post argmax mean cell AUC among {fixed alpha=0.5, raw Psi_d,
energy}; oracle portfolio uses test labels and is NOT a deployable method.

| SNR (dB) | Oracle baseline | D* AUC | Oracle AUC | Point delta | 95% CI | 90% CI | TOST @0.01 |
|---:|---|---:|---:|---:|---|---|---|
| -5 | fixed_05 | 0.8226 | 0.8429 | -0.02030 | [-0.02331, -0.01732] | [-0.02287, -0.01772] | FAIL (90% CI below -0.01; point delta outside margin) |
| 0 | raw_psi_d | 0.9217 | 0.9217 | 0.00000 | [0.00000, 0.00000] | [0.00000, 0.00000] | PASS (degenerate identity: raw Psi_d and D* share cell ranks) |
| 5 | energy | 0.9737 | 0.9798 | -0.00615 | [-0.00733, -0.00513] | [-0.00714, -0.00530] | PASS |
| 10 | energy | 0.9926 | 0.9965 | -0.00385 | [-0.00438, -0.00331] | [-0.00430, -0.00339] | PASS |
| 15 | energy | 0.9977 | 0.9996 | -0.00193 | [-0.00234, -0.00156] | [-0.00226, -0.00162] | PASS |

Pending buckets: none.

### 2.1 Auxiliary: D* minus fixed alpha=0.5 (point, 95% CI)

| SNR (dB) | Point | 95% CI |
|---:|---:|---|
| -5 | -0.02030 | [-0.02331, -0.01732] |
| 0 | +0.01120 | [0.00914, 0.01323] |
| 5 | +0.01716 | [0.01571, 0.01877] |
| 10 | +0.00981 | [0.00878, 0.01081] |
| 15 | +0.00281 | [0.00227, 0.00337] |

### 2.2 Auxiliary: D* minus classical TEO at alpha=1 (point, 95% CI)

| SNR (dB) | Point | 95% CI |
|---:|---:|---|
| -5 | +0.01443 | [0.00994, 0.01893] |
| 0 | +0.05565 | [0.05192, 0.05962] |
| 5 | +0.05876 | [0.05551, 0.06236] |
| 10 | +0.04070 | [0.03778, 0.04344] |
| 15 | +0.02160 | [0.01975, 0.02364] |

### 2.3 Mean cell AUC by method (SNR: -5 / 0 / 5 / 10 / 15 dB)

| Method | -5 | 0 | 5 | 10 | 15 |
|---|---:|---:|---:|---:|---:|
| D* (deflection) | 0.8226 | 0.9217 | 0.9737 | 0.9926 | 0.9977 |
| TEO, alpha=1 | 0.8082 | 0.8660 | 0.9149 | 0.9519 | 0.9761 |
| raw Psi_d | 0.8226 | 0.9217 | 0.9737 | 0.9926 | 0.9977 |
| fixed alpha=0.5 | 0.8429 | 0.9105 | 0.9565 | 0.9828 | 0.9949 |
| energy | 0.7968 | 0.9180 | 0.9798 | 0.9965 | 0.9996 |

## 3. Procedure, assertions, and timing

- The legacy compute_tost.py had a silent index-expansion hazard:
  d.set_index('utt_id').loc[pick] repeats rows when utt_id is not unique in the
  frame-level table. The v2 script aggregates to the cell table first, asserts
  uniqueness there, and resamples at utterance cluster level; frame-level
  duplicates (479,950 repeated frame rows within cells, 28-48 frames per cell)
  are expected and do not enter the bootstrap.
- Index assertions (from JSON meta.index_assertions): per bucket 2,620 cells,
  2,620 utterances, 0 duplicate utt/SNR pairs, 40 speakers; 0 utterances map to
  more than one speaker; every cell contains both positive and negative frames.
- AUC: cell-level Mann-Whitney rank formula, vectorized; a 200-cell random sample
  was cross-checked with scipy rankdata brute force; maximum absolute error 0.0.
- Consistency assertion: cell-level mean AUC equals utterance-level mean AUC in
  every bucket.
- Oracle baseline chosen by fixed post-hoc rule (not hard-coded): 5 dB oracle is
  energy (mean cell AUC 0.9798 > raw Psi_d 0.9737); this differs from the legacy
  script that hard-coded raw_psi_d.
- Timing (seconds): load 20.64, cell AUC 54.53, bootstrap 35.50, total 150.28.
- Seed fixed at 20261122; no seed selection.

## 4. Speaker count adjudication (40 vs 64)

- Checkpoint CSV: 40 unique speakers over 2,620 utterances; 40 speakers in every
  SNR bucket; one speaker per utterance; speaker id equals the LibriSpeech
  utterance prefix (fraction match 1.0).
- inventory.json: n_dev_speakers=40, n_test_speakers=40, speaker intersection 0.
  The 40 checkpoint speakers are a subset of the inventory test list and have
  zero overlap with the dev list.
- summary.json / manifest.json data_counts.n_test_speakers=64 (and
  n_speakers=80) are stale fields: they match neither the inventory split (40)
  nor the checkpoint (40). How 64 was produced cannot be reconstructed from the
  available artifacts.
- Ruling: the evaluation benchmark supports 40 test speakers. The manuscript
  figure 40 speakers is retained; 64 is not used anywhere. Count is verifiable
  from artifacts (CSV + inventory); "count not verifiable" does not apply.

## 5. Empirical FAR at the reused frozen threshold (drift, not a matched point)

E4 did not persist the operating threshold in the checkpoint. The threshold was
rebuilt from the frozen dev calibration: null scale sigma0=0.0660568, bias
B=0.0336249, selected order alpha*=0.20, tau0.01 = z_{0.99} * sigma0 =
2.3263 * 0.0660568 = 0.15367. False alarms are noise frames (label=0) with
score_d_star > tau, recomputed directly from the checkpoint (Wilson 95% CI).

| SNR (dB) | FA / noise frames | FAR | Wilson 95% CI |
|---:|---:|---:|---|
| -5 | 2,276 / 49,305 | 4.62% | [4.43%, 4.81%] |
| 0 | 400 / 49,305 | 0.81% | [0.74%, 0.89%] |
| 5 | 66 / 49,305 | 0.13% | [0.11%, 0.17%] |
| 10 | 5 / 49,305 | 0.010% | [0.004%, 0.024%] |
| 15 | 1 / 49,305 | 0.002% | [0.000%, 0.011%] |
| overall | 2,748 / 246,525 | 1.11% | [1.07%, 1.16%] |

Interpretation: a single global threshold reused across SNR drifts substantially
- it over-fires at low SNR and under-fires at high SNR. The aggregate 1.11% is
close to the nominal 1% only in aggregate, not per bucket; this must not be read
as "FAR stable at 1%". The AUC match is threshold-free and does not imply a
matched operating point. The E4 run persisted neither tau nor sigma0/B/alpha*;
the rebuild above is from the frozen Gaussian rule, not a saved E4 threshold.

## 6. Manuscript edit and compile check

- Only the sec:e4 subsection of
  D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\sections\sec6_experiments.tex was
  replaced; the new comparison table tab:e4compare lives inside that subsection.
  All other .tex files, sec:e6 numbers, headline table, abstract/intro/conclusion
  wording are untouched.
- Minimal standalone compile in scratch\agents\e4: test_e4.pdf, 2 pages,
  124,504 bytes. Log: no LaTeX Error, no undefined reference, no undefined
  control sequence / missing macro; one Overfull hbox of 0.16418 pt
  (negligible). The project-root main.tex was NOT compiled.
- Banned phrasings avoided: no "every/all CI contains zero"; no Supplementary
  Material pointer added; TOST equivalence follows the real per-bucket verdict
  (-5 dB fails; 0/5/10/15 dB pass; 0 dB is a degenerate identity).

## 7. Open / unresolved

- Origin of the stale 64-speaker field in summary.json / manifest.json could not
  be reconstructed from the artifacts; the benchmark count is nonetheless fixed
  at 40 by CSV + inventory evidence.
- Headline table row in sec6 and pooled AUC wording in sec1/abstract/sec8 remain
  outside this task's scope and were not revised.
