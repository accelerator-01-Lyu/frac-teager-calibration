# -*- coding: utf-8 -*-
"""Build the shared clean null pool and shared H1 (weak-target) pool once,
persist to npz; the three contamination levels load these same pools so the
only difference between levels is the replaced frames (paired design)."""
import argparse, json, os, sys, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w9_common as C

ap = argparse.ArgumentParser()
ap.add_argument('--n-null', type=int, default=20000)
ap.add_argument('--n-h1', type=int, default=5000)
ap.add_argument('--null-seed', type=int, default=2026122801)
ap.add_argument('--target-seed', type=int, default=2026122811)
ap.add_argument('--out', required=True)
args = ap.parse_args()

t0 = time.time()
null = C.draw_null_frames(args.n_null, np.random.default_rng(args.null_seed))
h1, real_snr = C.build_target_pool(args.n_h1, C.SNR_DB, args.target_seed)
os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
np.savez_compressed(args.out, null=null, h1=h1)
meta = {"null_seed": args.null_seed, "target_seed": args.target_seed,
        "n_null": int(null.shape[0]), "n_h1": int(h1.shape[0]),
        "realized_snr_db_mean": real_snr, "wall_s": round(time.time() - t0, 2)}
meta_path = os.path.splitext(args.out)[0] + "_meta.json"
with open(meta_path, "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=2)
print("pools saved", meta)
