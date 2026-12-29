# -*- coding: utf-8 -*-
"""Unicorn batch worker: run ftq_detect_frame on a slice of batch_frames.npz,
record executed instruction count + opcode histogram, and cross-check psi/z/fire
against the Python Q15 mirror. Writes one JSON result slice.

Usage: w6_worker.py <lo> <hi> <out_json>
Evidence tags: instruction counts and histograms are EXECUTED (Unicorn emulation
of the cross-compiled target ELF); mirror psi is the line-for-line Python Q15
reference; cycles are NOT computed here (done in the aggregator, modelled).
"""
import os, sys, json, pathlib
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
W6 = HERE.parent
WORK = W6 / "work"
sys.path.insert(0, str(HERE))

import unicorn_run as U          # noqa: E402
import q15replica as Q           # noqa: E402


def main():
    lo, hi, out_json = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    data = np.load(WORK / "batch_frames.npz")
    frames = data["frames"]
    import pandas as pd
    meta = pd.read_csv(WORK / "batch_meta.csv")

    elf = os.path.join(U.FIRM, "firmware_Os.elf")
    runner = U.UniRunner(elf)
    det = Q.Detector()

    results = []
    for i in range(lo, hi):
        fr = frames[i].tolist()
        res = runner.run_frame(fr)
        psi_m, z_m, fire_m, _ = det.detect(fr)
        match = (res["psi"] == psi_m and res["z"] == z_m and res["fire"] == fire_m)
        results.append({
            "id": meta.loc[i, "id"], "tag": meta.loc[i, "tag"],
            "ins": res["ins"], "hist": res["hist"],
            "psi": res["psi"], "z": res["z"], "fire": res["fire"],
            "psi_mirror": psi_m, "z_mirror": z_m, "fire_mirror": fire_m,
            "mirror_match": bool(match),
        })
        if (i - lo) % 50 == 0:
            print(f"[{lo}-{hi}] {i}/{hi} ins={res['ins']} match={match}", flush=True)

    out = {"lo": lo, "hi": hi, "n": hi - lo, "results": results}
    pathlib.Path(out_json).write_text(json.dumps(out, default=str), encoding="utf-8")
    print(f"done [{lo},{hi}] n={hi-lo} -> {out_json}", flush=True)


if __name__ == "__main__":
    main()
