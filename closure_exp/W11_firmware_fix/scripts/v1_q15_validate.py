# -*- coding: utf-8 -*-
"""W11 B1, V1: GO/NO-GO gate. Q15 mirror (q15replica_v7) vs float64
transcription (faithfulness) and vs the V0 structural golden (Q15 noise).

Gates (lead-approved):
  corr(mirror, transcription) >= 0.9999          (transcription faithful)
  std(mirror/2048 - golden) / std(golden) <= 1e-3  (Q15 datapath noise)
Reported on the first 124 frozen frames AND all 240.
"""
import json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
W11 = os.path.normpath(os.path.join(HERE, ".."))
VAL = os.path.join(W11, "validation")
FROZEN = r"D:\SCI_Agent_Workspace\15_Closure_Exp\W6_embedded\work\frozen240.bin"

sys.path.insert(0, HERE)
import q15replica_v7 as Q7  # noqa: E402
import importlib.util

_spec = importlib.util.spec_from_file_location("v0", os.path.join(HERE, "v0_golden_float.py"))
V0 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V0)

DT = 1.0 / 16000.0
ALPHA = 0.20
EDGE = 0.20


def main():
    frames = np.fromfile(FROZEN, dtype="<i2").reshape(-1, 400)
    n_all = frames.shape[0]
    det = Q7.Detector()
    tr = Q7.Transcriber()
    m1t = V0.true_mult(ALPHA)
    m2t = V0.true_mult(2.0 * ALPHA)

    mir, trans, gold = [], [], []
    sat_events = {}
    sat_frames = {}
    for i in range(n_all):
        fr = frames[i]
        cnt = {}
        det.cnt = cnt                       # fresh counters per frame
        mir.append(det.detect(fr.tolist()))
        trans.append(tr.detect(fr.tolist()))
        gold.append(V0.psi_mixed(fr.astype(np.float64) / 8192.0, m1t, m2t))
        for k, v in cnt.items():
            sat_events[k] = sat_events.get(k, 0) + v
            sat_frames[k] = sat_frames.get(k, 0) + (1 if v > 0 else 0)
    det.cnt = {}

    mir = np.array(mir, dtype=float)
    trans = np.array(trans, dtype=float)
    gold = np.array(gold, dtype=float)
    dq = mir / 2048.0                      # Q15 psi -> float psi units

    def report(idx):
        m, t, g = mir[idx], trans[idx], gold[idx]
        dm = m / 2048.0
        delta = dm - g
        sigma = float(g.std())
        corr_mt = float(np.corrcoef(m, t)[0, 1])
        corr_mg = float(np.corrcoef(dm, g)[0, 1])
        return {
            "n": int(len(idx)),
            "corr_mirror_vs_transcription": corr_mt,
            "max_abs_mirror_minus_transcription_lsb": float(np.max(np.abs(m - t))),
            "corr_mirror_vs_golden": corr_mg,
            "delta_std_over_golden_std": float(delta.std() / max(sigma, 1e-300)),
            "delta_rms": float(np.sqrt(np.mean(delta ** 2))),
            "delta_max_abs": float(np.max(np.abs(delta))),
            "per_frame_abs_delta_over_sigma": {
                "median": float(np.median(np.abs(delta) / max(sigma, 1e-300))),
                "p95": float(np.percentile(np.abs(delta) / max(sigma, 1e-300), 95)),
                "max": float(np.max(np.abs(delta) / max(sigma, 1e-300))),
            },
            "golden_psi_std": sigma,
            "gate_corr": bool(corr_mt >= 0.9999),
            "gate_noise": bool(delta.std() / max(sigma, 1e-300) <= 1e-3),
        }

    r124 = report(np.arange(124))
    r240 = report(np.arange(n_all))
    result = {
        "frames_total": int(n_all),
        "frames_124": r124,
        "frames_240": r240,
        "saturation_events": sat_events,
        "saturation_frames": sat_frames,
        "pass": bool(r124["gate_corr"] and r124["gate_noise"]
                     and r240["gate_corr"] and r240["gate_noise"]),
        "mirror_psi_range": [float(mir.min()), float(mir.max())],
        "golden_psi_range": [float(gold.min()), float(gold.max())],
    }
    print(json.dumps(result, indent=1))
    with open(os.path.join(VAL, "v1_result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)


if __name__ == "__main__":
    main()
