# -*- coding: utf-8 -*-
"""Aggregate Unicorn worker slices: per-frame instruction statistics, pooled
opcode histogram, mirror equivalence, and modelled Cortex-M4 cycle envelope
(C1-C3 issue model from rev_cycle_model.json).

Evidence tags:
  * instruction counts / histogram: EXECUTED (Unicorn emulation of target ELF).
  * cycles: MODELED (C1-C3 Cortex-M4 issue table; no on-device meter).
  * mirror psi/z: Python Q15 reference (line-for-line).
"""
import json, os, pathlib, statistics
import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
W6 = HERE.parent
WORK = W6 / "work"
CATS = ["ALU", "LDR_STR", "MUL", "BRANCH", "BITOP", "DIVIDE", "OTHER"]

# C1-C3 cycle issue table (matches rev_cycle_model.json assumptions)
C_LO = {"ALU": 1, "LDR_STR": 1, "MUL": 1, "BRANCH": 1, "BITOP": 1, "DIVIDE": 1, "OTHER": 1}
C_HI = {"ALU": 1, "LDR_STR": 1, "MUL": 2, "BRANCH": 3, "BITOP": 1, "DIVIDE": 2, "OTHER": 1}
N_LU_PAIRS_MODELED = 32790   # modelled load-use dependency pairs per frame (old audit)


def load():
    recs = []
    for name in ("worker_A.json", "worker_B.json"):
        p = WORK / name
        if p.exists():
            j = json.loads(p.read_text(encoding="utf-8"))
            recs.extend(j["results"])
    return recs


def summarize(ins):
    a = np.asarray(ins)
    return {
        "n": int(a.size),
        "median": float(np.median(a)),
        "mean": float(a.mean()),
        "p25": float(np.percentile(a, 25)),
        "p75": float(np.percentile(a, 75)),
        "iqr": float(np.percentile(a, 75) - np.percentile(a, 25)),
        "p95": float(np.percentile(a, 95)),
        "p99": float(np.percentile(a, 99)),
        "min": int(a.min()),
        "max": int(a.max()),
    }


def main():
    recs = load()
    ins = [r["ins"] for r in recs]
    df = pd.DataFrame({
        "id": [r["id"] for r in recs], "tag": [r["tag"] for r in recs],
        "ins": ins, "psi": [r["psi"] for r in recs],
        "psi_mirror": [r["psi_mirror"] for r in recs],
        "mirror_match": [r["mirror_match"] for r in recs],
    })

    overall = summarize(ins)
    by_tag = {t: summarize(df[df.tag == t]["ins"].tolist()) for t in df.tag.unique()}

    # pooled opcode histogram (sum across all frames)
    hist = {c: 0 for c in CATS}
    for r in recs:
        for c in CATS:
            hist[c] += int(r["hist"][c])
    total_ins = sum(hist.values())
    hist_share = {c: hist[c] / total_ins for c in CATS}
    hist_per_frame = {c: hist[c] / len(recs) for c in CATS}

    # modelled cycle envelope from the pooled per-frame mean histogram
    hpf = hist_per_frame
    cyc_lo = sum(hpf[c] * C_LO[c] for c in CATS)
    cyc_hi = sum(hpf[c] * C_HI[c] for c in CATS) + N_LU_PAIRS_MODELED

    # mirror equivalence
    n_match = int(df.mirror_match.sum())
    psi_bad = int((df.psi != df.psi_mirror).sum())

    out = {
        "n_frames": len(recs),
        "instruction_stats": overall,
        "instruction_by_tag": by_tag,
        "opcode_histogram_total": hist,
        "opcode_histogram_share": hist_share,
        "opcode_histogram_per_frame": hist_per_frame,
        "cycle_model": {
            "tag": "MODELED",
            "issue_table_lo": C_LO, "issue_table_hi": C_HI,
            "load_use_pairs_per_frame": N_LU_PAIRS_MODELED,
            "cycles_per_frame_lo_model": float(cyc_lo),
            "cycles_per_frame_hi_model": float(cyc_hi),
            "note": "Cortex-M4 ARMv7E-M Thumb-2 issue model; no FPU in binary. "
                    "Cycles are a modelled envelope, not an on-device reading.",
        },
        "equivalence": {
            "tag": "EXECUTED vs Python Q15 mirror",
            "mirror_match_frames": n_match,
            "psi_mismatch_frames": psi_bad,
            "abs_err_lsb": 0 if psi_bad == 0 else None,
            "n": len(recs),
        },
        "comparison_to_old_model": {
            "old_analytical_instr_per_frame": 402325,
            "measured_median_instr_per_frame": overall["median"],
            "ratio_median_to_old": overall["median"] / 402325,
            "old_cycle_envelope": [402329, 600487],
            "new_model_cycle_envelope": [round(cyc_lo, 1), round(cyc_hi, 1)],
        },
    }
    (WORK / "unicorn_aggregate.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    df.to_csv(WORK / "unicorn_perframe.csv", index=False, encoding="utf-8")
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
