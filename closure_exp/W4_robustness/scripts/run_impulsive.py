# -*- coding: utf-8 -*-
"""W4 part 1: impulsive-noise sweep (R7.3, first half).

Models
------
- Bernoulli-Gaussian: duty p in {0.001,0.01,0.05}, peak/background-sigma
  ratio r in {5,10};
- symmetric alpha-stable: alpha in {1.9,1.5,1.2}, scale normalized to unit
  realized power.
Background: three stationary classes (traffic, multi-talker babble, vacuum
cleaner) mixed at SNR in {-5,0,5} dB; impulse process overlaid on the same
noise realization. H0 null frames come from that same realization.

Each condition scored twice: deployed (frozen shared calibration) and
dev-side recalibrated on degraded dev null copies.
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
    deployed = C.score_condition(inv, pair, spec["snr_db"], spec["impulse"],
                                 None, op, 25.0, 10.0, SEED)
    cal = C.dev_recalibrate(inv, spec["impulse"], None, 25.0, 10.0, seed=SEED)
    recal = C.score_condition(inv, pair, spec["snr_db"], spec["impulse"],
                             None, cal, 25.0, 10.0, SEED)
    return {
        "id": spec["id"],
        "review_id": "R7.3",
        "family": "impulsive",
        "model": spec["model"],
        "params": spec["params"],
        "snr_db": spec["snr_db"],
        "deployed": deployed,
        "recalibrated": recal,
        "calib_recal": cal,
        "n_utt": deployed["n_utt"],
    }


def build_specs() -> list[dict]:
    specs: list[dict] = []
    # stationary reference baseline (no impulse), same three SNR buckets
    for snr in C.SNR_GRID:
        specs.append({
            "id": f"stat_snr{snr:g}", "model": "stationary_reference",
            "params": {}, "snr_db": snr, "impulse": None,
        })
    for p in (0.001, 0.01, 0.05):
        for ratio in (5.0, 10.0):
            for snr in C.SNR_GRID:
                specs.append({
                    "id": f"bg_p{p:g}_r{ratio:g}_snr{snr:g}",
                    "model": "bernoulli_gaussian",
                    "params": {"p": p, "ratio": ratio},
                    "snr_db": snr,
                    "impulse": {"kind": "bg", "p": p, "ratio": ratio},
                })
    for a in (1.9, 1.5, 1.2):
        for snr in C.SNR_GRID:
            specs.append({
                "id": f"stab_a{a:g}_snr{snr:g}",
                "model": "alpha_stable",
                "params": {"alpha": a},
                "snr_db": snr,
                "impulse": {"kind": "stab", "alpha": a},
            })
    return specs


def main() -> None:
    t0 = time.time()
    specs = build_specs()
    OUT.mkdir(parents=True, exist_ok=True)
    with mp.Pool(processes=2) as pool:
        records = pool.map(worker, specs)
    payload = {"work_package": "W4_impulsive", "seed": SEED,
               "n_conditions": len(records), "records": records}
    (OUT / "impulsive_raw.json").write_text(
        json.dumps(payload, indent=1, default=float), encoding="utf-8")
    print(f"impulsive: {len(records)} conditions, "
          f"{time.time()-t0:.1f}s -> results/impulsive_raw.json")


if __name__ == "__main__":
    main()
