# Code package — SM-FTEO speech-presence detector

Source code for the zero-trainable-parameter fractional-order Teager-type
detector, the Q15 fixed-point simulation, and the synthetic experiment runners
reported in the manuscript. No third-party audio, noise, or speech corpus is
included; obtain the corpora from the official entries listed in
`DATA_LICENSE.md`.

## Layout

- `src/core/` — shared core: fractional-order operator, framing/STFT, bias
  moment, order grid, ranking metrics, synthetic noise and AM-FM signal
  generation.
- `src/firmware/` — Q15 fixed-point C target path for a Cortex-M4 target;
  cross-compile with the toolchain command in `src/firmware/README.md`.
- `scripts/` — synthetic-benchmark runners and the offline firmware
  coefficient-table generator.
- `configs/protocol.json` — locked frame parameters, seeds, SNR buckets and
  bootstrap settings.

## Requirements

- Python 3.10+
- NumPy, SciPy, pandas
- matplotlib (figure export only)
- An ARM bare-metal cross toolchain (arm-none-eabi-gcc) is required only to
  rebuild the firmware footprint; the Python runners do not need it.

## Reproduction

1. Create a virtual environment and install the packages in `requirements.txt`.
2. Point each runner's dataset root at your local copy of the official corpora
   (see `DATA_LICENSE.md`). The real-data runner takes the roots from the
   environment variables `SMFTEO_DEMAND_ROOT` and `SMFTEO_LIBRI_ROOT`, or falls
   back to the relative paths `data/DEMAND` and `data/LibriSpeech`. Runners
   record their seed set, SNR buckets, frame parameters and bootstrap
   configuration in their summary/manifest files.
3. Run a runner from the `scripts/` directory, e.g.:

   ```
   python scripts/run_e9.py
   ```

The firmware segment sizes are produced by `arm-none-eabi-size -A` after
cross-compilation; this package ships sources only. The package does not
redistribute third-party speech or noise recordings, and no dataset is bundled
with it.

## Seeds and reproducibility

- Real-data / synthetic pool seed: 20261121.
- Cluster bootstrap seed: 20261122, 1000 utterance-level resamples.
- Frame: 16 kHz, 25 ms window, 10 ms hop, 512-point FFT front-end.
- All seed values and SNR buckets are recorded in `configs/protocol.json`.
