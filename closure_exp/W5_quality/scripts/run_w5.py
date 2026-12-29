# -*- coding: utf-8 -*-
"""W5 runner: per-utterance frame scores and quality metrics on the L0-L5 ladder.

Multiprocessing Pool (workers <= 4, threads pinned to 1 via w5_common). Writes
shard npz files under work/ so a resumed run skips completed utterances.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import pathlib
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import w5_common as C  # noqa: E402

S = C.S
H = S.H
core = S.core
ALPHA = C.OP["alpha"]
B_HAT = C.OP["B_hat"]
REAL_RNG = core.REAL_RNG_SEED
MAX_ACTIVE = H.MAX_ACTIVE_PER_UTT

WORK = HERE.parent / "work"
WORK.mkdir(parents=True, exist_ok=True)


def score_utterance(utt: dict) -> dict:
    rng = np.random.default_rng(REAL_RNG + int(utt["orig_idx"]))
    s = H.load_audio(utt["path"])
    if len(s) < C.WIN:
        return {"utt_id": utt["utt_id"], "speaker": utt["speaker"], "skip": "short"}

    bg_row = C.ALL_NOISE_ROWS[int(rng.integers(len(C.ALL_NOISE_ROWS)))]
    n_bg = H.read_noise_segment(bg_row["file"], len(s), rng)
    if len(n_bg) < len(s):
        n_bg = np.pad(n_bg, (0, len(s) - len(n_bg)), mode="wrap")
    bab_row = C.BABBLE_ROWS[int(rng.integers(len(C.BABBLE_ROWS)))]
    bab = H.read_noise_segment(bab_row["file"], len(s), rng)
    if len(bab) < len(s):
        bab = np.pad(bab, (0, len(s) - len(bab)), mode="wrap")

    speech_var = float(np.var(s))
    ref_frames = core.frame_signal(s, C.FS)
    act = H.active_mask(ref_frames)

    out = {"utt_id": utt["utt_id"], "speaker": utt["speaker"],
           "orig_idx": int(utt["orig_idx"]), "cells": []}

    for snr in C.SNR_GRID:
        mixed, n_scaled, realized = H.mix_at_snr(s, n_bg, float(snr))
        for tier in C.TIERS:
            h1, h0 = C.degrade(tier, mixed, n_scaled, bab, speech_var)
            h1_fr = core.frame_signal(h1, C.FS)
            h0_fr = core.frame_signal(h0, C.FS)
            h1_idx = np.where(act)[0]
            h1_idx = H._even_pick(h1_idx, MAX_ACTIVE, rng)
            h1_idx = h1_idx[h1_idx < h1_fr.shape[0]]
            h0_idx = H._even_pick(np.arange(h0_fr.shape[0]),
                                  max(h1_idx.size, 1), rng)
            h0_idx = h0_idx[h0_idx < h0_fr.shape[0]]
            psi1 = S.psi_batch(h1_fr[h1_idx], ALPHA) - B_HAT
            psi0 = S.psi_batch(h0_fr[h0_idx], ALPHA) - B_HAT
            q = {
                "stoi": C.stoi_score(s, h1),
                "lsd": C.lsd(s, h1),
                "segsnr": C.seg_snr(s, h1),
            }
            out["cells"].append({
                "snr": float(snr), "tier": tier,
                "z1": psi1.astype(float).tolist(),
                "z0": psi0.astype(float).tolist(),
                "realized_snr": float(realized),
                **q,
            })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0, help="0 = all test utts")
    ap.add_argument("--chunk", type=int, default=120)
    args = ap.parse_args()

    utts = C.inv["test_utterances"]
    if args.limit:
        utts = utts[:args.limit]
    done: set[str] = set()
    for p in WORK.glob("shard_*.npz"):
        try:
            old = np.load(p, allow_pickle=True)["rec"]
            for r in old:
                done.add(r["utt_id"])
        except Exception:
            pass
    todo = [u for u in utts if u["utt_id"] not in done]
    print(f"[W5] total={len(utts)} done={len(utts)-len(todo)} todo={len(todo)} "
          f"workers={args.workers}", flush=True)

    from multiprocessing import Pool
    t0 = time.perf_counter()
    t_start = _dt.datetime.now().isoformat()
    shard_i = 0
    buffer: list[dict] = []
    n_proc = 0
    with Pool(args.workers) as pool:
        for rec in pool.imap_unordered(score_utterance, todo, chunksize=8):
            buffer.append(rec)
            n_proc += 1
            if len(buffer) >= args.chunk:
                _dump(buffer, shard_i)
                shard_i += 1
                buffer = []
            if n_proc % 50 == 0:
                el = time.perf_counter() - t0
                print(f"[W5] processed {n_proc}/{len(todo)} elapsed={el:.1f}s",
                      flush=True)
    if buffer:
        _dump(buffer, shard_i)

    meta = {"started": t_start,
            "finished": _dt.datetime.now().isoformat(),
            "elapsed_sec": round(time.perf_counter() - t0, 2),
            "n_utterances": len(utts), "workers": args.workers}
    (WORK / "run_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(f"[W5] done in {meta['elapsed_sec']}s", flush=True)


def _dump(buffer: list[dict], shard_i: int):
    arr = np.array(buffer, dtype=object)
    np.savez_compressed(WORK / f"shard_{shard_i:04d}.npz", rec=arr)
    print(f"[W5] shard {shard_i} saved ({len(buffer)} utts)", flush=True)


if __name__ == "__main__":
    main()
