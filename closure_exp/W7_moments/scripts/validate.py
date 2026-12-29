# -*- coding: utf-8 -*-
import json, pathlib
ROOT = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W7_moments")
r = json.loads((ROOT / "results.json").read_text(encoding="utf-8"))
rd = r["r47"]["readings"]
assert len(rd) == 12, len(rd)
keys = [x["key"] for x in rd]
assert len(set(keys)) == 12
for x in rd:
    assert x["value_new"] is not None and x["value_old"] is not None
    assert "landing" in x and x["landing"]
    assert x["tol"] == 0.0005
print("readings:", len(rd))
print("match:", sum(x["match"] for x in rd), "mismatch:", sum(not x["match"] for x in rd))
print("files:", sorted(p.name for p in ROOT.iterdir() if p.is_file()))
# audit report exists
ap = pathlib.Path(r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\verify_1228\RW7_r47_1228.md")
print("audit report lines:", len(ap.read_text(encoding="utf-8").splitlines()))
print("OK")
