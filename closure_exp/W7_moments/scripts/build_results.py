# -*- coding: utf-8 -*-
"""Aggregate W7 worker recaps -> results.json / results.csv / manifest.json."""
import csv
import hashlib
import json
import pathlib
import platform
import sys
import time

import numpy as np

ROOT = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W7_moments")
WORK = ROOT / "work"
sys.path.insert(0, r"D:\SCI_Agent_Workspace\15_Closure_Exp\shared")
import smfteo_shared as S  # noqa: E402

TOL = 0.0005
FAM_ORDER = ["gaussian", "laplace", "compound_gauss"]
FAM_CN = {"gaussian": "Gaussian", "laplace": "Laplace", "compound_gauss": "compound-Gaussian"}

# Body legacy readings: old value as it appears in the manuscript, decimal place,
# and proportion-scale old value used for the |delta|<=0.0005 check.
# 12 readings: 3 moments, 3 bias residuals, 3 rank AUC, 3 n=10k FAR@1%.
BODY = [
    # moment mu4/sigma4, 4 dp
    dict(key="r47.moment.gaussian", family="gaussian", metric="moment_mu4_over_sigma4",
         arm="moment_batch", old=2.9953, old_text="2.9953", dp=4, scale="ratio",
         landing=["sections/sec6_experiments.tex:L1089", "sections/sec7_envelope.tex:L200"]),
    dict(key="r47.moment.laplace", family="laplace", metric="moment_mu4_over_sigma4",
         arm="moment_batch", old=5.9539, old_text="5.9539", dp=4, scale="ratio",
         landing=["sections/sec6_experiments.tex:L1093", "sections/sec7_envelope.tex:L201"]),
    dict(key="r47.moment.compound_gauss", family="compound_gauss", metric="moment_mu4_over_sigma4",
         arm="moment_batch", old=12.5630, old_text="12.5630", dp=4, scale="ratio",
         landing=["sections/sec6_experiments.tex:L1097", "sections/sec7_envelope.tex:L202"]),
    # bias residual of B(alpha), 2 dp in percent; proportion scale
    dict(key="r47.bias.gaussian", family="gaussian", metric="bias_residual_alpha06",
         arm="big_pool", old=-0.0032, old_text="-0.32%", dp=2, scale="percent",
         landing=["sections/sec6_experiments.tex:L1105-L1107"]),
    dict(key="r47.bias.laplace", family="laplace", metric="bias_residual_alpha06",
         arm="big_pool", old=-0.0033, old_text="-0.33%", dp=2, scale="percent",
         landing=["sections/sec6_experiments.tex:L1105-L1107"]),
    dict(key="r47.bias.compound_gauss", family="compound_gauss", metric="bias_residual_alpha06",
         arm="big_pool", old=0.0059, old_text="+0.59%", dp=2, scale="percent",
         landing=["sections/sec6_experiments.tex:L1105-L1107"]),
    # rank AUC, 4 dp, main arm (body quote caliber)
    dict(key="r47.auc.gaussian", family="gaussian", metric="auc",
         arm="main", old=0.8077, old_text="0.8077", dp=4, scale="ratio",
         landing=["sections/sec6_experiments.tex:L1089", "sections/sec5_theory.tex:L144",
                  "sections/sec7_envelope.tex:L197"]),
    dict(key="r47.auc.laplace", family="laplace", metric="auc",
         arm="main", old=0.7270, old_text="0.7270", dp=4, scale="ratio",
         landing=["sections/sec6_experiments.tex:L1093", "sections/sec5_theory.tex:L144",
                  "sections/sec7_envelope.tex:L198"]),
    dict(key="r47.auc.compound_gauss", family="compound_gauss", metric="auc",
         arm="main", old=0.8163, old_text="0.8163", dp=4, scale="ratio",
         landing=["sections/sec6_experiments.tex:L1097", "sections/sec5_theory.tex:L144",
                  "sections/sec7_envelope.tex:L199"]),
    # n=10k supplement FAR@1%, 2 dp in percent; proportion scale
    dict(key="r47.far01_big.gaussian", family="gaussian", metric="far01",
         arm="big", old=0.0128, old_text="1.28%", dp=2, scale="percent",
         landing=["sections/sec6_experiments.tex:L1102"]),
    dict(key="r47.far01_big.laplace", family="laplace", metric="far01",
         arm="big", old=0.0089, old_text="0.89%", dp=2, scale="percent",
         landing=["sections/sec6_experiments.tex:L1102"]),
    dict(key="r47.far01_big.compound_gauss", family="compound_gauss", metric="far01",
         arm="big", old=0.0080, old_text="0.80%", dp=2, scale="percent",
         landing=["sections/sec6_experiments.tex:L1102"]),
]


def load_recaps():
    rec = {}
    for fam in FAM_ORDER:
        p = WORK / f"recap_{fam}.json"
        rec[fam] = json.loads(p.read_text(encoding="utf-8"))
    return rec


def extract(rec, fam, metric, arm):
    r = rec[fam]
    if metric == "moment_mu4_over_sigma4":
        return r["moment_mu4_over_sigma4"], {"ci95": r["moment_ci95"], "n": r["n_moment"]}
    if metric == "bias_residual_alpha06":
        return r["bias_residual_alpha06"], {"E_psi_pooled": r["E_psi_null_pooled"],
                                            "B_analytic": r["B_analytic_alpha06"],
                                            "n": r["n_bias_pool"],
                                            "bias_test_only": r["bias_residual_alpha06_test_only"]}
    if metric in ("auc", "far01"):
        row = r["sets"][arm]
        extra = {"n_dev": row["n_dev"], "n_test": row["n_test"], "auc": row["auc"],
                 "far01": row["far01"], "far01_lo": row["far01_lo"], "far01_hi": row["far01_hi"]}
        return row[metric], extra
    raise KeyError(metric)


def fmt_pct(x):
    return f"{x*100:+.2f}%"


def main():
    rec = load_recaps()
    readings = []
    n_match = 0
    for b in BODY:
        new, extra = extract(rec, b["family"], b["metric"], b["arm"])
        delta = float(abs(new - b["old"]))
        match = delta <= TOL
        n_match += int(match)
        if b["scale"] == "percent":
            new_text = fmt_pct(new)
            old_disp = b["old_text"]
        else:
            new_text = f"{new:.{b['dp']}f}"
            old_disp = b["old_text"]
        readings.append({
            "key": b["key"],
            "family": b["family"],
            "family_label": FAM_CN[b["family"]],
            "metric": b["metric"],
            "arm": b["arm"],
            "n_samples": extra.get("n") or extra.get("n_test"),
            "value_new": new,
            "value_new_text": new_text,
            "value_old": b["old"],
            "value_old_text": old_disp,
            "delta": round(delta, 6),
            "tol": TOL,
            "match": match,
            "body_decimal_places": b["dp"],
            "scale": b["scale"],
            "landing": b["landing"],
            "evidence": f"W7_moments/work/recap_{b['family']}.json",
            "aux": extra,
        })

    op = S.op_point()

    # auxiliary: full main-set / big-set operating rows (not part of the 12 gate readings)
    aux_rows = []
    for fam in FAM_ORDER:
        r = rec[fam]
        for arm in ("main", "big"):
            row = r["sets"][arm]
            aux_rows.append({
                "family": fam, "arm": arm, "n_dev": row["n_dev"], "n_test": row["n_test"],
                "far01": row["far01"], "far05": row["far05"],
                "pd01": row["pd01"], "pd05": row["pd05"], "auc": row["auc"],
                "auc_alpha045": row["auc_alpha045"],
            })
    protocol = {
        "interpreter": r"D:\新建文件夹 (3)\python.exe",
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "fs_hz": 512.0,
        "n_record": 2048,
        "edge_frac": 0.10,
        "alpha_provenance_body": 0.6,
        "alpha_deploy": op["alpha"],
        "deployed_op_point": op,
        "seeds": {"score": 20261120, "kurtosis": 20261121},
        "arms": {"main": {"n_dev": 2000, "n_test": 2000},
                 "big": {"n_dev": 10000, "n_test": 10000}},
        "n_moment_batch": 10000,
        "n_bias_pool": 20000,
        "tone": {"f0_hz": 20.0, "amplitude": 1.0},
        "families": FAM_ORDER,
        "threshold_rule": "own-family dev empirical 99%/95% quantile",
        "bias_law": "B(a)=2 sin^2(pi a/2) M(a), white discrete one-sided moment",
    }

    summary = {
        "readings_total": 12,
        "readings_match": n_match,
        "readings_mismatch": 12 - n_match,
        "tol": TOL,
        "verdict_raw": "PASS" if n_match == 12 else "REWORK",
    }

    out = {"work_package": "W7", "issue": "R4.7", "title": "Fourth-moment (kurtosis) consistency, n=10,000",
           "protocol": protocol, "r47": {"readings": readings},
           "aux_main_set_rows": aux_rows, "summary": summary}
    (ROOT / "results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")

    # CSV
    with open(ROOT / "results.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["key", "family", "metric", "arm", "n_samples", "value_new",
                    "value_new_text", "value_old", "value_old_text", "delta", "tol", "match",
                    "landing", "evidence"])
        for r in readings:
            w.writerow([r["key"], r["family"], r["metric"], r["arm"], r["n_samples"],
                        round(r["value_new"], 6), r["value_new_text"], r["value_old"],
                        r["value_old_text"], r["delta"], r["tol"], r["match"],
                        ";".join(r["landing"]), r["evidence"]])

    # manifest
    files = ["results.json", "results.csv", "REPORT.md", "PATCH.md", "RUN_LOG.txt",
             "manifest.json", "gates_result.md"]
    manifest = {
        "work_package": "W7",
        "issue": "R4.7",
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "protocol": protocol,
        "evidence_files": sorted(p.name for p in WORK.glob("recap_*.json")) +
                          sorted(p.name for p in WORK.glob("worker_*.log")),
        "deliverables": files,
        "source_scripts": [p.name for p in (ROOT / "scripts").glob("*.py")],
        "gate": {"id": "G2", "rule": "12/12 readings present in JSON, |delta|<=0.0005, n=10,000 group"},
        "checks": summary,
    }
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    for r in readings:
        print(f"{r['key']:34s} new={r['value_new_text']:>10s} old={r['value_old_text']:>10s} "
              f"delta={r['delta']:.5f} match={r['match']}")


if __name__ == "__main__":
    main()
