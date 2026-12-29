# E4 STATUS — MS-SNSD speech presence detection

**Current state: `done (partial)` — time-boxed full run completed; exploratory-negative.**

- Last updated: 2026-11-21 07:30 (UTC+8)
- Run: `run_full_20261121_065830` (10 seeds, 60 held-out utterances, 5 SNR, 9 noise cats, 72,000 frames)
- Pilot: `run_pilot_20261121_063847` (30 utterances, seeds 0–2, exploratory loss)
- Verdict: `exploratory verdict: tie`; tag **`exploratory-negative`** (EER relative drop ≥10% in 0/5 buckets). Seven-step audit: `NEGATIVE_AFTER_AUDIT.md`.

## Gate note — E4 is EXPLORATORY (parent directive 2026-11-21)

E0 full 20-seed run (`run_20261121_035618`): frame-level official gate FAIL
0/8 cells; instantaneous pure-tone口径 3/4 cells ≤0.05. Root cause: frame
aggregation reduces effective sample count at high α, shifting the frame-level
AUC peak left; AM-FM carrier drift exceeds the constant-carrier FOC range.
Independent MWU AUC diff 0.00, shuffle 0.500, variance calibration white
0.052 / butter 0.086 / pink 0.027 pass, two_band 0.117 fail.

**Consequence:** E4 is downgraded to an **exploratory benchmark, not
confirmatory evidence** for the DT3 frame-level detection gain. The original
"pilot fail → kill" hard gate is not executed; the success line is still judged
and reported as an `exploratory verdict: win/tie/loss`. Other disciplines
unchanged: dev-only thresholds, speaker-independent train-side split, 10 fixed
seeds, per_seed.csv, seven-step audit, CONTRACT-COMPLIANCE line. The EER line
fails, so `NEGATIVE_AFTER_AUDIT.md` was written and REPORT tagged
`exploratory-negative`.

## Data verified (scratch/e4_inventory.json, read-only scan)

| split | n wav | unique stem | dur (h) | speakers / noise cats |
|---|---:|---:|---:|---|
| clean_train | 23,075 | 23,075 | 19.0309 | 58 speakers (p###) |
| clean_test | 1,100 | 1,100 | 3.6399 | speaker labels unavailable (clnsp\<idx\>) |
| noise_train | 128 | 128 | 3.2905 | 14 paper categories + residual env |
| noise_test | 51 | 51 | 0.6588 | 9 categories |

- clean train/test stem intersection: **0** ✓.
- noise train/test share 42 stem names but **0 identical SHA-256** ✓.
- All 16 kHz mono PCM16, 0 header errors.
- Split: 12 dev speakers / 46 train speakers (RNG 20261121, 20% dev);
  clean_test held out. Test split is **utterance-level** (speaker labels
  unavailable), recorded as a limitation in REPORT.
- noise-only calibration segments come from noise_train only; noise_test is test-only.

## Frozen protocol

- fs 16 kHz; frame 25 ms / hop 10 ms; FFT 512–1024; edge_frac 0.20.
- α grid [0, 1.5] step 0.01 (`core.alpha_grid`); α_D* / α_SNR* selected on dev
  moment + dev carrier; B̂ / σ0 / threshold from dev noise-only; test never calibrated.
- SNR {-5, 0, 5, 10, 15} dB; 10 fixed mixing seeds 0–9 (no seed swaps).
- Metrics: AUC (exact rank), EER, P_D@FAR 1%/5%, d′; utterance-cluster bootstrap
  1000 resamples; paired bootstrap + Holm per SNR bucket.
- Baselines: energy, TEO α=1, α_SNR*, α_D*, GLRT matched filter (reference),
  HF energy, spectral flux; WebRTC/Silero probed, unavailable recorded as such.

## Time-box note

- First full attempt (`run_full_20261121_064819`) was terminated mid-scoring
  before the records cache was written; no partial artifacts were reused.
- Completed full run scored 60 of the planned 200 utterances (remaining 140
  planned, and 1,040 of 1,100 clean_test, **not-run (time-boxed)**, not
  estimated). All 5 SNR × 9 noise cells inside the scored subset are complete.

## Success line (contract §9 E4 / task spec)

- α_D* AUC gain over α=1 TEO ≥ 0.02; EER relative drop ≥ 10%; paired CI not
  crossing 0, in most SNR buckets; EER not worse.
- Full run outcome: AUC gain ≥0.02 in 4/5; EER drop ≥10% in 0/5; CI vs TEO
  clean in 3/5 → `tie` on harness verdict, `exploratory-negative` on EER line.

## Artifacts

- `REPORT.md`, `NEGATIVE_AFTER_AUDIT.md`, `ITERATION_LOG.md`,
  `run_full_20261121_065830/` (results, per_seed, pooled, paired, holm,
  stratified CSVs, figures, manifest, summary), `run_pilot_20261121_063847/`.

---

## v2 rerun (speaker-independent frame-level benchmark, protocol v2)

**Current state: `done` — v2 full run finished; verdict `EXPLORATORY` (Scope B
coverage met, success line not met). v1 results above preserved unchanged.**

- Last updated: 2026-11-21 16:58 (UTC+8)
- Harness: `run_e4_v2.py`; spec: `CONSTRUCTED_VAD_BENCHMARK.md`;
  old run `run_full_20261121_065830` kept untouched (`supersedes` only in manifest).
- Split: LibriSpeech dev-clean 40 spk (calibration) / test-clean 40 spk
  (evaluation), speaker intersection script-proven 0.
- Coverage target: test ≥2,000 utt / 40 spk / 14 noise classes;
  SNR full 5 {-5,0,10,5,15}, fallback 3 {-5,0,10} if time-boxed;
  utterance/speaker counts never reduced.
- Pre-registered success line (OR): vs best baseline AUC gain ≥0.02 **OR**
  EER rel drop ≥10%, paired 95% CI excludes 0, Holm ≥1 contrast p<0.05.
- Pilot evidence preserved: `run_v2_20261121_120124` (200 utt, 4 spk, 3 SNR,
  exploratory tie; controls ≈0.50, independent AUC recompute diff 0.0).
- 30-min progress checkpoints recorded below at each polling interval.

### Progress log (v2 full)

- 12:32 — run `run_v2_20261121_123205` started; calibration D*=0.20,
  SNR*=0.01, f0=120 Hz, cv_corr=1.50; batch-FFT scoring.
- 12:58 — first pass switched to speaker-interleaved round-robin traversal
  (time-box prefix must cover all 40 test spk); 307 utt / 73,680 frames
  checkpoint preserved and resumed into the same run dir; noise class/seed
  bound to fixed original sorted index so resumed records stay consistent.
- 13:55 — resume7 restarted after two perf fixes: (a) noise seek-read only the
  target segment via soundfile start/stop (avoids decoding full 300 s DEMAND);
  (b) checkpoint CSV now rewritten every 10 utterances instead of every
  utterance (the per-utt full-table rewrite was the main wall-clock sink);
  frame caps 18/18. Rate after fixes ≈0.32–0.38 s/mix; 2,300 mix-cells /
  175,580 frames at 14.5 min. Older cached rows kept; mixed frame caps noted in
  run notes.
- 14:42 — 7,300 mix-cells / 355,530 frames at 76 min; rate drifting
  0.47→0.63 s/mix under shared CPU quota. Scoring deadline 100 min; aggregation
  + bootstrap follows. Unique utt/spk/noise/SNR coverage to be read from
  summary.json after收口; any shortfall logged as not-run, not estimated.
- 16:15 — scoring收口: 493,050 frames, 2,620 clusters; aggregation/bootstrap
  hit a >1.5 GiB pairwise outer-matrix MemoryError on the pooled 41k-frame cell,
  fixed by capping the independent pairwise recompute to 400/class; resume8
  re-aggregated from checkpoint (no rescoring loss).
- 16:57 — aggregation done. Final coverage: 2,620 utt / 80 spk (dev 40, test 40,
  intersection 0) / 14 noise / 5 SNR, `not_run=[]`, `deadline_hit=false`.
  Verdict **EXPLORATORY**: AUC +0.02 vs best baseline 0/5; EER rel drop ≥10% 0/5;
  best-baseline paired CI crosses 0; Holm ≥1 significant but only vs weak baselines
  (d* loses to fixed_05 @−5 dB, to energy @10/15 dB). Controls 0.4996/0.5006/0.5005;
  independent recompute abs_diff 0.0142 (capped subset). Scope A maintained,
  Scope B not promoted; no further iteration per directive.
- 17:52–17:54 — 收口后派生件（**非本代理进程生成，仅登记不认领**）：
  审计时 4 件在盘 — `postprocess_e4_full.py`、`E4_FULL_RESULT.md`（E4 根目录），
  `e4_full_pooled_auc.csv`、`e4_full_summary.csv`（run_v2_20261121_123205/）。
  用途：从全量 checkpoint 独立复算逐 SNR × 检测器点估计 AUC/EER。
  留存状态：四件均在盘、无删除发生（此前 `.py`/`.md` 报 MISSING 系在 run 目录
  误找路径；该两件位于 E4 根目录）；非本代理生成，本代理仅登记不认领，不删不建。
  **核验结论：核心 v2 产物未被改写**；派生件 CSV 的 Δbest 与 `paired_diffs.csv`
  逐位一致，0/5 成功线结论不变。
