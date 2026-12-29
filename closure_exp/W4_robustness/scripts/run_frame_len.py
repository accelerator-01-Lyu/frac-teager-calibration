# -*- coding: utf-8 -*-
"""W4 part 3: frame-length selection sweep (R8.7).

Window lengths {10,16,25,40,50} ms, hop = win/2.5 ms; hop sensitivity at the
25 ms window with hops {5,10,20} ms. Frames, active mask, psi and the dev
threshold are rebuilt for every setting (the 25 ms result is not reused).

For each setting we report FAR/Pd/AUC/d' (deployed + dev recalibrated), the
measured median envelope bandwidth B_a, and the two sides of the Eq. (9)
relative remainder bound:
    |rho| / (sin^2(pi a/2) a^2 w0^{2a})  <=  C_a (B_a / w0)^2,
    C_a = max{1, (2a)^2 / 2}.
"""
from __future__ import annotations

import json
import pathlib
import sys
import time
import multiprocessing as mp

import numpy as np
from scipy import signal as sps

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import w4_common as C  # noqa: E402
import smfteo_shared as S  # noqa: E402
import run_e4_v2 as H  # noqa: E402
from common import smfteo_core as core  # noqa: E402

OUT = HERE.parent / "results"
SEED = 20261228
REF_SNR = 0.0


def envelope_stats(inv, win_ms: float, hop_ms: float, seed: int) -> dict:
    """Utterance-level envelope bandwidth B_a and Eq. (9) bound sides.

    B_a is the 95% power bandwidth of the Hilbert envelope of the full
    utterance; the carrier f0 and the relative remainder |rho|/predicted
    are measured on active frames, then aggregated per utterance. The
    Eq. (9) right side is C_a (B_a / f0)^2, C_a = max{1, (2a)^2/2}.
    """
    rng = np.random.default_rng(seed)
    pair = C.sample_utts(inv, seed=seed)
    alpha = C.ALPHA
    Ba_u, f0_u, left_u, right_u = [], [], [], []
    for pc in pair:
        s = H.load_audio(pc["utt"]["path"])
        env = np.abs(sps.hilbert(s))
        env = env - env.mean()
        nper = min(1024, len(env))
        f, P = sps.welch(env, fs=C.FS, nperseg=nper, window="hann")
        # modulation band: envelope PSD restricted to 0-200 Hz; B_a is the
        # 95% power envelope bandwidth (slow amplitude modulation, Sec. 4.7).
        mod = f <= 200.0
        f_m, P_m = f[mod], P[mod]
        tot_m = float(np.sum(P_m) * (f_m[1] - f_m[0]))
        if tot_m <= 1e-15:
            continue
        cum_m = np.cumsum(P_m) * (f_m[1] - f_m[0])
        k = int(np.searchsorted(cum_m, 0.95 * tot_m))
        Ba = float(f_m[min(k, len(f_m) - 1)])

        cf = core.frame_signal(s, C.FS, win_ms, hop_ms)
        act = H.active_mask(cf)
        idx = H._even_pick(np.where(act)[0], 18, rng)
        f0s, lefts = [], []
        for fr in cf[idx]:
            f0 = H.frame_peak_hz(fr)
            if f0 <= 1.0:
                continue
            a = float(np.sqrt(np.mean(fr ** 2)))
            w0 = 2.0 * np.pi * f0
            pred = (np.sin(np.pi * alpha / 2.0) ** 2) * a ** 2 * w0 ** (2 * alpha)
            psi = float(S.psi_batch(fr[None, :], alpha)[0])
            if pred <= 1e-12:
                continue
            f0s.append(f0)
            lefts.append(abs(psi - pred) / pred)
        if not f0s:
            continue
        f0_med = float(np.median(f0s))
        Ca = max(1.0, (2.0 * alpha) ** 2 / 2.0)
        right = Ca * (Ba / f0_med) ** 2
        Ba_u.append(Ba); f0_u.append(f0_med)
        left_u.append(float(np.median(lefts))); right_u.append(right)
    Ba_u = np.asarray(Ba_u); f0_u = np.asarray(f0_u)
    left_u = np.asarray(left_u); right_u = np.asarray(right_u)
    return {
        "n_utts": int(Ba_u.size),
        "Ba_median_hz": float(np.median(Ba_u)),
        "Ba_p90_hz": float(np.percentile(Ba_u, 90)),
        "f0_median_hz": float(np.median(f0_u)),
        "rel_left_median": float(np.median(left_u)),
        "rel_left_p90": float(np.percentile(left_u, 90)),
        "bound_right_median": float(np.median(right_u)),
        "bound_right_p90": float(np.percentile(right_u, 90)),
        "frac_left_le_right": float(np.mean(left_u <= right_u)),
    }


def worker(spec: dict) -> dict:
    inv = S.load_inventory()
    op = S.op_point()
    pair = C.sample_utts(inv, seed=SEED)
    win, hop = spec["win_ms"], spec["hop_ms"]
    deployed = C.score_condition(inv, pair, REF_SNR, None, None, op,
                                 win, hop, SEED)
    cal = C.dev_recalibrate(inv, None, None, win, hop, seed=SEED)
    recal = C.score_condition(inv, pair, REF_SNR, None, None, cal,
                               win, hop, SEED)
    env = envelope_stats(inv, win, hop, SEED)
    return {
        "id": spec["id"],
        "review_id": "R8.7",
        "family": "frame_length",
        "win_ms": win, "hop_ms": hop,
        "deployed": deployed, "recalibrated": recal,
        "calib_recal": cal, "envelope": env, "n_utt": deployed["n_utt"],
    }


def build_specs() -> list[dict]:
    specs = []
    for win in (10.0, 16.0, 25.0, 40.0, 50.0):
        hop = round(win / 2.5, 3)
        specs.append({"id": f"win{win:g}_hop{hop:g}",
                      "win_ms": win, "hop_ms": hop})
    for hop in (5.0, 20.0):
        specs.append({"id": f"win25_hop{hop:g}",
                      "win_ms": 25.0, "hop_ms": hop})
    return specs


def main() -> None:
    t0 = time.time()
    specs = build_specs()
    OUT.mkdir(parents=True, exist_ok=True)
    with mp.Pool(processes=2) as pool:
        records = pool.map(worker, specs)
    payload = {"work_package": "W4_frame_length", "seed": SEED,
               "ref_snr_db": REF_SNR, "n_conditions": len(records),
               "records": records}
    (OUT / "frame_len_raw.json").write_text(
        json.dumps(payload, indent=1, default=float), encoding="utf-8")
    print(f"frame_len: {len(records)} settings, "
          f"{time.time()-t0:.1f}s -> results/frame_len_raw.json")


if __name__ == "__main__":
    main()
