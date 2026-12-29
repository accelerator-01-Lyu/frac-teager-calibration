# SMFTEO — Code & Data Package (2026-12-29)

Accompanies the manuscript "Training-Free Fractional Teager Detection: Exact Noise
Statistics, Closed-Form Bias Correction, and Noise-Only Calibration"
(CSSP-D-26-03359, revision 2). All experiment code, result tables, the shipped
firmware sources, and the derived frame/score data behind every number in the
manuscript and the response letter are included here. Raw audio corpora are
packaged separately (see "Raw audio" below).

## Layout

- `experiments/` — E0–E9 experiment packages (code + results) under
  `D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments`, with the locked shared
  core in `experiments/common/` (smfteo_core.py, synth.py, metrics.py, baselines.py,
  io_utils.py). Every experiment dir carries its `manifest.json`, `REPORT.md` /
  `STATUS.md`, per-seed CSVs and run archives; nothing was re-run for packaging.
- `proof_root/` — protocol documents (EXPERIMENT_CONTRACT/DESIGN/SPEC,
  DATA_INVENTORY, DATA_ACQUISITION_LOG, RUN_LINEAGE, RERUN_PROTOCOL_v2,
  NUMERICAL_VERIFICATION_PROTOCOL) and `proof_data/MOVED_TO_E.md` (raw-audio
  relocation map).
- `closure_exp/` — W0–W10 closure work packages (reviewer-driven re-analyses):
  W1 consistency, W2 ablation, W3 baselines, W4 robustness, W5 quality ladder,
  W6 embedded (firmware + instruction-set simulation), W7 moments, W8 replay,
  W9 G4, W10 resolution, plus `shared/` calibration and the W6 raw frame pool
  (`closure_exp/W6_embedded/work/frames_chunk_*.bin`, 628,580 frames, int16,
  400 samples each) and the Q15 full-pool analysis
  (`closure_exp/W6_embedded/work/q15_frontend_auc_20261229/`).

## Key numbers and where they were produced

- E4 benchmark (2,620 utterances, 40 speakers, 14 noise classes, 5 SNR buckets):
  `experiments/E4/run_v2_20261121_123205/` (records_checkpoint.csv,
  e4_full_pooled_auc.csv, e4_full_summary.csv).
- Full-pool fixed-point fidelity: the stage-wise Q15 emulation reproduces the
  floating-point AUC on the 628,580-frame replay pool with pooled ΔAUC =
  +2.5×10⁻⁶ (per-SNR within ±4×10⁻⁶): `closure_exp/W6_embedded/work/
  q15_frontend_auc_20261229/05_e9_full.py` → `e9_full_auc.json`.
- Shipped-firmware attribution: on the same pool the shipped C firmware
  (Hann-windowed 512-point integer FFT, 1:128 term weighting) scores pooled
  AUC 0.8227 vs float 0.8937 (Δ = −0.071); float64 golden transcription splits
  this into −0.0698 algorithm + −0.0012 quantization
  (`q15_frontend_auc_20261229/04c_golden.json`, `REPORT.md`). The manuscript
  reports the stage-wise emulation as the fixed-point fidelity figure and does
  not extend it to the integer-FFT firmware build.

## Reproducing

- Interpreter used: `D:\新建文件夹 (3)\python.exe` (Python 3.10.11) with
  numpy 2.2.6, pandas 2.3.3, scipy 1.15.3, soundfile, matplotlib; the W6 chain
  additionally uses unicorn 2.1.4 and pyelftools. Single-threaded runs pin
  OMP/OPENBLAS/MKL_NUM_THREADS=1.
- Firmware toolchain: xPack arm-none-eabi-gcc 15.2.1 (20251203); host MinGW
  GCC; see `closure_exp/W6_embedded/RUN_LOG.txt` and `PATCH.md` for the exact
  command sequence (regen_frames.py → build_batch.py → w6_worker.py →
  w6_aggregate.py → bounds_mc.py → assemble_results.py).
- E4 frame replay: `closure_exp/W6_embedded/src/regen_frames.py` rebuilds the
  pool from `E:\SCI_Datasets\SMFTEO` audio; the on-disk chunks in `work/` are
  the recorded pool used for every score above.

## Raw audio (packaged separately: SMFTEO_datasets_20261229.zip)

- DEMAND — 17 environments, 272 wav; Zenodo record 1227121
  (DOI 10.5281/zenodo.1227121), verified size+MD5+testzip on acquisition.
- LibriSpeech — dev-clean + test-clean (5,323 flac, 80 speakers, 10.79 h);
  OpenSLR (openslr.org/12).
- MS-SNSD — full release (24,374 wav, clean/noise splits); GitHub
  microsoft/MS-SNSD.
- MUSAN_noise — noise corpus subset used by the robustness packages.
- `DATA_ACQUISITION_LOG.md` and `DATA_INVENTORY.md` record sources, checksums
  and the fallback matrix.

## Contact

Jinze Fu (corresponding author) — see the manuscript title page.
