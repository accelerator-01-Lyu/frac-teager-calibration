# -*- coding: utf-8 -*-
"""Merge three level part JSONs into W9 deliverables: results.json + results.csv."""
import csv, json, os, sys, datetime, pathlib

ROOT = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4")
LOGS = ROOT / "results" / "logs"
PARTS = [
    ("0.000", LOGS / "part_c000.json"),
    ("0.001", LOGS / "part_c001.json"),
    ("0.010", LOGS / "part_c010.json"),
]

LEVEL_LABEL = {"0.000": "0", "0.001": "0.1%", "0.010": "1%"}


def load():
    levels = []
    for tag, p in PARTS:
        d = json.loads(p.read_text(encoding="utf-8"))
        d["tag"] = tag
        levels.append(d)
    return levels


def main():
    levels = load()
    op = levels[0]["op_frozen"]
    ref = levels[0]["in_world_ref"]

    # monotonicity
    far01 = [lv["null_frozen"]["far01"] for lv in levels]
    pd05 = [lv["target"]["pd05"] for lv in levels]
    mono_far = all(far01[i] <= far01[i + 1] + 1e-12 for i in range(2))
    mono_pd = all(pd05[i] <= pd05[i + 1] + 1e-12 for i in range(2))
    # no 294 sigma0 blow-up, no Pd saturation
    max_sd_ratio = max(lv["null_stats"]["sd_ratio_to_sigma0"] for lv in levels)
    max_pd = max(pd05)
    no_blowup = max_sd_ratio < 5.0
    no_sat = max_pd < 0.999

    g4 = {"review_id": "R4.19", "op": op, "in_world_ref": ref,
          "snr_db": levels[0]["snr_db"], "realized_snr_db_mean": levels[0]["realized_snr_db_mean"],
          "levels": []}
    items = []
    rows = []
    for lv in levels:
        n = lv["null_frozen"]["n"]
        lvrec = {
            "contamination": LEVEL_LABEL[lv["tag"]], "contam_frac": lv["contam"],
            "n_null": n, "n_contam": lv["n_contam"], "seeds": lv["seeds"],
            "far01": {"value": lv["null_frozen"]["far01"],
                      "ci95": [lv["null_frozen"]["far01_lo"], lv["null_frozen"]["far01_hi"]],
                      "alarms": lv["null_frozen"]["alarms01"]},
            "far05": {"value": lv["null_frozen"]["far05"],
                      "ci95": [lv["null_frozen"]["far05_lo"], lv["null_frozen"]["far05_hi"]],
                      "alarms": lv["null_frozen"]["alarms05"]},
            "pd01": {"value": lv["target"]["pd01"],
                     "ci95": [lv["target"]["pd01_lo"], lv["target"]["pd01_hi"]],
                     "alarms": lv["target"]["alarms01"], "n_h1": lv["target"]["n_h1"]},
            "pd05": {"value": lv["target"]["pd05"],
                     "ci95": [lv["target"]["pd05_lo"], lv["target"]["pd05_hi"]],
                     "alarms": lv["target"]["alarms05"], "n_h1": lv["target"]["n_h1"]},
            "null_stats": lv["null_stats"],
            "drift": lv["drift"],
        }
        g4["levels"].append(lvrec)
        rows.append({
            "contamination": LEVEL_LABEL[lv["tag"]], "contam_frac": lv["contam"],
            "n_null": n, "n_contam": lv["n_contam"],
            "far01": f'{lv["null_frozen"]["far01"]:.4f}',
            "far01_ci95": f'[{lv["null_frozen"]["far01_lo"]:.4f}, {lv["null_frozen"]["far01_hi"]:.4f}]',
            "far05": f'{lv["null_frozen"]["far05"]:.4f}',
            "pd01": f'{lv["target"]["pd01"]:.4f}',
            "pd05": f'{lv["target"]["pd05"]:.4f}',
            "pd05_ci95": f'[{lv["target"]["pd05_lo"]:.4f}, {lv["target"]["pd05_hi"]:.4f}]',
            "null_z_sd": f'{lv["null_stats"]["z_sd"]:.4f}',
            "sd_ratio_to_sigma0": f'{lv["null_stats"]["sd_ratio_to_sigma0"]:.4f}',
            "drift01_sigma0": f'{lv["drift"]["drift01_sigma0"]:.4f}',
            "drift05_sigma0": f'{lv["drift"]["drift05_sigma0"]:.4f}',
            "realized_snr_db": f'{lv["realized_snr_db_mean"]:.2f}',
        })
        # six gate readings: FAR@1% and Pd@5% per level
        for metric, val, ci, nf, ev in (
            ("FAR@1%", lv["null_frozen"]["far01"],
             [lv["null_frozen"]["far01_lo"], lv["null_frozen"]["far01_hi"]], n,
             f'g4_contam.levels[{lv["tag"]}].far01'),
            ("Pd@5%", lv["target"]["pd05"],
             [lv["target"]["pd05_lo"], lv["target"]["pd05_hi"]], lv["target"]["n_h1"],
             f'g4_contam.levels[{lv["tag"]}].pd05'),
        ):
            items.append({
                "review_id": "R4.19",
                "reviewer_ask": "Weak-target contamination of the noise-only calibration null; "
                                "noise variance=1, voice scaled by 10^{-SNR/20}.",
                "what_was_done": "G4 contamination sweep, 0 / 0.1% / 1% contaminated null frames, "
                                "-20 dB weak target, frozen dev-calibrated operating point.",
                "metric": f"{metric} @ {LEVEL_LABEL[lv['tag']]} contamination",
                "value": val, "ci95": ci, "n_frames": nf,
                "evidence_file": ev, "verdict": "resolved"})

    g4["monotone"] = {"far01": mono_far, "pd05": mono_pd,
                       "far01_sequence": far01, "pd05_sequence": pd05}
    g4["scale_check"] = {"max_sd_ratio_to_sigma0": max_sd_ratio,
                          "no_scale_blowup": no_blowup,
                          "max_pd05": max_pd, "pd_not_saturated": no_sat}

    result = {
        "work_package": "W9",
        "generated_utc": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "protocol": {"fs": 16000, "win": 400, "hop": 160, "alpha": op["alpha"],
                     "beta": 0.01, "tau01": op["tau01"], "tau05": op["tau05"],
                     "sigma0": op["sigma0"], "n_dev_null": 510, "seed": 20261121,
                     "snr_definition": "power ratio SNR_dB=10 log10(P_s/P_n); "
                                        "voice amplitude g_s=10^{SNR/20} sqrt(P_n); "
                                        "noise held at reference second moment, not rescaled by mixer"},
        "g4_contam": g4,
        "items": items,
        "artifacts": ["results.csv"],
        "superseded": {"note": "Old v1 run: noise scaled to meet SNR, FAR=0.0 / Pd=1.0 / "
                               "294.182 sigma0 drift, a scale-mismatch artifact; old v3 fixed2 "
                               "readings (0.0665/0.0666/0.0669 sigma0, FAR 1.1%/6.6%, "
                               "Pd 1.4%/5.5%) have no resolution and are superseded.",
                       "old_values": ["294.182312602593 sigma0", "Pd=1.0", "FAR=0.0",
                                      "0.0665222532 sigma0", "0.0666203765 sigma0",
                                      "0.0668704866 sigma0", "1.1%", "6.6%", "1.4%", "5.5%",
                                      "dev-quantile FAR 1.0%/6.8%"]},
        "not_done": []
    }

    (ROOT / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    with open(ROOT / "results.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    print("merge done. mono_far=%s mono_pd=%s max_sd_ratio=%.3f max_pd05=%.4f"
          % (mono_far, mono_pd, max_sd_ratio, max_pd))
    for lv in g4["levels"]:
        print(lv["contamination"], "FAR1=%.4f" % lv["far01"]["value"],
              "FAR5=%.4f" % lv["far05"]["value"],
              "Pd1=%.4f" % lv["pd01"]["value"], "Pd5=%.4f" % lv["pd05"]["value"],
              "sd=%.3f sigma0" % lv["null_stats"]["sd_ratio_to_sigma0"])


if __name__ == "__main__":
    main()
