# firmware/ — Q15 fixed-point detection path (T4-1, G5)

Cross-compiled embedded counterpart of the SM-FTEO detector. This directory
holds the C source for the fixed-point path; the offline Python harness that
generates its Q15 coefficient tables is `scripts/make_firmware_tables.py`.

## Files

| File | Purpose |
|---|---|
| `ftq_fixed.h` | Q15 types, scales, frame constants, calibration slots. |
| `ftq_detector.c` | Fixed-point pipeline: windowed frame, FFT front-end, two fractional-derivative paths, bias correction, threshold decision. int16 samples / int32 accumulators; no floating-point arithmetic. |
| `ftq_tables.c` | Auto-generated Q15 tables: Hann window, FFT twiddles, `M_alpha` and `M_{2alpha}` multipliers. Do not edit by hand. |
| `Makefile` | `arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -Os` build; `size` target prints section sizes. |
| `build.ps1` | PowerShell wrapper: locates the toolchain, compiles, runs `arm-none-eabi-size -A`, saves `size_report.txt`. |

## Protocol alignment with the offline harness

- 25 ms window, 10 ms hop, 16 kHz; 400-sample frame zero-padded to a 512-point
  FFT (matches `common/smfteo_core.py`: `FS_TARGET=16000`,
  `FRAME_WIN_MS=25.0`, `FRAME_HOP_MS=10.0`).
- Frame statistic: mean over the interior samples of
  `(D^alpha x)^2 - x * D^{2alpha} x`, endpoint trim `edge_frac = 0.20`.
- Bias correction `Z = Psi - B_hat`; decision `Z > tau` at the 1% / 5%
  target false-alarm rates. Calibration slots in `ftq_fixed.h` are filled from
  the dev-clean / dev-noise calibration pool; test data are never used.
- The detector has zero trainable parameters.

## Footprint status — measured

`arm-none-eabi-size -A` on the objects and linked ELF built from this
directory (xpack arm-none-eabi-gcc 15.2.1, `-mcpu=cortex-m4 -mthumb`):

| build | .text | .rodata | .data | .bss | flash | static RAM |
|---|---|---|---|---|---|---|
| `-Os` | 820 | 5,920 | 0 | 0 | 6,740 | 0 |
| `-O2` | 964 | 5,920 | 0 | 0 | 6,884 | 0 |

Peak frame 4,128 B and worst stacked chain 6,216 B are `-fstack-usage`
static analysis (caller-provided buffers excluded); no on-device high-water
mark is measured. Cost figures are the instruction-level cycle model and the
multiply-throughput bracket reported in the manuscript. The `-Os` ELF built
from this directory is byte-identical to the ELF shipped with the manuscript
(sha256 1dec8ae6f1c787095853c880d555c89b4a471f466cd5a51839301da7bc9090af).

Run `./build.ps1` (or `make size`) once the toolchain bin path is provided via
`$env:ARM_GCC_BIN`; the raw `size -A` output is saved to `size_report.txt`.

## Known deviations from the float harness

- The offline operator uses 1024-point FFT; this embedded path uses a
  512-point front-end on the same 400-sample window.
- Multiplier tables are peak-normalised to Q15 and were re-verified against the Q15 replay (`appendix/rev_bitcompare_v5.json`).
- The per-frame statistic, bias correction and threshold decision in this directory are the ones reported in the manuscript.