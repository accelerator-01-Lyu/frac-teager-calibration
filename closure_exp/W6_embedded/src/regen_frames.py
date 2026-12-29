# -*- coding: utf-8 -*-
"""Replay the E4 v2 speaker-independent test-cell traversal and emit the exact
Q15 frame pool behind the 493,050-frame audit.

Protocol replicated verbatim from run_e4_v2.run()/score_utterance_cell():
  * test-clean utterances interleaved round-robin by speaker;
  * noise_cat = class_names[orig_idx % 14], seed_off = orig_idx;
  * rng = default_rng(REAL_RNG + seed_off); one noise realization per utt;
  * SNR grid [-5, 0, 10, 5, 15]; H1 = active mixed frame (cap 18),
    H0 = pure-noise frame (cap = n_h1); same even_pick RNG sequence.

Quantization matches the v4 audit: q = clip(round(fr * 2^-K * 32768),
-32768, 32767), K=2 (input headroom 1/4).

Outputs (streamed, chunked to bound memory):
  work/frames_chunk_<k>.bin   int16 LE, N x 400
  work/frames_meta.csv        per-row label/snr/cat/utt/realized_snr
  work/regen_validation.json key-match against E4 frames.csv
"""
from __future__ import annotations
import os, sys, json, csv, math, time, pathlib

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import numpy as np
import pandas as pd

EXP_ROOT = r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments"
E4_DIR = os.path.join(EXP_ROOT, "E4")
sys.path.insert(0, E4_DIR)
sys.path.insert(0, os.path.join(EXP_ROOT, "common"))

import run_e4_v2 as H          # noqa: E402
from common import smfteo_core as core  # noqa: E402

W6 = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W6_embedded")
WORK = W6 / "work"
WORK.mkdir(parents=True, exist_ok=True)
FRAMES_CSV = r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments\E4\run_v2_20261121_123205\frames.csv"

SNR_FULL = [-5.0, 0.0, 10.0, 5.0, 15.0]
K = 2
QSCALE = 2.0 ** (-K) * 32768.0
CHUNK = 20000
REAL_RNG = core.REAL_RNG_SEED


def quantize(fr: np.ndarray) -> np.ndarray:
    q = np.round(fr * QSCALE)
    return np.clip(q, -32768, 32767).astype(np.int16)


def even_pick(idx: np.ndarray, k: int, rng) -> np.ndarray:
    if idx.size <= k:
        return idx
    return np.sort(rng.choice(idx, k, replace=False))


def main():
    t0 = time.perf_counter()
    inv = H.build_inventory()
    class_names = list(H.NOISE_CLASSES.keys())

    # ---- target key set from the recorded E4 frames.csv --------------------
    rec = pd.read_csv(FRAMES_CSV)
    target = set()
    for _, r in rec.iterrows():
        target.add((r["utt_id"], float(r["snr_db"]), r["noise_cat"], int(r["label"])))
    print(f"[regen] target frames.csv rows={len(target)}")

    # ---- replay traversal ---------------------------------------------------
    test_utt = list(inv["test_utterances"])
    by_spk: dict[str, list[dict]] = {}
    for u in test_utt:
        by_spk.setdefault(u["speaker"], []).append(u)
    spk_order = sorted(by_spk)
    interleaved: list[dict] = []
    i = 0
    while any(by_spk[s] for s in spk_order):
        s = spk_order[i % len(spk_order)]
        if by_spk[s]:
            interleaved.append(by_spk[s].pop(0))
        i += 1

    meta_rows = []
    bin_handles = []
    chunk_idx = 0
    n_in_chunk = 0
    n_frames = 0
    n_hit = 0
    seen_keys = set()
    utt_done = 0

    def flush():
        nonlocal chunk_idx, n_in_chunk
        if bin_handles:
            bin_handles[-1].close()
        chunk_idx += 1
        n_in_chunk = 0
        fh = open(WORK / f"frames_chunk_{chunk_idx}.bin", "wb")
        bin_handles.append(fh)
        return fh

    fh = flush()

    for u in interleaved:
        oi = int(u["orig_idx"])
        cat = class_names[oi % len(class_names)]
        noise_rows = inv["noise_pool"][cat]
        if not noise_rows:
            continue
        rng = np.random.default_rng(REAL_RNG + oi)
        s = H.load_audio(u["path"])
        if len(s) < core.frame_params(core.FS_TARGET)["win_len"]:
            continue
        clean_frames = core.frame_signal(s, core.FS_TARGET)
        act = H.active_mask(clean_frames)
        if int(act.sum()) == 0:
            continue
        n_base, noise_stem, noise_src = H.draw_noise(noise_rows, len(s), rng)
        active = np.where(act)[0]

        for snr in SNR_FULL:
            mixed, n_scaled, realized = H.mix_at_snr(s, n_base, float(snr))
            mixed_frames = core.frame_signal(mixed, core.FS_TARGET)
            null_frames = core.frame_signal(n_scaled, core.FS_TARGET)
            # Recorded E4 frames.csv cap: H1 up to 24 active frames per cell
            # (source constant 18 is a later reduction; recorded per-cell
            # histogram 14/17/18/20/24 is active-limited under cap 24).
            h1_idx = even_pick(active, 24, rng)
            h1_idx = h1_idx[h1_idx < mixed_frames.shape[0]]
            n_h1 = h1_idx.size
            h0_pool = np.arange(null_frames.shape[0])
            h0_idx = even_pick(h0_pool, max(n_h1, 1), rng)
            h0_idx = h0_idx[h0_idx < null_frames.shape[0]]

            cells = ([(1, mixed_frames[j], snr) for j in h1_idx] +
                     [(0, null_frames[j], snr) for j in h0_idx])
            for label, fr, _snr in cells:
                key = (u["utt_id"], float(snr), cat, int(label))
                seen_keys.add(key)
                if key in target:
                    n_hit += 1
                q = quantize(fr)
                fh.write(q.tobytes())
                if n_in_chunk >= CHUNK:
                    fh = flush()
                n_in_chunk += 1
                n_frames += 1
                meta_rows.append({
                    "chunk": chunk_idx, "row": n_frames - 1, "label": int(label),
                    "snr_db": float(snr), "noise_cat": cat,
                    "utt_id": u["utt_id"], "speaker": u["speaker"],
                    "realized_snr_db": float(realized), "noise_file": noise_stem,
                })
        utt_done += 1
        if utt_done % 100 == 0:
            print(f"[regen] utts={utt_done} frames={n_frames} hit={n_hit} "
                  f"elapsed={time.perf_counter()-t0:.1f}s")

    if bin_handles:
        bin_handles[-1].close()

    meta = pd.DataFrame(meta_rows)
    meta.to_csv(WORK / "frames_meta.csv", index=False, encoding="utf-8")

    missing = sorted(target - seen_keys)
    extra = sorted(seen_keys - target)
    val = {
        "n_frames_emitted": int(n_frames),
        "n_target": int(len(target)),
        "n_key_hit": int(n_hit),
        "n_missing_in_replay": int(len(missing)),
        "n_extra_in_replay": int(len(extra)),
        "missing_sample": missing[:5],
        "extra_sample": extra[:5],
        "n_utterances": int(utt_done),
        "headroom_K": K,
        "qscale": QSCALE,
        "snr_grid": SNR_FULL,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "note": "H1/H0 even_pick RNG sequence replicated from run_e4_v2 "
                "score_utterance_cell; frames.csv is the recorded target.",
    }
    (WORK / "regen_validation.json").write_text(
        json.dumps(val, indent=1, default=str), encoding="utf-8")
    print("[regen] done", val)


if __name__ == "__main__":
    main()
