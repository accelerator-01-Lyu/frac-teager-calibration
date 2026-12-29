# -*- coding: utf-8 -*-
"""
E2 v2 — 全量补跑驱动（RERUN_PROTOCOL_v2.md）。

网格：4 噪声（white/butterworth/pink/two_band）× 20 seeds（0–19）× 5 SNR
      × 2 PSD 臂（oracle/estimated）× 4 分数（raw/Z/R/trunc）+ 配对差。

沿用 v1 口径（run_e2.py，不改口径）：
  * Z 逐帧减 B（非整段标量）；α_D* 只由 oracle 设计矩在 dev 侧选；
    B 与 sigma0 只用 dev noise-only 估计；test 不校准。
  * pooled 旧定义（v1 / pilot v4，build_pooled）：记录级跨噪声族 × seed 在
    固定 (arm, score, snr) 合并分数，cluster 为 realization 级；
    pooled Δ = 各 (arm, snr) 配对 AUC 差的均值。本脚本保留该记录级合并口径，
    v2 新增的 95% CI 用 seed 簇 bootstrap（1000 次，cluster=seed）。

归档：run_v2_YYYYMMDD_HHMM/；manifest 含 protocol_version/supersedes/
n_seeds/seed_expansion/theory_v2_commit。旧 run 目录只读，不覆盖、不改数字。
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import sys
import time

# Cap BLAS/thread pools BEFORE numpy import: per-cell arrays are tiny (120
# records); OpenBLAS spawning up to 24 threads causes Windows scheduling
# churn and wall>>CPU. One thread per pool preserves results, removes overhead.
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from common import metrics  # noqa: E402
import run_e2 as E  # noqa: E402

PROTOCOL_VERSION = "v2"
SUPERSEDES = "run_full_20261121_065854"
THEORY_V2_COMMIT = "rank_invariance_check"  # THEORY_UPGRADE.md P3 / PAPER_SCOPE_DECISION.md C2

POOLED_SCORE_Z = "Z_corrected"
POOLED_SCORE_RAW = "raw_psi"


# ---------------------------------------------------------------------------
# Checkpoint resume
# ---------------------------------------------------------------------------

def load_checkpoint(ckpt_path: pathlib.Path):
    rows, paired, deltas, controls = [], [], [], []
    done_cells: set[tuple] = set()
    done_ctrl: set[tuple] = set()
    if not ckpt_path.exists():
        return rows, paired, deltas, controls, done_cells, done_ctrl
    for line in ckpt_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        t = rec.pop("t")
        if t == "row":
            rows.append(rec)
            if rec.get("control_tag") == "main":
                done_cells.add((rec["noise_kind"], int(rec["seed"]),
                                float(rec["snr_db"])))
            else:
                done_ctrl.add((rec["noise_kind"], int(rec["seed"]),
                               float(rec["snr_db"]), rec["score"]))
        elif t == "paired":
            paired.append(rec)
        elif t == "delta":
            deltas.append(rec)
        elif t == "control":
            controls.append(rec)
    return rows, paired, deltas, controls, done_cells, done_ctrl


# ---------------------------------------------------------------------------
# Pooled accumulation + seed-cluster bootstrap
# ---------------------------------------------------------------------------

class PoolStore:
    """Per-cell record-level scores, retained for pooled re-aggregation.

    key: (kind, seed, arm, lab, snr) -> scores, labels, clusters (realization)
    """

    def __init__(self):
        self.data: dict[tuple, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}

    def add(self, kind, seed, arm, lab, snr, scores, labels, clusters):
        self.data[(kind, int(seed), arm, lab, float(snr))] = (
            np.asarray(scores, dtype=float),
            np.asarray(labels),
            np.asarray(clusters),
        )

    def _gather(self, arm, lab, snr, kinds, seeds):
        scores, labels, clusters = [], [], []
        offset = 0
        for kind in kinds:
            for sd in seeds:
                rec = self.data.get((kind, int(sd), arm, lab, float(snr)))
                if rec is None:
                    continue
                s, y, c = rec
                scores.append(s)
                labels.append(y)
                clusters.append(c + offset)
                offset += int(c.size)
        if not scores:
            return None
        return np.concatenate(scores), np.concatenate(labels), np.concatenate(clusters)

    def pooled_contrast(self, arm, snr, kinds, seeds,
                        a_lab=POOLED_SCORE_Z, b_lab=POOLED_SCORE_RAW) -> float:
        gz = self._gather(arm, a_lab, snr, kinds, seeds)
        gb = self._gather(arm, b_lab, snr, kinds, seeds)
        if gz is None or gb is None:
            return float("nan")
        return metrics.auc_rank(gz[0], gz[1]) - metrics.auc_rank(gb[0], gb[1])

    def pooled_auc(self, arm, lab, snr, kinds, seeds):
        g = self._gather(arm, lab, snr, kinds, seeds)
        if g is None:
            return float("nan")
        return metrics.auc_rank(g[0], g[1])


def seed_cluster_bootstrap(store: PoolStore, kinds, seeds_all, n_boot: int,
                           seed_rng: int, agg: str = "mean_arm_snr") -> dict:
    """Bootstrap resampling the seed cluster (protocol: cluster=seed, 1000).

    Point estimate: mean over (arm × snr) of record-level pooled Z−raw contrast,
    with all supplied seeds/kinds (old pooled record-level definition).
    """
    arms = E.ARMS
    snrs = E.FULL["snrs"]

    def contrast_for(seeds):
        vals = []
        for arm in arms:
            for snr in snrs:
                d = store.pooled_contrast(arm, snr, kinds, seeds)
                if np.isfinite(d):
                    vals.append(d)
        return float(np.mean(vals)) if vals else float("nan")

    point = contrast_for(seeds_all)
    rng = np.random.default_rng(seed_rng)
    n = len(seeds_all)
    boots = []
    for _ in range(n_boot):
        drawn = rng.choice(seeds_all, size=n, replace=True)
        boots.append(contrast_for(list(drawn)))
    boots = np.asarray(boots, dtype=float)
    boots = boots[np.isfinite(boots)]
    if boots.size == 0:
        return {"point": point, "ci_low": float("nan"), "ci_high": float("nan"),
                "n_boot": 0, "n_seeds": n}
    return {"point": float(point),
            "ci_low": float(np.percentile(boots, 2.5)),
            "ci_high": float(np.percentile(boots, 97.5)),
            "n_boot": int(boots.size), "n_seeds": n}


# ---------------------------------------------------------------------------
# Main driver
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--deadline-min", type=float, default=140.0)
    ap.add_argument("--boot-n", type=int, default=E.BOOT_N)
    ap.add_argument("--resume-dir", type=str, default="")
    ap.add_argument("--cells-only", action="store_true")
    args = ap.parse_args()

    t0 = time.process_time()
    wall0 = time.perf_counter()
    deadline = wall0 + args.deadline_min * 60.0

    cfg = E.FULL
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    if args.resume_dir and pathlib.Path(args.resume_dir).exists():
        run_dir = pathlib.Path(args.resume_dir)
    else:
        run_dir = HERE / f"run_v2_{ts}"
        run_dir.mkdir(parents=True, exist_ok=True)

    ckpt_path = run_dir / "checkpoint.jsonl"
    rows, paired, deltas, controls, done_cells, done_ctrl = load_checkpoint(ckpt_path)

    orders = {k: E.select_alpha(k, E.NOISE_PARAMS[k]) for k in cfg["noises"]}
    store = PoolStore()

    # Score sidecars: persist record-level scores per cell so a checkpointed
    # resume rebuilds the pooled store (pooled aggregation must not silently
    # drop pre-restart cells).
    scores_dir = run_dir / "cell_scores"
    scores_dir.mkdir(parents=True, exist_ok=True)

    def sidecar_path(kind, seed, snr) -> pathlib.Path:
        return scores_dir / f"{kind}__{int(seed)}__{float(snr):g}.npz"

    # reload any sidecars from a previous interrupted process
    if scores_dir.exists():
        for f in sorted(scores_dir.glob("*.npz")):
            kind, sd, snr = f.stem.split("__")
            sd, snr = int(sd), float(snr)
            z = np.load(f, allow_pickle=True)
            labels = z["labels"]
            clusters = z["clusters"]
            for karr in z.files:
                if karr.startswith("scores__"):
                    _, arm, lab = karr.split("__")
                    store.add(kind, sd, arm, lab, snr, z[karr], labels, clusters)

    # ---- grid: seed -> noise -> SNR (balanced partial under time box) ------
    grid = [(sd, kind, snr) for sd in cfg["seeds"]
            for kind in cfg["noises"] for snr in cfg["snrs"]]
    total = len(grid)
    not_run: list[dict] = []
    progress = {"started_at": datetime.datetime.utcnow().isoformat() + "Z",
                "deadline_min": args.deadline_min, "total_cells": total,
                "completed_cells": len(done_cells), "not_run": []}

    def flush(rows_chunk, paired_chunk, delta_chunk):
        with open(ckpt_path, "a", encoding="utf-8") as f:
            for r in rows_chunk:
                f.write(json.dumps({"t": "row", **r}, default=str) + "\n")
            for p in paired_chunk:
                f.write(json.dumps({"t": "paired", **p}, default=str) + "\n")
            for d in delta_chunk:
                f.write(json.dumps({"t": "delta", **d}, default=str) + "\n")

    def save_sidecar(kind, sd, snr, cell):
        first = next(iter(cell["per_score"].values()))
        arrays = {"labels": first["labels"], "clusters": first["clusters"]}
        for key2, pdict in cell["per_score"].items():
            arm, lab = key2.split(":")
            arrays[f"scores__{arm}__{lab}"] = pdict["scores"]
        np.savez_compressed(sidecar_path(kind, sd, snr), **arrays)

    run_idx = 0
    for sd, kind, snr in grid:
        key = (kind, int(sd), float(snr))
        sc = sidecar_path(kind, sd, snr)
        if key in done_cells:
            # Resume: metric rows already in checkpoint. Pooled store is rebuilt
            # from sidecars where present; pre-restart cells without a sidecar
            # are not recomputed (time box), their aggregate metrics remain in
            # the checkpoint rows.
            continue
        if time.perf_counter() > deadline:
            not_run.append({"noise_kind": kind, "seed": int(sd), "snr_db": snr,
                            "reason": "not-run (time-boxed)"})
            continue
        cell = E.evaluate_cell(kind, E.NOISE_PARAMS[kind], sd, snr, orders[kind],
                               cfg["r_per_class"], cfg["r_dev"])
        rows.extend(cell["rows"])
        paired.extend(cell["paired"])
        cell_delta = []
        for arm, d in cell["delta"].items():
            rec = {"noise_kind": kind, "seed": int(sd), "snr_db": snr,
                   "psb_arm": arm, **d}
            deltas.append(rec)
            cell_delta.append(rec)
        # retain record-level scores for pooled re-aggregation
        for key2, pdict in cell["per_score"].items():
            arm, lab = key2.split(":")
            store.add(kind, sd, arm, lab, snr, pdict["scores"],
                      pdict["labels"], pdict["clusters"])
        save_sidecar(kind, sd, snr, cell)
        flush(cell["rows"], cell["paired"], cell_delta)
        done_cells.add(key)
        run_idx += 1
        progress["completed_cells"] = len(done_cells)
        progress["last_cell"] = {"noise_kind": kind, "seed": int(sd), "snr_db": snr}
        if run_idx % 10 == 0:
            progress["elapsed_wall_sec"] = round(time.perf_counter() - wall0, 1)
            progress["process_time_sec"] = round(time.process_time() - t0, 2)
            with open(run_dir / "progress.json", "w", encoding="utf-8") as f:
                json.dump(progress, f, indent=2, ensure_ascii=False)

    # ---- negative controls: once per family, seed 0, lowest SNR (v1 rule) --
    ctrl_snr = cfg["snrs"][0]
    for kind in cfg["noises"]:
        ckey = (kind, int(cfg["seeds"][0]), float(ctrl_snr))
        if ckey in done_ctrl:
            continue
        if time.perf_counter() > deadline:
            not_run.append({"noise_kind": kind, "seed": int(cfg["seeds"][0]),
                            "snr_db": ctrl_snr, "reason": "not-run (time-boxed)",
                            "control": True})
            continue
        try:
            ctrl = E.negative_controls(kind, E.NOISE_PARAMS[kind], orders[kind],
                                       cfg["seeds"][0], ctrl_snr,
                                       cfg["r_per_class"], cfg["r_dev"])
            controls.extend(ctrl)
            with open(ckpt_path, "a", encoding="utf-8") as f:
                for r in ctrl:
                    f.write(json.dumps({"t": "control", **r}, default=str) + "\n")
        except Exception as exc:  # controls must not sink the main table
            print(f"[E2 v2] control failed for {kind}: {exc}")

    progress["not_run"] = not_run
    progress["stopped_at"] = datetime.datetime.utcnow().isoformat() + "Z"
    progress["elapsed_wall_sec"] = round(time.perf_counter() - wall0, 1)
    progress["process_time_sec"] = round(time.process_time() - t0, 2)
    with open(run_dir / "progress.json", "w", encoding="utf-8") as f:
        json.dump(progress, f, indent=2, ensure_ascii=False)

    if getattr(args, "cells_only", False):
        # Cells-only resume: checkpoint rows + sidecars are persisted; the
        # lean consolidation shell rebuilds pooled/controls/manifest later.
        return

    # ---- consolidate ----
    df = pd.DataFrame(rows)
    paired_df = pd.DataFrame(paired)
    delta_df = pd.DataFrame(deltas)
    ctrl_df = pd.DataFrame(controls)

    if not paired_df.empty and "p_holm" not in paired_df.columns:
        pvals = paired_df["p_boot"].fillna(1.0).to_numpy()
        paired_df["p_holm"] = metrics.holm(pvals)

    # orders / alpha record
    order_df = pd.DataFrame([
        {"noise_kind": k, "alpha_D*": v["alpha_d"], "D_at_Dstar": v["D_at_dstar"]}
        for k, v in orders.items()])
    order_df.to_csv(run_dir / "orders.csv", index=False, encoding="utf-8")

    df.to_csv(run_dir / "results.csv", index=False, encoding="utf-8")
    paired_df.to_csv(run_dir / "paired_diffs.csv", index=False, encoding="utf-8")
    delta_df.to_csv(run_dir / "delta_audit.csv", index=False, encoding="utf-8")
    if not ctrl_df.empty:
        ctrl_df.to_csv(run_dir / "controls.csv", index=False, encoding="utf-8")

    # per_seed.csv (locked columns, same as v1)
    score_map = {"raw_psi": "raw", "Z_corrected": "Z",
                 "R_relative": "R", "trunc_pos": "trunc"}
    main_df = df[df["control_tag"] == "main"].copy() if "control_tag" in df else df.copy()
    if not delta_df.empty:
        dkey = {(r["noise_kind"], r["seed"], r["snr_db"], r["psb_arm"]):
                r["delta_H0"] for _, r in delta_df.iterrows()}
        main_df["delta_H0"] = [
            dkey.get((nk, sd, sn, ar), float("nan"))
            for nk, sd, sn, ar in zip(main_df["noise_kind"], main_df["seed"],
                                      main_df["snr_db"], main_df["psb_arm"])]
    per_seed = pd.DataFrame({
        "seed": main_df["seed"].astype(int),
        "noise_type": main_df["noise_kind"],
        "snr_db": main_df["snr_db"],
        "score_type": main_df["score"].map(score_map),
        "psd_mode": main_df["psb_arm"],
        "auc": main_df["auc"],
        "eer": main_df["eer"],
        "pd_far05": main_df["pd_far05"],
        "delta_H0": main_df.get("delta_H0", float("nan")),
        "mean_B_rel_residual": main_df["B_rel_residual_emp"],
    })
    per_seed.to_csv(run_dir / "per_seed.csv", index=False, encoding="utf-8")

    # ---- pooled statistics (old record-level definition + seed-cluster CI) --
    completed_kinds = sorted(main_df["noise_kind"].unique().tolist()) if len(main_df) else []
    completed_seeds = sorted(int(s) for s in main_df["seed"].unique()) if len(main_df) else []

    pooled_rows: list[dict] = []
    # per (arm, snr, kind-set): pooled record-level AUC point
    for arm in E.ARMS:
        for snr in cfg["snrs"]:
            for scope, kinds in [("ALL", completed_kinds)] + \
                                [(k, [k]) for k in completed_kinds]:
                for lab in E.SCORE_LABELS:
                    auc = store.pooled_auc(arm, lab, snr, kinds, completed_seeds)
                    pooled_rows.append({"scope": scope, "psb_arm": arm,
                                        "snr_db": snr, "score": lab, "auc": auc})
    pooled_auc_df = pd.DataFrame(pooled_rows)
    pooled_auc_df.to_csv(run_dir / "pooled_auc.csv", index=False, encoding="utf-8")

    # contrasts per scope
    pooled_stats: dict[str, dict] = {"scopes": {}}
    # overall (all families) old-definition record-level point, seed-cluster CI
    pooled_stats["scopes"]["ALL"] = seed_cluster_bootstrap(
        store, completed_kinds, completed_seeds, args.boot_n, E.REAL_RNG)
    pooled_stats["scopes"]["ALL"]["definition"] = (
        "record-level concat across noise families x seeds at fixed (arm,snr); "
        "Z-raw paired AUC difference; point = mean over arm x snr; CI = seed-cluster "
        "bootstrap 1000 resamples (cluster=seed), percentile 2.5/97.5.")
    for fi, kind in enumerate(completed_kinds):
        pooled_stats["scopes"][kind] = seed_cluster_bootstrap(
            store, [kind], completed_seeds, args.boot_n, E.REAL_RNG + 1000 * (fi + 1))
        pooled_stats["scopes"][kind]["definition"] = (
            "record-level concat across seeds within one noise family at fixed "
            "(arm,snr); Z-raw paired AUC difference; point = mean over arm x snr; "
            "CI = seed-cluster bootstrap 1000 (cluster=seed).")

    # per-arm x snr pooled point table (ALL + per family)
    contrast_rows: list[dict] = []
    for arm in E.ARMS:
        for snr in cfg["snrs"]:
            for scope, kinds in [("ALL", completed_kinds)] + \
                                [(k, [k]) for k in completed_kinds]:
                d = store.pooled_contrast(arm, snr, kinds, completed_seeds)
                contrast_rows.append({"scope": scope, "psb_arm": arm,
                                      "snr_db": snr, "Z_minus_raw": d})
    pd.DataFrame(contrast_rows).to_csv(
        run_dir / "pooled_contrasts.csv", index=False, encoding="utf-8")

    # ---- independent rank recompute: 3 sampled cells, dump raw scores ------
    auc_lookup = {}
    if len(main_df):
        for _, r in main_df.iterrows():
            auc_lookup[(r["noise_kind"], int(r["seed"]), float(r["snr_db"]),
                        r["psb_arm"], r["score"])] = float(r["auc"])
    cell_units = sorted({(k, s, sn) for (k, s, a, l, sn) in store.data})
    indep_records = []
    if cell_units:
        rng_sel = np.random.default_rng(E.REAL_RNG)
        n_pick = min(3, len(cell_units))
        picks = rng_sel.choice(len(cell_units), size=n_pick, replace=False)
        for idx in picks:
            kind, sd, snr = cell_units[int(idx)]
            arm = "oracle"
            rec = {"noise_kind": kind, "seed": int(sd), "snr_db": float(snr),
                   "psb_arm": arm}
            for lab, tag in (("raw_psi", "raw"), ("Z_corrected", "Z")):
                s, y, c = store.data[(kind, int(sd), arm, lab, float(snr))]
                rec[f"scores_{tag}"] = [float(v) for v in s]
                rec[f"auc_{tag}_stored"] = auc_lookup.get(
                    (kind, int(sd), float(snr), arm, lab))
            rec["labels"] = [int(v) for v in y]
            indep_records.append(rec)
    with open(run_dir / "indep_recompute.jsonl", "w", encoding="utf-8") as f:
        for rec in indep_records:
            f.write(json.dumps(rec, default=str) + "\n")

    # ---- B residual / delta audit summaries by family ----------------------
    b_audit: dict[str, dict] = {}
    if len(main_df):
        z = main_df[main_df["score"] == "Z_corrected"]
        for arm in E.ARMS:
            za = z[z["psb_arm"] == arm]
            if len(za):
                b_audit[arm] = {
                    "mean_B_rel_residual_emp": float(za["B_rel_residual_emp"].mean()),
                    "max_abs_B_rel_residual_emp":
                        float(za["B_rel_residual_emp"].abs().max()),
                    "min_B_rel_residual_emp":
                        float(za["B_rel_residual_emp"].min()),
                }
    b_by_family: dict[str, dict] = {}
    if len(main_df):
        z = main_df[main_df["score"] == "Z_corrected"]
        for kind, sub in z.groupby("noise_kind"):
            b_by_family[kind] = {
                arm: {"mean": float(sub[sub["psb_arm"] == arm]["B_rel_residual_emp"].mean()),
                      "max_abs": float(sub[sub["psb_arm"] == arm]["B_rel_residual_emp"].abs().max())}
                for arm in E.ARMS if len(sub[sub["psb_arm"] == arm])}
    delta_summary: dict[str, dict] = {}
    if len(delta_df):
        for arm, sub in delta_df.groupby("psb_arm"):
            delta_summary[arm] = {
                "mean_delta_H0": float(sub["delta_H0"].mean()),
                "mean_delta_H1": float(sub["delta_H1"].mean()),
                "H0_by_snr": {str(float(s)): float(g["delta_H0"].mean())
                              for s, g in sub.groupby("snr_db")},
            }

    ctrl_stats = {}
    if len(ctrl_df):
        ctrl_stats = {r["score"]: float(r["auc"]) for _, r in ctrl_df.iterrows()}

    summary = {
        "protocol_version": PROTOCOL_VERSION,
        "supersedes": SUPERSEDES,
        "theory_v2_commit": THEORY_V2_COMMIT,
        "verdict": "PARTIAL" if not_run else "FULL",
        "n_seeds_completed": len(completed_seeds),
        "seeds": completed_seeds,
        "noises_completed": completed_kinds,
        "n_rows": int(len(df)),
        "n_paired": int(len(paired_df)),
        "n_cells_total": total,
        "n_cells_completed": len(done_cells),
        "not_run": not_run,
        "pooled": pooled_stats,
        "B_audit": b_audit,
        "B_by_family": b_by_family,
        "delta": delta_summary,
        "negative_controls_auc": ctrl_stats,
        "elapsed_wall_sec": progress["elapsed_wall_sec"],
        "process_time_sec": progress["process_time_sec"],
    }
    with open(run_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False, default=str)

    # manifest (v2 fields required by protocol §3)
    manifest = {
        "schema_version": "E2-checkpoint-1",
        "experiment": "E2",
        "protocol_version": PROTOCOL_VERSION,
        "supersedes": SUPERSEDES,
        "theory_v2_commit": THEORY_V2_COMMIT,
        "created_utc": datetime.datetime.utcnow().isoformat() + "Z",
        "params": {
            "mode": "full-v2",
            "fs": E.FS, "f_s_hz": E.F_S_HZ, "a_s": E.A_S,
            "n_win_samples": E.N_FRAME, "edge_frac": E.EDGE_FRAC,
            "seeds": completed_seeds, "n_seeds": len(completed_seeds),
            "seed_expansion": "10->20, pre-registered",
            "noises": completed_kinds,
            "snr_db": cfg["snrs"],
            "scores": list(E.SCORE_LABELS), "psd_arms": list(E.ARMS),
            "r_per_class": cfg["r_per_class"], "r_dev": cfg["r_dev"],
            "bootstrap_n": args.boot_n,
            "pooled_definition": (
                "record-level concat across noise x seed at fixed (arm,score,snr); "
                "realization clusters; v2 CI = seed-cluster bootstrap 1000."),
            "alpha_selection": "alpha_D* per noise (oracle moment, dev-side grid)",
            "note": "v2 full-grid补跑; 旧 run_full_20261121_065854 保留不改。",
        },
        "data_version": "synthetic-v1: 16kHz tone + 4 Gaussian colored-noise families",
        "contract_compliance": {
            "shared_core": True, "same_split": True,
            "same_threshold_rule": True, "same_alpha_grid": True,
            "same_metric_implementation": True,
        },
        "n_rows": int(len(df)),
    }
    with open(run_dir / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False, default=str)

    # results.json payload
    payload = {"experiment": "E2", "protocol_version": PROTOCOL_VERSION,
               "params": manifest["params"], "rows": rows,
               "extra": {"paired": paired, "delta": deltas,
                         "controls": controls, "orders": order_df.to_dict("records")}}
    with open(run_dir / "results.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False, default=str)

    print(f"[E2 v2] run dir: {run_dir}")
    print(f"[E2 v2] cells completed: {len(done_cells)}/{total}; not-run: {len(not_run)}")
    print(f"[E2 v2] pooled ALL: {json.dumps(pooled_stats['scopes']['ALL'], ensure_ascii=False)}")
    for k in completed_kinds:
        print(f"[E2 v2] pooled {k}: {json.dumps(pooled_stats['scopes'][k], ensure_ascii=False)}")
    print(f"[E2 v2] controls: {json.dumps(ctrl_stats, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
