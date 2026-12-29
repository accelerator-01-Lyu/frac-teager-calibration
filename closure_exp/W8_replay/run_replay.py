# -*- coding: utf-8 -*-
"""
W8 R2.4 replay: three-arm independent replay calibration on the shared dev
noise pool, held-out null pool >= 20,000 frames, DKW self-consistency.

Arms (mapping to persisted revA replay labels):
  transferred   : B / sigma0 / tau from an independent source-class dev draw;
                  threshold reused on target held-out null (no recalibration).
  recalibrated  : B / sigma0 / tau recomputed from a target-class dev draw.
  same_family   : target-class dev draw; nonparametric 1-beta empirical
                  quantile threshold (target-family calibration).

Locked op: alpha=0.45 (deployed shared op), beta=0.01, delta=0.05.
"""
import sys, os, json, math, time, pathlib, argparse
import numpy as np

sys.path.insert(0, r"D:\SCI_Agent_Workspace\15_Closure_Exp\shared")
import smfteo_shared as S  # noqa: E402

PROOF = r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments"
sys.path.insert(0, PROOF)
sys.path.insert(0, os.path.join(PROOF, "E3"))
sys.path.insert(0, os.path.join(PROOF, "E4"))

import common.smfteo_core as core  # noqa: E402
import run_e4_v2 as H  # noqa: E402

OUT = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W8_replay")


def free_mem_gb():
    try:
        import psutil
        return psutil.virtual_memory().available / 1e9
    except Exception:
        return float("nan")


def wilson(k, n, z=1.959964):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / den, (c + h) / den)


def dkw_radius(n, delta, lattice=True):
    """Two-sided DKW half-width: sqrt(ln(2/delta)/(2n)) (+1/n lattice term)."""
    if n <= 0:
        return float("nan")
    r = math.sqrt(math.log(2.0 / delta) / (2.0 * n))
    if lattice:
        r += 1.0 / n
    return r


def frame_pool(rows, need, rng, p):
    """Collect `need` non-overlapping-ish frames from noise rows; shuffled."""
    frames = []
    have = 0
    for row in rows:
        if have >= need:
            break
        try:
            x = H.load_audio(row["file"])
            x = np.asarray(x, dtype=float)
            if x.size < p["win_len"]:
                reps = int(math.ceil(p["win_len"] / x.size))
                x = np.tile(x, reps)[:p["win_len"]]
            fr = core.frame_signal(x, pad=False)
            if fr.shape[0] == 0:
                continue
            frames.append(fr)
            have += fr.shape[0]
        except Exception as exc:
            print("skip", row.get("stem", row["file"]), repr(exc))
    pool = np.vstack(frames)
    idx = rng.permutation(pool.shape[0])
    pool = pool[idx]
    if pool.shape[0] < need:
        reps = int(math.ceil(need / pool.shape[0]))
        pool = np.tile(pool, (reps, 1))[:need]
    else:
        pool = pool[:need]
    return pool


def psi_batch(frames, alpha, chunk=4000):
    out = []
    for i in range(0, frames.shape[0], chunk):
        out.append(H.batch_psi(frames[i:i + chunk], alpha))
    return np.concatenate(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-t", type=int, default=20000)
    ap.add_argument("--n-dev", type=int, default=510)
    ap.add_argument("--alpha", type=float, default=0.45)
    ap.add_argument("--beta", type=float, default=0.01)
    ap.add_argument("--delta", type=float, default=0.05)
    ap.add_argument("--seed", type=int, default=20261228)
    args = ap.parse_args()

    t0 = time.perf_counter()
    print(f"free RAM {free_mem_gb():.1f} GB; n_t={args.n_t} n_dev={args.n_dev}")

    inv = S.load_inventory()
    classes = list(inv["noise_pool"].keys())
    src_classes = classes[:7]
    tgt_classes = classes[7:]
    src_rows = [r for c in src_classes for r in inv["noise_pool"][c]]
    tgt_rows = [r for c in tgt_classes for r in inv["noise_pool"][c]]
    print("source classes:", src_classes)
    print("target classes:", tgt_classes)
    print(f"source rows {len(src_rows)}, target rows {len(tgt_rows)}")

    p = core.frame_params()
    print("frame params:", p)

    rng = np.random.default_rng(args.seed)

    # Source dev draw (transferred arm calibration).
    src_dev = frame_pool(src_rows, args.n_dev, rng, p)
    # Target dev draws: two independent disjoint samples for recal / same-family.
    tgt_dev_need = 2 * args.n_dev
    tgt_dev_all = frame_pool(tgt_rows, tgt_dev_need + args.n_t, rng, p)
    tgt_dev_a = tgt_dev_all[:args.n_dev]
    tgt_dev_b = tgt_dev_all[args.n_dev:2 * args.n_dev]
    tgt_test = tgt_dev_all[2 * args.n_dev:]
    if tgt_test.shape[0] < args.n_t:
        reps = int(math.ceil(args.n_t / tgt_test.shape[0]))
        tgt_test = np.tile(tgt_test, (reps, 1))[:args.n_t]
    else:
        tgt_test = tgt_test[:args.n_t]
    print(f"pool sizes: src_dev {src_dev.shape}, tgt_dev_a {tgt_dev_a.shape}, "
          f"tgt_dev_b {tgt_dev_b.shape}, tgt_test {tgt_test.shape}")

    psi_src = psi_batch(src_dev, args.alpha)
    psi_da = psi_batch(tgt_dev_a, args.alpha)
    psi_db = psi_batch(tgt_dev_b, args.alpha)
    psi_t = psi_batch(tgt_test, args.alpha)
    print(f"psi computed {time.perf_counter()-t0:.1f}s; free RAM {free_mem_gb():.1f} GB")

    z = float(core.stats.norm.ppf(1.0 - args.beta)) if hasattr(core, "stats") else 2.3263479

    def gaussian_calib(dev):
        B = float(np.mean(dev))
        s0 = float(np.std(dev, ddof=1)) if dev.size > 1 else 0.0
        tau = z * s0
        return B, s0, tau

    arms = {}
    # Arm 1: transferred (source dev threshold reused on target).
    B1, s01, tau1 = gaussian_calib(psi_src)
    arms["transferred"] = {"dev": "source-class independent dev draw",
                           "B": B1, "sigma0": s01, "tau": tau1,
                           "rule": "gaussian"}
    # Arm 2: recalibrated (target dev A, Gaussian).
    B2, s02, tau2 = gaussian_calib(psi_da)
    arms["recalibrated"] = {"dev": "target-class dev draw A",
                            "B": B2, "sigma0": s02, "tau": tau2,
                            "rule": "gaussian"}
    # Arm 3: same_family (target dev B, empirical 1-beta quantile).
    B3 = float(np.mean(psi_db))
    s03 = float(np.std(psi_db, ddof=1))
    tau3 = float(np.quantile(psi_db, 1.0 - args.beta))
    arms["same_family"] = {"dev": "target-class dev draw B",
                           "B": B3, "sigma0": s03, "tau": tau3,
                           "rule": "empirical-quantile"}

    n_t = psi_t.shape[0]
    eps_t = dkw_radius(n_t, args.delta)
    eps_t_tight = dkw_radius(n_t, args.delta, lattice=False)

    results = {"meta": {"alpha": args.alpha, "beta": args.beta,
                        "delta": args.delta, "n_test": n_t,
                        "n_dev": args.n_dev, "seed": args.seed,
                        "source_classes": src_classes,
                        "target_classes": tgt_classes,
                        "frame_win": p["win_len"], "frame_hop": p["hop_len"],
                        "free_ram_gb": free_mem_gb(),
                        "elapsed_s": round(time.perf_counter() - t0, 2)},
               "dkw": {"formula": "eps = sqrt(ln(2/delta)/(2n)) + 1/n",
                       "radius_test_n": eps_t,
                       "radius_test_tight": eps_t_tight,
                       "n_required_tight_eps005": math.ceil(
                           math.log(2 / args.delta) / (2 * 0.005 ** 2)),
                       "n_required_corollary_eps01": math.ceil(
                           2 * math.log(2 / args.delta) / 0.01 ** 2)},
               "arms": {}}

    for name, a in arms.items():
        k = int(np.sum(psi_t - a["B"] > a["tau"]))
        far = k / n_t
        lo, hi = wilson(k, n_t)
        diff = abs(far - args.beta)
        verdict = bool(diff <= eps_t)
        results["arms"][name] = {
            "n_null": n_t, "k_false_alarm": k, "far": far,
            "far_percent": round(100 * far, 4),
            "wilson95": [round(100 * lo, 4), round(100 * hi, 4)],
            "B": a["B"], "sigma0": a["sigma0"], "tau": a["tau"],
            "rule": a["rule"], "dev": a["dev"],
            "abs_diff_to_nominal": diff,
            "dkw_radius": eps_t, "within_nominal_eps": verdict,
        }
        print(f"{name:14s} FAR={100*far:6.3f}% [{100*lo:5.2f},{100*hi:5.2f}] "
              f"k={k} |far-b|={diff:.4f} eps={eps_t:.4f} ok={verdict}")

    raw = OUT / "audit_probe" / "replay_raw.json"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print("written", raw)
    print(f"DKW n_required tight eps=0.005: {results['dkw']['n_required_tight_eps005']}; "
          f"corollary eps=0.01: {results['dkw']['n_required_corollary_eps01']}")


if __name__ == "__main__":
    main()
