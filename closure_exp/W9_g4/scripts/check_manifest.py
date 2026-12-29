# -*- coding: utf-8 -*-
import json, pathlib
ROOT = pathlib.Path(r"D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4")
m = json.load(open(ROOT / "manifest.json", encoding="utf-8"))
missing = [f["path"] for f in m["files"] if not (ROOT / f["path"]).exists()]
print("missing:", missing)
print("entries:", len(m["files"]))
for f in m["files"]:
    p = ROOT / f["path"]
    if p.exists():
        import hashlib
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h != f["sha256"]:
            print("HASH MISMATCH", f["path"])
print("hash check done")
