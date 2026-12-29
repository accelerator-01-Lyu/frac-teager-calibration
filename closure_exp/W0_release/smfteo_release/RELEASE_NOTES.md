# SMFTEO release 1.1.0 (2026-12-28)

This archive is the public access point for the implementation and the
experiment harness of the manuscript. It is content-addressed: the archive
sha256 in `RELEASE_ID.txt` identifies this exact tree.

## What is in the box

| path | content |
| --- | --- |
| `src/core/` | operator, bias law, metrics, theory module (also mirrored in `experiments/common/`) |
| `src/firmware/` | Q15 fixed-point detector, tables, linker script, Makefile |
| `scripts/` | E0 harness, E1/E2/E6/E9 drivers, firmware table generator |
| `experiments/E*/` | benchmark harnesses: E3 transfer, E4 speaker-independent frame benchmark, E7 resource, E8 transfer, E9 fixed point |
| `closure/` | protocol layer of the closure round (`smfteo_shared.py`), the calibration record, and a frozen dev-null score vector |
| `configs/protocol.json` | locked protocol constants |
| `verify_release.py` | dataset-free self-check (see below) |

## Self-check without the corpora

```
python verify_release.py
```

It re-derives the deployed operating point from `closure/frozen/dev_null_psi_a045.npy`
and asserts it against `closure/calibration.json` (B-hat, sigma0, tau), then
verifies `MANIFEST.sha256`. No audio is needed: the frozen vector is the
dev-null score stream itself, so the calibration is checkable bit for bit.

## Reproducing the headline numbers with data

1. Put LibriSpeech (`dev-clean`, `test-clean`), MS-SNSD and DEMAND under one
   root and export `SMFTEO_DATA_ROOT` (default `./data`).
2. `export SMFTEO_EXP_ROOT=./experiments` and run the driver you need, e.g.
   `python experiments/E4/run_e4_v2.py --mode full --snrs -5 0 5 10 15`.
3. All drivers pin BLAS to one thread and write a fresh `run_<timestamp>/`
   directory; they never overwrite an earlier run.

Third-party corpora are not redistributed: LibriSpeech (CC BY 4.0), MS-SNSD and
DEMAND each carry their own terms; `DATA_LICENSE.md` lists acquisition steps.

## Changes since 1.0.0

* E4 speaker-independent frame benchmark added (was missing from 1.0.0).
* `closure/` protocol layer added: one definition of frame protocol, deployed
  order alpha = 0.45 and dev-only threshold calibration, shared by every
  closure-round experiment.
* Absolute workstation paths removed; dataset and experiment roots are now
  environment variables.
