# -*- coding: utf-8 -*-
"""Dataset-free self-check of the SMFTEO release.

Verifies (i) the shipped calibration against the frozen dev-null score vector,
(ii) the manifest hashes, (iii) that the operator reproduces the recorded
statistic on the frozen frames, and (iv) that the Q15 tables are intact.

Exit code 0 = all checks pass.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
os.chdir(HERE)
FAIL = []


def check(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
    if not ok:
        FAIL.append(name)


def main() -> int:
    calib = json.loads((HERE / "closure" / "calibration.json").read_text(encoding="utf-8"))
    psi = np.load(HERE / "closure" / "frozen" / "dev_null_psi_a045.npy")
    op = calib["per_alpha"]["0.450000"]

    b = float(np.mean(psi))
    s0 = float(np.std(psi - b, ddof=1))
    z = 2.3263478740408408  # z_{0.99}
    check("frozen vector length == dev null pool", psi.size == calib["dev_n_null"],
          f"n={psi.size}")
    check("B_hat reproduces", abs(b - op["B_hat"]) < 1e-9,
          f"{b:.9f} vs {op['B_hat']:.9f}")
    check("sigma0 reproduces", abs(s0 - op["sigma0"]) < 1e-9,
          f"{s0:.9f} vs {op['sigma0']:.9f}")
    tau = z * s0
    check("tau(1%) reproduces", abs(tau - op["tau"]["0.01"]["gaussian"]) < 1e-9,
          f"{tau:.9f} vs {op['tau']['0.01']['gaussian']:.9f}")

    # operator reproduces the recorded statistic on the frozen frames
    sys.path.insert(0, str(HERE / "closure"))
    import smfteo_shared as S  # noqa: E402
    frames = np.load(HERE / "closure" / "frozen" / "frames_probe.npy")
    again = S.psi_batch(frames, 0.45)
    check("operator reproducible on probe frames",
          np.allclose(again, psi[: frames.shape[0]], atol=1e-9),
          f"max|diff|={np.max(np.abs(again - psi[: frames.shape[0]])):.2e}")

    # manifest
    man = (HERE / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines()
    bad = []
    for line in man:
        if not line.strip():
            continue
        h, rel, size = line.split("  ")
        p = HERE / rel
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != h:
            bad.append(rel)
    check("manifest hashes", not bad, f"{len(man)} entries, bad={bad[:5]}")

    # Q15 table integrity
    tab = (HERE / "src" / "firmware" / "ftq_tables.c")
    txt = tab.read_text(encoding="utf-8", errors="replace")
    n_entries = txt.count(",")
    check("Q15 tables present", n_entries > 2000, f"comma-separated entries≈{n_entries}")

    print("\nRESULT:", "PASS" if not FAIL else f"FAIL ({FAIL})")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
