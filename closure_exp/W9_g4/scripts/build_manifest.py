# -*- coding: utf-8 -*-
"""Build manifest.json: deliverable files, sizes, sha256, seeds."""
import hashlib, json, os, pathlib, datetime

ROOT = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4")
DELIVER = ["results.json", "results.csv", "REPORT.md", "PATCH.md", "RUN_LOG.txt",
           "gates_result.md"]
SCRIPTS = ["scripts/setup_pools.py", "scripts/run_level.py", "scripts/w9_common.py",
           "scripts/merge.py", "scripts/scan_old.py", "scripts/build_manifest.py",
           "scripts/validate.py", "scripts/check_manifest.py",
           "scripts/copy_py310.py",
           "scripts/probe_mixer.py", "scripts/probe_clean.py"]
LOGS = ["results/logs/part_c000.json", "results/logs/part_c001.json",
        "results/logs/part_c010.json", "results/logs/pools_meta.json",
        "results/logs/launcher.log", "results/logs/probe_mixer.json",
        "results/logs/probe_clean.json"]

def sha(p):
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()

entries = []
for rel in DELIVER + SCRIPTS + LOGS:
    p = ROOT / rel
    if p.exists():
        entries.append({"path": rel, "bytes": p.stat().st_size, "sha256": sha(p)})

manifest = {
    "work_package": "W9",
    "review_id": "R4.19",
    "generated_utc": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
    "machine": "LAPTOP-1O4KUTOC, Windows 11 64-bit",
    "interpreter": "W9_g4/py310/python.exe (CPython 3.10.11)",
    "seeds": {"null_pool": 2026122801, "target_pool": 2026122811,
              "contam": {"0": 2026122821, "0.001": 2026122822, "0.01": 2026122823},
              "calibration": 20261121},
    "protocol": {"fs": 16000, "win": 400, "hop": 160, "alpha": 0.45,
                 "n_null_per_level": 20000, "n_h1": 5004, "snr_db": -20.0},
    "files": entries,
}
(ROOT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
print("manifest entries:", len(entries))
