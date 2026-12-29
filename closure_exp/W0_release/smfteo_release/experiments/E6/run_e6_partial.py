# -*- coding: utf-8 -*-
"""
E6 time-boxed partial runner (hard deadline 07:40).

Checkpoints after every cell so an interruption still leaves real, auditable
rows. Combines 4 noises x 5 SNR x as many seeds as finish before WALL_DEADLINE.
Not-run (noise, seed, SNR) combos are flagged `not-run (time-boxed)` in the
report; no values are imputed. Reuses run_e6 helpers; no baseline re-implementation.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import sys
import time

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_e6 as e6  # noqa: E402

# Wall-clock deadline: leave time for report assembly before 07:40.
if len(sys.argv) > 1:
    WALL_DEADLINE = time.mktime(
        datetime.datetime.fromisoformat(sys.argv[1]).timetuple())
else:
    WALL_DEADLINE = time.mktime(
        datetime.datetime(2026, 11, 21, 7, 30, 0).timetuple())

CFG = e6.FULL
NOISES = CFG["noises"]
SNRS = CFG["snrs"]
SEEDS = CFG["seeds"]


def checkpoint(out_dir: pathlib.Path, rows: list, paired: list):
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "results.csv", index=False, encoding="utf-8")
    if not df.empty:
        ps = e6.build_per_seed(df)
        ps.to_csv(out_dir / "per_seed.csv", index=False, encoding="utf-8")
    pd.DataFrame(paired).to_csv(out_dir / "paired_diffs.csv", index=False,
                                encoding="utf-8")


def main():
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = HERE / f"run_partial_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)

    orders, kur, frft_global = {}, {}, {}
    for kind in NOISES:
        orders[kind] = e6.select_orders(kind, e6.NOISE_PARAMS[kind])
        kur[kind] = e6.select_kurtosis(kind, e6.NOISE_PARAMS[kind],
                                       SEEDS[0], CFG["r_select"])
        if not frft_global:
            frft_global = e6.probe_frft(kind, e6.NOISE_PARAMS[kind], SEEDS[0])

    rows, paired = [], []
    done, skipped = [], []
    t0 = time.time()

    for kind in NOISES:
        params = e6.NOISE_PARAMS[kind]
        for seed in SEEDS:
            for snr in SNRS:
                if time.time() > WALL_DEADLINE:
                    skipped.append((kind, seed, snr))
                    continue
                cell = e6.evaluate_cell(kind, params, seed, snr, orders[kind],
                                        kur[kind], frft_global,
                                        CFG["r_per_class"], CFG["r_dev"])
                rows.extend(cell["rows"])
                paired.extend(cell["paired"])
                done.append((kind, seed, snr))
                checkpoint(out_dir, rows, paired)
                print(f"[partial] {kind} seed={seed} snr={snr} "
                      f"elapsed={time.time()-t0:.0f}s rows={len(rows)}", flush=True)
        # controls once per noise at lowest SNR (if time permits)
        if time.time() <= WALL_DEADLINE:
            ctrl = e6.negative_controls(kind, params, orders[kind], kur[kind],
                                        frft_global, SEEDS[0], min(SNRS),
                                        CFG["r_per_class"], CFG["r_dev"])
            rows.extend(ctrl)
            checkpoint(out_dir, rows, paired)

    # sweep once per noise (bounded; skip if over deadline)
    sweep = []
    for kind in NOISES:
        if time.time() > WALL_DEADLINE:
            break
        sweep.extend(e6.auc_sweep(kind, e6.NOISE_PARAMS[kind], SEEDS[0],
                                  min(SNRS), CFG["r_per_class"], CFG["r_dev"]))
    pd.DataFrame(sweep).to_csv(out_dir / "auc_sweep.csv", index=False,
                               encoding="utf-8")

    # orders table
    order_df = pd.DataFrame([{
        "noise_kind": k, "alpha_D*": v["alpha_d"], "alpha_SNR*": v["alpha_snr"],
        "alpha_kurtosis": kur[k]["alpha"],
        "delta_alpha_D_minus_SNR": round(v["alpha_d"] - v["alpha_snr"], 4),
    } for k, v in orders.items()])
    order_df.to_csv(out_dir / "orders.csv", index=False, encoding="utf-8")

    done_df = pd.DataFrame(done, columns=["noise_kind", "seed", "snr_db"])
    done_df.to_csv(out_dir / "cells_done.csv", index=False, encoding="utf-8")
    skipped_df = pd.DataFrame(skipped, columns=["noise_kind", "seed", "snr_db"])
    skipped_df.to_csv(out_dir / "cells_skipped.csv", index=False, encoding="utf-8")

    meta = {
        "mode": "full-partial",
        "wall_deadline": datetime.datetime.fromtimestamp(WALL_DEADLINE).isoformat(),
        "started": datetime.datetime.fromtimestamp(t0).isoformat(),
        "finished": datetime.datetime.now().isoformat(),
        "n_cells_done": len(done),
        "n_cells_skipped": len(skipped),
        "seeds_done": sorted({s for _, s, _ in done}),
        "n_seeds_actual": len({s for _, s, _ in done}),
        "noises": NOISES, "snrs": SNRS,
        "r_per_class": CFG["r_per_class"], "r_dev": CFG["r_dev"],
        "frft_available": bool(frft_global.get("available", False)),
        "frft_reason": frft_global.get("reason"),
    }
    (out_dir / "partial_meta.json").write_text(
        json.dumps(e6._sanitize_json(meta), ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"[partial] done={len(done)} skipped={len(skipped)} "
          f"seeds={meta['seeds_done']} -> {out_dir}", flush=True)
    print(str(out_dir))


if __name__ == "__main__":
    main()
