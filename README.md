# frac-teager-calibration

Reference implementation for 'Fractional Teager Detection Without Labeled Training'. Exact noise statistics, closed-form bias law, detection-order law, noise-only calibration, and the Q15 fixed-point firmware (delta-AUC -6.0e-5 vs float, full benchmark). Python 3.10; audio corpora not redistributed.

For full package layout, reproduction instructions, firmware toolchain details, and external audio dataset references, see [`CODEDATA_README.md`](CODEDATA_README.md).

## Large files (GitHub Release `v1.0.0`)

GitHub enforces a 100 MB per-file limit for repository objects. The complete release archive and the two oversized CSV files (which are byte-identical duplicates of each other, 124,814,953 bytes / 119.03 MB each) are attached to the [`v1.0.0` release](https://github.com/accelerator-01-Lyu/frac-teager-calibration/releases/tag/v1.0.0):

| Asset | Size | SHA-256 | Destination if restored into repo |
| --- | ---: | --- | --- |
| `SMFTEO_code_and_results_release.zip` | 590.34 MB | `5d061f0598a5e2c13bdd91f65a81cc696944efa6a9317612612f0df6f33b3180` | Full unmodified archive |
| `frames.csv` | 119.03 MB | `1bf597bd89ccd8ed8b08630ccf388743099eb3a01e8af01de5110e195f472de2` | `experiments/E4/run_v2_20261121_123205/frames.csv` |
| `records_checkpoint.csv` | 119.03 MB | `1bf597bd89ccd8ed8b08630ccf388743099eb3a01e8af01de5110e195f472de2` | `experiments/E4/run_v2_20261121_123205/records_checkpoint.csv` |

All other 3,773 files (including `experiments/`, `closure_exp/` with the `W6_embedded/work/frames_chunk_*.bin` replay pool, `proof_root/`, `proof_data/`, and `CODEDATA_README.md`) are committed directly in this repository.
