# -*- coding: utf-8 -*-
"""Assemble the W6 closure package: results.json, results.csv, manifest.json.

Pulls executed evidence from work/ (Unicorn aggregate, saturation audit,
bounds MC, footprint, equivalence anchor, replay validation) and tags every
number executed / modelled / claimed per the evidence contract.
"""
import json, os, pathlib, hashlib, datetime, shutil, platform
import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
W6 = HERE.parent
WORK = W6 / "work"


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


agg = load(WORK / "unicorn_aggregate.json")
bounds = load(WORK / "bounds.json")
sat = load(WORK / "sat_summary.json")
foot = load(WORK / "footprint.json")
eq = load(WORK / "eq_host_anchor.json")
regen = load(WORK / "regen_validation.json")

# ---- footprint (executed: cross-compiled size + stack usage) --------------
os_ = foot["optimizations"]["-Os"]
o2 = foot["optimizations"]["-O2"]
chain_os = (os_["stack_static_per_function"]["ftq_detect_frame"]
            + os_["stack_static_per_function"]["ftq_frac_deriv"]
            + os_["stack_static_per_function"]["ftq_fft.constprop"])
footprint = {
    "toolchain": foot["toolchain_version"],
    "flash_os_bytes": os_["flash_total"],
    "flash_o2_bytes": o2["flash_total"],
    "text_os_bytes": os_["sections"].get(".text"),
    "text_o2_bytes": o2["sections"].get(".text"),
    "rodata_bytes": os_["sections"].get(".rodata"),
    "static_ram_bytes": os_["static_ram"],
    "stack_per_function_os": os_["stack_static_per_function"],
    "chain_stack_upper_bound_os_bytes": chain_os,
    "stack_max_func_os_bytes": os_["stack_max_func"],
    "evidence": "executed (arm-none-eabi-size -A + -fstack-usage on cross-compiled ELF)",
}

# ---- instruction evidence (G11) ------------------------------------------
iss = {
    "n_frames": agg["n_frames"],
    "frame_pool": "240 frozen v4 frames + 760 stratified regenerated real frames",
    "instruction_stats": agg["instruction_stats"],
    "instruction_by_tag": agg["instruction_by_tag"],
    "opcode_histogram_per_frame": agg["opcode_histogram_per_frame"],
    "opcode_histogram_share": agg["opcode_histogram_share"],
    "cycle_model": agg["cycle_model"],
    "equivalence": agg["equivalence"],
    "footprint": footprint,
    "comparison_to_old_model": agg["comparison_to_old_model"],
    "evidence_tags": {
        "instruction_count": "executed (Unicorn emulation of firmware_Os.elf)",
        "opcode_histogram": "executed (address->mnemonic from objdump of same ELF)",
        "cycles": "modelled (C1-C3 Cortex-M4 issue table; not an on-device meter)",
        "psi_z_fire": "executed vs Python Q15 mirror (line-for-line)",
        "footprint": "executed (cross-compiled size/stack)",
    },
}

# ---- three bounds (G10) ----------------------------------------------------
bounds_out = {
    "rounding": bounds["bound_rounding"],
    "accumulated_quantization": bounds["bound_accumulated_quantization"],
    "saturation": bounds["bound_saturation"],
    "existing_cor10": bounds["existing_cor10"],
    "q15": bounds["q15"],
}

# ---- energy scope (no device-level datum on file) -------------------------
energy = {
    "claimed": False,
    "scope": "Per-frame cost is reported in instructions and modelled cycles only; "
             "no per-frame energy (mJ), current (uA), or voltage (V) figure is derived.",
    "reason": "No device-class, supply voltage, or current-per-MHz datum for the "
              "build target is on file; a mJ/frame number would be an unsupported claim.",
    "evidence": "claimed=false (mirrors audit/rev/rev_cycle_model.json#energy)",
}

results = {
    "work_package": "W6_embedded",
    "generated": datetime.datetime.now().astimezone().isoformat(),
    "platform": {"python": platform.python_version(), "machine": platform.machine()},
    "frame_pool": regen,
    "iss": iss,
    "bounds": bounds_out,
    "energy": energy,
    "source_sha256": foot["source_sha256"],
    "equivalence_anchor": eq,
}

(W6 / "results.json").write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")

# results.csv: per-frame Unicorn record
shutil.copy(WORK / "unicorn_perframe.csv", W6 / "results.csv")

# manifest.json: deliverable file list + sha256 + size
deliverables = ["results.json", "results.csv", "REPORT.md", "PATCH.md",
                "RUN_LOG.txt", "manifest.json"]
files = []
for name in deliverables:
    p = W6 / name
    if p.exists():
        files.append({"file": name, "bytes": p.stat().st_size, "sha256": sha256(p)})
# scripts + evidence work files referenced by results.json
for rel in ["src/assemble_results.py", "src/regen_frames.py", "src/build_batch.py",
            "src/w6_worker.py", "src/w6_aggregate.py", "src/bounds_mc.py",
            "src/audit_det.c", "src/audit_main.c", "src/unicorn_run.py",
            "src/q15replica.py",
            "work/unicorn_aggregate.json", "work/sat_summary.json",
            "work/bounds.json", "work/footprint.json", "work/eq_host_anchor.json",
            "work/regen_validation.json", "work/audit_det_equivalence.json"]:
    p = W6 / rel
    if p.exists():
        files.append({"file": rel, "bytes": p.stat().st_size, "sha256": sha256(p)})

manifest = {
    "work_package": "W6_embedded",
    "generated": results["generated"],
    "deliverables": files,
    "note": "results.json#iss gates G11; results.json#bounds gates G10.",
}
(W6 / "manifest.json").write_text(json.dumps(manifest, indent=1, default=str), encoding="utf-8")

print("results.json bytes", (W6 / "results.json").stat().st_size)
print("results.csv bytes", (W6 / "results.csv").stat().st_size)
print("manifest files", len(files))
print(json.dumps({"iss": iss["instruction_stats"],
                  "sat": bounds_out["saturation"]["output"],
                  "energy": energy["claimed"]}, indent=1, default=str))
