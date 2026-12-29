# -*- coding: utf-8 -*-
import hashlib, json, pathlib, datetime, os

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILES = [
    "results.json", "results.csv", "REPORT.md", "PATCH.md", "RUN_LOG.txt",
    "results/impulsive_raw.json", "results/device_raw.json",
    "results/frame_len_raw.json",
    "scripts/w4_common.py", "scripts/run_impulsive.py", "scripts/run_device.py",
    "scripts/run_frame_len.py", "scripts/reduce.py", "scripts/agg.py",
    "scripts/summary_check.py", "scripts/smoke.py",
]


def sha(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    h.update(p.read_bytes())
    return h.hexdigest()


def main():
    d = json.load(open(ROOT / "results.json", encoding="utf-8"))
    entries = []
    for rel in FILES:
        p = ROOT / rel
        if p.exists():
            entries.append({"path": rel, "bytes": p.stat().st_size,
                            "sha256": sha(p)})
    manifest = {
        "work_package": "W4_robustness",
        "generated_utc": datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "machine": "LAPTOP-1O4KUTOC",
        "seed": 20261228,
        "protocol": d["protocol"],
        "counts": {
            "impulsive": d["impulsive"]["n_conditions"],
            "device": d["device"]["n_conditions"],
            "frame_length": d["frame_length"]["n_settings"],
            "csv_rows": 158,
        },
        "files": entries,
    }
    (ROOT / "manifest.json").write_text(
        json.dumps(manifest, indent=1, default=float), encoding="utf-8")
    print(f"manifest: {len(entries)} files")


if __name__ == "__main__":
    main()
