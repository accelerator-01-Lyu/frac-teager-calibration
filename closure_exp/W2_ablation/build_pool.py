# -*- coding: utf-8 -*-
"""W2 ablation: build the shared test frame pool and persist per-frame scores.

Protocol (locked by README_BRIEF.md §4):
  * LibriSpeech test-clean 40 speakers, 14 canonical noise classes, 5 SNR.
  * Cell rule identical to E4 (S.build_cell_frames): active H1 frames <=18,
    H0 pure-noise frames same count, even-pick.
  * Per-utterance noise class follows the E4 round-robin assignment
    (orig_idx % 14); one noise realization per utterance reused across SNR.
  * Scores persisted: psi at alpha=1.0 (classical TEO) and alpha=0.45
    (deployed adaptive order), H1 and H0 separately.

Output: sidecars/<utt_id>.npz, then consolidated pool_scores.npz.
Re-run: python build_pool.py
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import sys
import time

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
           "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
SHARED = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\shared")
sys.path.insert(0, str(SHARED))

import smfteo_shared as S  # noqa: E402

SNR_GRID = [-5.0, 0.0, 5.0, 10.0, 15.0]
SEED = 20261121
N_WORKERS = 4
ALPHA_DEPLOY = 0.45
ALPHA_REF = 1.0
SIDECAR_DIR = HERE / "sidecars"


def _noise_row(utt: dict, inv: dict):
    """E4 round-robin class assignment; deterministic row draw."""
    class_names = list(inv["noise_pool"].keys())
    cat = class_names[int(utt["orig_idx"]) % len(class_names)]
    rows = inv["noise_pool"][cat]
    rng = np.random.default_rng(SEED + int(utt["orig_idx"]))
    row = rows[int(rng.integers(len(rows)))]
    return cat, row


def _worker(utt: dict) -> dict:
    """Build one utterance's 5-SNR cells and score both orders."""
    inv = S.load_inventory()
    cat, row = _noise_row(utt, inv)
    seed = SEED + int(utt["orig_idx"])
    h1_psi1, h1_psia, h0_psi1, h0_psia = [], [], [], []
    snrs = []
    realized = []
    for snr in SNR_GRID:
        cell = S.build_cell_frames(utt, row, snr, seed=seed)
        if cell["n_h1"] == 0 or cell["n_h0"] == 0:
            continue
        h1_psi1.append(S.psi_batch(cell["h1_frames"], ALPHA_REF))
        h1_psia.append(S.psi_batch(cell["h1_frames"], ALPHA_DEPLOY))
        h0_psi1.append(S.psi_batch(cell["h0_frames"], ALPHA_REF))
        h0_psia.append(S.psi_batch(cell["h0_frames"], ALPHA_DEPLOY))
        snrs.extend([snr] * cell["n_h1"])
        realized.append(cell["realized_snr_db"])
    if not h1_psia:
        return {"utt_id": utt["utt_id"], "speaker": utt["speaker"],
                "noise_cat": cat, "empty": True}
    h1_psi1 = np.concatenate(h1_psi1)
    h1_psia = np.concatenate(h1_psia)
    h0_psi1 = np.concatenate(h0_psi1)
    h0_psia = np.concatenate(h0_psia)
    rec = {
        "utt_id": utt["utt_id"], "speaker": utt["speaker"],
        "noise_cat": cat, "orig_idx": int(utt["orig_idx"]),
        "snr": np.asarray(snrs, dtype=float),
        "psi1_h1": h1_psi1.astype(np.float64), "psia_h1": h1_psia.astype(np.float64),
        "psi1_h0": h0_psi1.astype(np.float64), "psia_h0": h0_psia.astype(np.float64),
        "realized_snr": np.asarray(realized, dtype=float),
    }
    np.savez_compressed(SIDECAR_DIR / f"{utt['utt_id']}.npz", **rec)
    rec["empty"] = False
    return rec


def main() -> None:
    t0 = time.perf_counter()
    inv = S.load_inventory()
    utts = inv["test_utterances"]
    print(f"[build_pool] {len(utts)} test utterances, {N_WORKERS} workers, "
          f"SNR={SNR_GRID}")

    SIDECAR_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    # Immediate serial fallback if multiprocessing misbehaves; keep the same
    # worker so the single-process path reproduces identical numbers.
    from multiprocessing import Pool
    with Pool(processes=N_WORKERS) as pool:
        for i, rec in enumerate(pool.imap_unordered(_worker, utts, chunksize=8)):
            records.append(rec)
            if (i + 1) % 200 == 0:
                print(f"[build_pool] {i+1}/{len(utts)} utts, "
                      f"{time.perf_counter()-t0:.1f}s")

    # Consolidate
    rows = []
    for rec in records:
        if rec.get("empty"):
            continue
        n1 = rec["psi1_h1"].size
        n0 = rec["psi1_h0"].size
        rows.append({
            "utt_id": rec["utt_id"], "speaker": rec["speaker"],
            "noise_cat": rec["noise_cat"], "orig_idx": rec["orig_idx"],
            "snr_h1": rec["snr"][:n1], "snr_h0": rec["snr"][:n0],
            "psi1_h1": rec["psi1_h1"], "psia_h1": rec["psia_h1"],
            "psi1_h0": rec["psi1_h0"], "psia_h0": rec["psia_h0"],
        })

    def _stack(key):
        return np.concatenate([r[key] for r in rows])

    out = {
        "utt_id": np.concatenate([[r["utt_id"]] * (r["psi1_h1"].size + r["psi1_h0"].size)
                                  for r in rows]),
        "speaker": np.concatenate([[r["speaker"]] * (r["psi1_h1"].size + r["psi1_h0"].size)
                                   for r in rows]),
        "noise_cat": np.concatenate([[r["noise_cat"]] * (r["psi1_h1"].size + r["psi1_h0"].size)
                                     for r in rows]),
        "snr_db": np.concatenate([np.concatenate([r["snr_h1"], r["snr_h0"]])
                                  for r in rows]),
        "label": np.concatenate([np.concatenate([
            np.ones(r["psi1_h1"].size, dtype=int),
            np.zeros(r["psi1_h0"].size, dtype=int)]) for r in rows]),
        "psi1": np.concatenate([np.concatenate([r["psi1_h1"], r["psi1_h0"]])
                                 for r in rows]),
        "psia": np.concatenate([np.concatenate([r["psia_h1"], r["psia_h0"]])
                                 for r in rows]),
    }
    np.savez_compressed(HERE / "pool_scores.npz", **out)
    meta = {
        "n_utterances": len(rows),
        "n_frames": int(out["label"].size),
        "n_h1": int((out["label"] == 1).sum()),
        "n_h0": int((out["label"] == 0).sum()),
        "snr_grid": SNR_GRID,
        "seed": SEED, "alpha_deploy": ALPHA_DEPLOY, "alpha_ref": ALPHA_REF,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
    }
    (HERE / "pool_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(f"[build_pool] done: {meta}")


if __name__ == "__main__":
    main()
