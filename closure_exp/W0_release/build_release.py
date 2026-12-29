# -*- coding: utf-8 -*-
"""Assemble the public release for the SMFTEO closure round.

Builds D:\SCI_Agent_Workspace\15_Closure_Exp\W0_release\smfteo_release\
then zips it and records the content-addressed release identifier (sha256).

Rules enforced here:
  * absolute workstation paths are scrubbed from every shipped .py
  * every shipped .py must byte-compile after the scrub
  * the archive carries MANIFEST.sha256 + CITATION.cff + codemeta.json
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import py_compile
import re
import shutil
import sys
import zipfile

ROOT = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W0_release")
REL = ROOT / "smfteo_release"
CODE_PKG = pathlib.Path(
    r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\submission\code_package.zip")
EXP = pathlib.Path(r"D:\SCI_Agent_Workspace\12_SMFTEO_Proof\experiments")
SHARED = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\shared")

ROOT_PATTERNS = [
    (r"E:[\\/]SCI_Datasets[\\/]SMFTEO", "SMFTEO_DATA_ROOT", "data"),
    (r"D:[\\/]SCI_Agent_Workspace[\\/]12_SMFTEO_Proof[\\/]experiments",
     "SMFTEO_EXP_ROOT", "experiments"),
    (r"D:[\\/]SCI_Agent_Workspace[\\/]13_SMFTEO_Manuscript",
     "SMFTEO_MANUSCRIPT_ROOT", "manuscript"),
    (r"D:[\\/]SCI_Agent_Workspace[\\/]15_Closure_Exp[\\/]shared",
     "SMFTEO_SHARED_ROOT", "closure"),
]


def _rewrite(text, root_pat, env, default):
    for pre in ('r"', '"', "r'", "'"):
        q = pre[-1]
        pat = re.compile(re.escape(pre) + "(" + root_pat + r")([^" + q + r"]*)" + q)
        text = pat.sub(
            lambda m: '(os.environ.get("%s", "%s") + r"%s")' % (env, default, m.group(2)),
            text)
    return text


def scrub(text: str) -> str:
    hit = False
    for root_pat, env, default in ROOT_PATTERNS:
        if re.search(root_pat, text):
            hit = True
        text = _rewrite(text, root_pat, env, default)
    if hit and not re.search(r"^import os\b|^import os$|,\s*os\b|import os  #", text, re.M):
        lines = text.splitlines()
        insert_at = None
        # never place a statement before a __future__ import
        future_end = 0
        for i, ln in enumerate(lines[:60]):
            if ln.startswith("from __future__"):
                future_end = i + 1
        for i, ln in enumerate(lines[future_end:future_end + 100], start=future_end):
            if ln.startswith("import ") or ln.startswith("from "):
                insert_at = i
                break
        if insert_at is None:
            insert_at = future_end
        lines.insert(insert_at, "import os  # injected by release builder")
        text = "\n".join(lines) + ("\n" if text.endswith("\n") else "")
    return text


def copy_scrubbed(src: pathlib.Path, dst: pathlib.Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    txt = src.read_text(encoding="utf-8", errors="replace")
    dst.write_text(scrub(txt), encoding="utf-8")


def main() -> int:
    if REL.exists():
        shutil.rmtree(REL)
    REL.mkdir(parents=True)

    # 1. base package (frozen by the packaging round)
    with zipfile.ZipFile(CODE_PKG) as z:
        z.extractall(REL)

    # 2. benchmark + experiment harnesses that the headline numbers need
    for e in ("E1", "E2", "E3", "E4", "E6", "E7", "E8", "E9"):
        src_dir = EXP / e
        if not src_dir.exists():
            continue
        for f in sorted(src_dir.glob("*.py")):
            if f.name.startswith("debug") or f.name in ("smoke.py", "probe.py"):
                continue
            copy_scrubbed(f, REL / "experiments" / e / f.name)
    for f in sorted((EXP / "common").glob("*.py")):
        copy_scrubbed(f, REL / "experiments" / "common" / f.name)

    # 3. closure round: shared protocol layer + frozen calibration evidence
    (REL / "closure").mkdir(exist_ok=True)
    copy_scrubbed(SHARED / "smfteo_shared.py", REL / "closure" / "smfteo_shared.py")
    shutil.copy2(SHARED / "calibration.json", REL / "closure" / "calibration.json")

    # frozen dev-null psi vector so calibration is checkable without datasets
    import numpy as np
    sys.path.insert(0, str(SHARED))
    import smfteo_shared as S  # noqa: E402
    d = np.load(SHARED / "dev_pool.npz")
    psi = S.psi_batch(d["null"], S.ALPHA_DEPLOY)
    (REL / "closure" / "frozen").mkdir(exist_ok=True)
    np.save(REL / "closure" / "frozen" / "dev_null_psi_a045.npy", psi)
    np.save(REL / "closure" / "frozen" / "frames_probe.npy",
            np.asarray(d["null"][:64], dtype=np.float32))

    # 4. metadata
    (REL / "CITATION.cff").write_text(CITATION, encoding="utf-8")
    (REL / "codemeta.json").write_text(json.dumps(CODEMETA, indent=1), encoding="utf-8")
    (REL / "RELEASE_NOTES.md").write_text(RELEASE_NOTES, encoding="utf-8")
    shutil.copy2(pathlib.Path(__file__).resolve().parent / "verify_release.py",
                 REL / "verify_release.py")

    # 5. byte-compile every shipped python file after the path scrub
    bad = []
    for p in REL.rglob("*.py"):
        try:
            py_compile.compile(str(p), cfile=str(p) + ".pyc", doraise=True)
        except Exception as exc:  # pragma: no cover
            bad.append((str(p.relative_to(REL)), str(exc)[:200]))
        finally:
            pyc = pathlib.Path(str(p) + ".pyc")
            if pyc.exists():
                pyc.unlink()
    (ROOT / "compile_check.json").write_text(
        json.dumps({"n_py": len(list(REL.rglob('*.py'))), "failures": bad}, indent=1),
        encoding="utf-8")
    if bad:
        print("COMPILE FAILURES:", bad)
        return 2

    # 6. manifest
    entries = []
    for p in sorted(REL.rglob("*")):
        if p.is_file():
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            entries.append(f"{h}  {p.relative_to(REL).as_posix()}  {p.stat().st_size}")
    (REL / "MANIFEST.sha256").write_text("\n".join(entries) + "\n", encoding="utf-8")

    # 7. zip + content-addressed identifier
    zip_path = ROOT / "smfteo_release.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(REL.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(REL).as_posix())
    sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    (ROOT / "RELEASE_ID.txt").write_text(
        f"release_id=sha256:{sha}\n"
        f"archive=smfteo_release.zip\n"
        f"bytes={zip_path.stat().st_size}\n"
        f"files={sum(1 for p in REL.rglob('*') if p.is_file())}\n",
        encoding="utf-8")
    print(f"files={len(entries)} bytes={zip_path.stat().st_size} sha256={sha}")
    return 0


CITATION = """cff-version: 1.2.0
message: "If you use this software, please cite the article and this release."
title: "SMFTEO: fractional-order Teager detector with a calibrated null law (reference implementation and experiment harness)"
version: "1.1.0"
date-released: "2026-12-28"
license: MIT
authors:
  - family-names: "Fu"
    given-names: "Jinze"
  - family-names: "Liu"
    given-names: "Haolin"
repository-artifact: "supplementary material of the submission (content-addressed release; see RELEASE_ID.txt)"
preferred-citation:
  type: article
  title: "Order-resolved noise nulls for a fractional Teager detector: calibration, order selection and a zero-training VAD operating point"
  authors:
    - family-names: "Fu"
      given-names: "Jinze"
    - family-names: "Liu"
      given-names: "Haolin"
"""

CODEMETA = {
    "@context": "https://doi.org/10.5063/schema/codemeta-2.0",
    "@type": "SoftwareSourceCode",
    "name": "SMFTEO reference implementation",
    "version": "1.1.0",
    "datePublished": "2026-12-28",
    "license": "https://spdx.org/licenses/MIT",
    "programmingLanguage": ["Python", "C"],
    "runtimePlatform": ["Python 3.10", "Cortex-M (arm-none-eabi-gcc)"],
    "author": [{"@type": "Person", "givenName": "Jinze", "familyName": "Fu"},
               {"@type": "Person", "givenName": "Haolin", "familyName": "Liu"}],
    "description": ("Fractional-order Teager (psi_alpha) detector with an analytic "
                    "null bias law, order-resolved null scaling, dev-only Gaussian "
                    "thresholding, a Q15 fixed-point path with bit-exact comparison, "
                    "and the full experiment harness (E1-E9 plus the closure round)."),
    "referencePublication": "see CITATION.cff preferred-citation",
}

RELEASE_NOTES = """# SMFTEO release 1.1.0 (2026-12-28)

This archive is the public access point for the implementation and the
experiment harness of the manuscript. It is content-addressed: the archive
sha256 in `RELEASE_ID.txt` identifies this exact tree.

## What is in the box

| path | content |
| --- | --- |
| `src/core/` | operator, bias law, metrics, theory module (also mirrored in `experiments/common/`) |
| `src/firmware/` | Q15 fixed-point detector, tables, linker script, Makefile |
| `scripts/` | E0 harness, E1/E2/E6/E9 drivers, firmware table generator |
| `experiments/E*/` | benchmark harnesses: E3 transfer, E4 speaker-independent frame benchmark, E7 resource, E8 transfer, E9 fixed point |
| `closure/` | protocol layer of the closure round (`smfteo_shared.py`), the calibration record, and a frozen dev-null score vector |
| `configs/protocol.json` | locked protocol constants |
| `verify_release.py` | dataset-free self-check (see below) |

## Self-check without the corpora

```
python verify_release.py
```

It re-derives the deployed operating point from `closure/frozen/dev_null_psi_a045.npy`
and asserts it against `closure/calibration.json` (B-hat, sigma0, tau), then
verifies `MANIFEST.sha256`. No audio is needed: the frozen vector is the
dev-null score stream itself, so the calibration is checkable bit for bit.

## Reproducing the headline numbers with data

1. Put LibriSpeech (`dev-clean`, `test-clean`), MS-SNSD and DEMAND under one
   root and export `SMFTEO_DATA_ROOT` (default `./data`).
2. `export SMFTEO_EXP_ROOT=./experiments` and run the driver you need, e.g.
   `python experiments/E4/run_e4_v2.py --mode full --snrs -5 0 5 10 15`.
3. All drivers pin BLAS to one thread and write a fresh `run_<timestamp>/`
   directory; they never overwrite an earlier run.

Third-party corpora are not redistributed: LibriSpeech (CC BY 4.0), MS-SNSD and
DEMAND each carry their own terms; `DATA_LICENSE.md` lists acquisition steps.

## Changes since 1.0.0

* E4 speaker-independent frame benchmark added (was missing from 1.0.0).
* `closure/` protocol layer added: one definition of frame protocol, deployed
  order alpha = 0.45 and dev-only threshold calibration, shared by every
  closure-round experiment.
* Absolute workstation paths removed; dataset and experiment roots are now
  environment variables.
"""


if __name__ == "__main__":
    sys.exit(main())
