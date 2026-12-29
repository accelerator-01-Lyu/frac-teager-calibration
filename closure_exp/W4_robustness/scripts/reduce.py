# -*- coding: utf-8 -*-
"""Assemble W4 deliverables: results.json, results.csv, self-checks."""
from __future__ import annotations

import csv
import json
import pathlib
import sys
import datetime

HERE = pathlib.Path(__file__).resolve().parent
RES = HERE.parent / "results"
sys.path.insert(0, str(HERE))
import w4_common as C  # noqa: E402
import smfteo_shared as S  # noqa: E402

OP = S.op_point()
SEED = 20261228


def load(name):
    return json.load(open(RES / name, encoding="utf-8"))


def flatten_record(r, section):
    base = {
        "section": section,
        "id": r["id"],
        "review_id": r.get("review_id"),
        "family": r.get("family"),
        "model": r.get("model") or r.get("axis"),
        "params": json.dumps(r.get("params", {}), ensure_ascii=False),
        "snr_db": r.get("snr_db"),
        "win_ms": r.get("win_ms"),
        "hop_ms": r.get("hop_ms"),
    }
    out = []
    for stage in ("deployed", "recalibrated"):
        m = r[stage]
        row = dict(base)
        row.update({
            "stage": stage,
            "far": m["far"], "far_lo": m["far_ci95"][0], "far_hi": m["far_ci95"][1],
            "far_k": m["far_k"], "n_null": m["n_null"], "pd": m["pd"],
            "n_alt": m["n_alt"], "auc": m["auc"], "dprime": m["dprime"],
            "tau": m["tau"],
        })
        if "envelope" in r:
            e = r["envelope"]
            row.update({
                "Ba_median_hz": e["Ba_median_hz"], "f0_median_hz": e["f0_median_hz"],
                "rel_left_median": e["rel_left_median"],
                "bound_right_median": e["bound_right_median"],
                "frac_left_le_right": e["frac_left_le_right"],
                "env_n_utts": e["n_utts"],
            })
        out.append(row)
    return out


def main() -> None:
    imp = load("impulsive_raw.json")
    dev = load("device_raw.json")
    fr = load("frame_len_raw.json")

    protocol = {
        "fs": C.FS, "win_ms": 25.0, "hop_ms": 10.0,
        "alpha": C.ALPHA, "beta": C.BETA,
        "tau_deployed": OP["tau"], "B_hat": OP["B_hat"], "sigma0": OP["sigma0"],
        "n_dev_null": C.DEV_N_NULL, "seed": SEED,
        "n_utt_per_class": C.N_UTT_PER_CLASS,
        "background_classes": C.BG_CLASSES,
        "snr_grid": C.SNR_GRID,
    }

    payload = {
        "work_package": "W4_robustness",
        "generated_utc": datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "protocol": protocol,
        "impulsive": {"n_conditions": len(imp["records"]),
                      "records": imp["records"]},
        "device": {"n_conditions": len(dev["records"]),
                   "records": dev["records"]},
        "frame_length": {"ref_snr_db": fr["ref_snr_db"],
                         "n_settings": len(fr["records"]),
                         "records": fr["records"]},
        "artifacts": ["results.csv", "REPORT.md", "PATCH.md", "RUN_LOG.txt",
                      "manifest.json"],
        "not_done": [],
    }
    (RES.parent / "results.json").write_text(
        json.dumps(payload, indent=1, default=float), encoding="utf-8")

    # CSV: one row per condition x stage
    rows = []
    for r in imp["records"]:
        rows += flatten_record(r, "impulsive")
    for r in dev["records"]:
        rows += flatten_record(r, "device")
    for r in fr["records"]:
        rows += flatten_record(r, "frame_length")
    cols = ["section", "id", "review_id", "family", "model", "params", "snr_db",
            "win_ms", "hop_ms", "stage", "far", "far_lo", "far_hi", "far_k",
            "n_null", "pd", "n_alt", "auc", "dprime", "tau",
            "Ba_median_hz", "f0_median_hz", "rel_left_median",
            "bound_right_median", "frac_left_le_right", "env_n_utts"]
    with open(RES.parent / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k) for k in cols})

    # ---- self-checks ----
    problems = []
    n_cond = len(imp["records"]) + len(dev["records"]) + len(fr["records"])
    if len(imp["records"]) + len(dev["records"]) < 18:
        problems.append("G12: fewer than 18 impulsive/device conditions")
    for sec, recs in (("impulsive", imp["records"]), ("device", dev["records"]),
                      ("frame_length", fr["records"])):
        for r in recs:
            for stage in ("deployed", "recalibrated"):
                m = r[stage]
                if m["n_null"] < 2000:
                    problems.append(f"n_null<2000: {r['id']} {stage}")
    if len(rows) != 2 * n_cond:
        problems.append(f"csv rows {len(rows)} != 2x{n_cond}")
    # every record id unique
    ids = [r["id"] for r in imp["records"] + dev["records"] + fr["records"]]
    if len(set(ids)) != len(ids):
        problems.append("duplicate condition ids")

    print(f"conditions: impulsive={len(imp['records'])} device={len(dev['records'])} "
          f"frame_len={len(fr['records'])} total={n_cond}")
    print(f"csv rows: {len(rows)}")
    if problems:
        print("SELF-CHECK FAIL:")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    print("SELF-CHECK PASS")


if __name__ == "__main__":
    main()
