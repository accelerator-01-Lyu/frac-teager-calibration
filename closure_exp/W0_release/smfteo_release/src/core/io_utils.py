# -*- coding: utf-8 -*-
"""
Unified result / manifest I/O for SM-FTEO experiments.

Every experiment writes results.csv, results.json and manifest.json next to
its report. The schema is fixed (EXPERIMENT_DESIGN.md §2): seed, parameters,
data version, command, contract-compliance. No number is reported from an
interactive run.
"""

from __future__ import annotations

import json
import pathlib
import platform
import subprocess
import sys
import datetime

import pandas as pd

MANIFEST_SCHEMA_VERSION = "1.0"


def _command_line() -> str:
    return " ".join(sys.argv)


def write_results(out_dir: str | pathlib.Path, experiment: str,
                  rows: list[dict], params: dict, data_version: str,
                  contract_compliance: dict, extra: dict | None = None) -> dict:
    """Write results.csv + results.json and return the manifest dict.

    ``contract_compliance`` must record: shared-core used, same split, same
    threshold rule, same alpha grid, same metric implementation.
    """
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    df = pd.DataFrame(rows)
    csv_path = out / "results.csv"
    json_path = out / "results.json"
    df.to_csv(csv_path, index=False, encoding="utf-8")

    payload = {
        "experiment": experiment,
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "params": params,
        "data_version": data_version,
        "contract_compliance": contract_compliance,
        "rows": rows,
    }
    if extra:
        payload["extra"] = extra
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False, default=str)

    manifest = build_manifest(experiment, params, data_version,
                              contract_compliance, n_rows=len(rows),
                              extra=extra)
    write_manifest(out, manifest)
    return manifest


def build_manifest(experiment: str, params: dict, data_version: str,
                   contract_compliance: dict, n_rows: int,
                   extra: dict | None = None) -> dict:
    """Assemble the manifest record (schema fixed)."""
    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "experiment": experiment,
        "created_utc": datetime.datetime.utcnow().isoformat() + "Z",
        "command": _command_line(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "params": params,
        "data_version": data_version,
        "contract_compliance": contract_compliance,
        "n_rows": int(n_rows),
        "results_files": ["results.csv", "results.json"],
    }
    if extra:
        manifest["extra"] = extra
    return manifest


def write_manifest(out_dir: str | pathlib.Path, manifest: dict) -> pathlib.Path:
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "manifest.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False, default=str)
    return path


def read_json(path: str | pathlib.Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def git_commit() -> str:
    """Best-effort commit hash; returns 'unavailable' outside a repo."""
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except Exception:
        return "unavailable"
