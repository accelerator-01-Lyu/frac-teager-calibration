# -*- coding: utf-8 -*-
"""Scan live manuscript text for superseded G4 readings; report file:line."""
import os, re

ROOT = r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript"
EXCLUDE_DIRS = {"out", "scratch", "audit", "_pre_1228", "_pre_1228_round2", ".git", "__pycache__"}
EXTS = {".tex", ".md"}
# old g4 values / phrases
PATTERNS = [
    r"294", r"0\.0665", r"0\.0666", r"0\.0669", r"0\.067\b",
    r"6\.6\\%", r"5\.5\\%", r"1\.4\\%", r"6\.8\\%", r"1\.1\\%",
    r"1\.00053", r"0\.99908", r"scale-mismatch", r"Pd ?1\.0", r"FAR ?0\.0",
]
rx = re.compile("|".join(PATTERNS))
hits = []
for dirpath, dirs, files in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
    for fn in files:
        ext = os.path.splitext(fn)[1]
        if ext not in EXTS:
            continue
        fp = os.path.join(dirpath, fn)
        try:
            for i, line in enumerate(open(fp, encoding="utf-8"), 1):
                if rx.search(line):
                    hits.append((fp.replace(ROOT + "\\", ""), i, line.strip()[:160]))
        except Exception:
            pass
for fp, i, line in hits:
    print(f"{fp}:{i}: {line}")
print("TOTAL", len(hits))
