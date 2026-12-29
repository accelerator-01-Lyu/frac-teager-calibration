# -*- coding: utf-8 -*-
"""
E1 minimal reproducible pilot cell (one command -> AUC / ROC numbers).

Fixed: one noise, one SNR, seeds 0..3 (minimal pilot set; formal pilot/full
run seeds 0..19 via run_e1.py --mode pilot|full). 40 realizations/class,
40 dev noise-only. Detectors: alpha_D*, alpha_SNR*, classical TEO (alpha=1).
Metrics come from common.metrics; only common is imported.

Usage:
    python experiments/E1/run_pilot.py
    python experiments/E1/run_pilot.py --noise pink --snr 0.0 --seeds 0,1,2,3
"""

from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import sys

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent))

import run_e1 as e1  # noqa: E402
from common import metrics  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--noise", default="white", choices=list(e1.NOISE_PARAMS))
    ap.add_argument("--snr", type=float, default=-5.0)
    ap.add_argument("--seeds", default="0,1,2,3",
                    help="comma-separated seed list (minimal pilot: 0-3)")
    ap.add_argument("--r", type=int, default=40)
    args = ap.parse_args()

    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    params = e1.NOISE_PARAMS[args.noise]
    orders = e1.select_orders(args.noise, params)

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = HERE / f"run_pilot_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[pilot] noise={args.noise} SNR={args.snr} dB seeds={seeds} "
          f"R/class={args.r} N_win={e1.N_WIN} ({e1.N_WIN/e1.FS*1000:.2f} ms)")
    print(f"[pilot] alpha_D*={orders['alpha_d']:.2f}  "
          f"alpha_SNR*={orders['alpha_snr']:.2f}  TEO=1.00")

    all_rows: list[dict] = []
    all_paired: list[dict] = []
    pooled_scores: dict[str, list] = {lab: [] for lab in e1.DETECTOR_LABELS}
    pooled_labels = None

    for seed in seeds:
        cell = e1.evaluate_cell(args.noise, params, seed, args.snr, orders,
                                r_per_class=args.r, r_dev=args.r)
        all_rows.extend(cell["rows"])
        all_paired.extend(cell["paired"])
        for lab in e1.DETECTOR_LABELS:
            pooled_scores[lab].append(cell["per_det"][lab]["scores"])
        pooled_labels = cell["per_det"][e1.DETECTOR_LABELS[0]]["labels"]

    df = pd.DataFrame(all_rows)
    per_seed = e1.build_per_seed(df)
    per_seed.to_csv(out_dir / "per_seed.csv", index=False, encoding="utf-8")

    # Per-seed printout + mean/SD summary
    summary = {"noise": args.noise, "snr_db": args.snr, "seeds": seeds,
               "r_per_class": args.r, "n_win": e1.N_WIN,
               "alpha_D*": orders["alpha_d"],
               "alpha_SNR*": orders["alpha_snr"], "detectors": [],
               "paired": all_paired}

    fig, ax = plt.subplots(figsize=(6, 5))
    for lab in e1.DETECTOR_LABELS:
        sub = df[df["detector"] == lab]
        aucs = sub["auc"].values
        print(f"  {lab:12s} a={sub['alpha'].iloc[0]:.2f} "
              f"AUC mean={aucs.mean():.3f} SD={aucs.std(ddof=1):.3f} "
              f"per-seed={[round(float(a), 3) for a in aucs]}")
        summary["detectors"].append({
            "method": lab, "alpha": float(sub["alpha"].iloc[0]),
            "auc_mean": float(aucs.mean()),
            "auc_sd": float(aucs.std(ddof=1)) if len(aucs) > 1 else 0.0,
            "auc_per_seed": [float(a) for a in aucs],
            "pd_far01_mean": float(sub["pd_far01"].mean()),
            "pd_far05_mean": float(sub["pd_far05"].mean()),
            "dprime_mean": float(sub["dprime"].mean())})
        # pooled ROC
        scores = np.concatenate(pooled_scores[lab])
        labels = np.concatenate([pooled_labels] * len(pooled_scores[lab]))
        far, tpr = metrics._roc(scores, labels)
        ax.plot(far, tpr, label=f"{lab} AUC={metrics.auc_rank(scores, labels):.3f}")

    for p in all_paired:
        print(f"  {p['contrast']:22s} diff={p['diff']:.3f} "
              f"CI=[{p['ci_low']:.3f},{p['ci_high']:.3f}]")

    ax.plot([0, 1], [0, 1], "k--", lw=0.8)
    ax.set_xlabel("FAR"); ax.set_ylabel("P_D")
    ax.set_title(f"E1 pilot ROC — {args.noise} @ {args.snr} dB")
    ax.legend(fontsize=8); ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / f"roc_{args.noise}.png", dpi=150)
    plt.close(fig)

    with open(out_dir / "pilot_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False, default=str)
    print(f"[pilot] artifacts: {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
