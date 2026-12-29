# E6 STATUS — order-selection comparison

**Current state: `done` — v2 full rerun `run_v2_20261121_122639`.**

- **Supersedes**: `run_partial_20261121_065904` (v1 partial, 124/400 cells; old run and old numbers preserved untouched).
- **Coverage**: 400/400 cells done; 0 not-run (time-boxed). Per-noise seeds:
  - white: 20/20 seeds, 100/100 cells
  - butterworth: 20/20 seeds, 100/100 cells
  - pink: 20/20 seeds, 100/100 cells
  - two_band: 20/20 seeds, 100/100 cells

- **Verdict (v2)**: **PASS**; D* top in 4/4 noise conditions;
  D*−kurtosis pooled CI clean = True; FRFT CI clean = True.
- **Headline contrasts**: D*−kurtosis Δ=0.0861 [0.0639,0.1056]
  (ceiling 201, discriminating 199);
  D*−SNR* Δ=0.1122 [0.1063,0.1181].
- **FRFT-kurtosis backend**: available=True; DFrFT anchor self-check α=0/1/2 all pass
  (max transform err ≤ 4.84e-14).
- **Disposition**: C4 — D* vs kurtosis result enters main text, labeled with v2 coverage; D3 unrelated.
- **Artifacts**: `run_v2_20261121_122639/`; see REPORT.md §v2.1–v2.9, V2_ROW.md.

## v1 retained record (unchanged)

v1 run `run_partial_20261121_065904`: 124/400 cells, D* 82 wins, D*−kurtosis +0.072 [0.051,0.091],
D*≈SNR* −0.002 [−0.006,0.002]; FRFT backend unavailable at v1. Full v1 tables remain in REPORT.md §1–§11.
