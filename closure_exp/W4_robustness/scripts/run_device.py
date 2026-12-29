# -*- coding: utf-8 -*-
"""W4 part 2: device-variation sweep (R7.3, second half).

Axes (>=3 levels each)
----------------------
1. microphone / room RIR: synthetic RIR, T60 in {0.2,0.4,0.6} s;
2. gain mismatch: test-side {-6,-3,+3,+6} dB (dev calibration does not
   follow the gain in the deployed condition);
3. bandwidth: 300-3400 Hz band-limited round trip (16k -> 8k -> 16k);
4. spectral tilt: +/-6 dB/oct.

Each condition scored twice: deployed (frozen shared calibration) and
dev-side recalibrated on degraded dev null copies (oracle recovery check).
"""
from __future__ import annotations

import json
import pathlib
import sys
import time
import multiprocessing as mp

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import w4_common as C  # noqa: E402
import smfteo_shared as S  # noqa: E402

OUT = HERE.parent / "results"
SEED = 20261228


def worker(spec: dict) -> dict:
    inv = S.load_inventory()
    op = S.op_point()
    pair = C.sample_utts(inv, seed=SEED)
    deployed = C.score_condition(inv, pair, spec["snr_db"], None,
                                 spec["axis"], op, 25.0, 10.0, SEED)
    cal = C.dev_recalibrate(inv, None, spec["axis"], 25.0, 10.0, seed=SEED)
    recal = C.score_condition(inv, pair, spec["snr_db"], None,
                              spec["axis"], cal, 25.0, 10.0, SEED)
    return {
        "id": spec["id"],
        "review_id": "R7.3",
        "family": "device",
        "axis": spec["axis"]["axis"],
        "params": spec["params"],
        "snr_db": spec["snr_db"],
        "deployed": deployed,
        "recalibrated": recal,
        "calib_recal": cal,
        "n_utt": deployed["n_utt"],
    }


def build_specs() -> list[dict]:
    specs: list[dict] = []
    for t60 in (0.2, 0.4, 0.6):
        for snr in C.SNR_GRID:
            specs.append({
                "id": f"rir_t60{t60:g}_snr{snr:g}",
                "axis": {"axis": "rir", "t60": t60},
                "params": {"t60_s": t60}, "snr_db": snr,
            })
    for db in (-6.0, -3.0, 3.0, 6.0):
        for snr in C.SNR_GRID:
            tag = f"m{abs(db):g}" if db < 0 else f"p{db:g}"
            specs.append({
                "id": f"gain_{tag}_snr{snr:g}",
                "axis": {"axis": "gain", "db": db},
                "params": {"gain_db": db}, "snr_db": snr,
            })
    bands = [("tel", 300.0, 3400.0), ("am", 200.0, 3800.0),
             ("narrow", 400.0, 3000.0)]
    for btag, lo, hi in bands:
        for snr in C.SNR_GRID:
            specs.append({
                "id": f"band_{btag}_snr{snr:g}",
                "axis": {"axis": "bandlimit", "lo": lo, "hi": hi},
                "params": {"band_hz": [lo, hi]}, "snr_db": snr,
            })
    for tilt in (-6.0, -3.0, 3.0, 6.0):
        for snr in C.SNR_GRID:
            tag = f"m{abs(tilt):g}" if tilt < 0 else f"p{tilt:g}"
            specs.append({
                "id": f"tilt_{tag}_snr{snr:g}",
                "axis": {"axis": "tilt", "db_oct": tilt},
                "params": {"tilt_db_oct": tilt}, "snr_db": snr,
            })
    return specs


def main() -> None:
    t0 = time.time()
    specs = build_specs()
    OUT.mkdir(parents=True, exist_ok=True)
    with mp.Pool(processes=2) as pool:
        records = pool.map(worker, specs)
    payload = {"work_package": "W4_device", "seed": SEED,
               "n_conditions": len(records), "records": records}
    (OUT / "device_raw.json").write_text(
        json.dumps(payload, indent=1, default=float), encoding="utf-8")
    print(f"device: {len(records)} conditions, "
          f"{time.time()-t0:.1f}s -> results/device_raw.json")


if __name__ == "__main__":
    main()
