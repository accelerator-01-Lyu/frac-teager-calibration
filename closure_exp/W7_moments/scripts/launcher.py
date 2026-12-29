# -*- coding: utf-8 -*-
"""W7 launcher: three hidden worker processes, one per family, log-file handshake."""
import pathlib, subprocess, sys, time, os

ROOT = pathlib.Path(__file__).resolve().parent
WORK = ROOT.parent / "work"
WORK.mkdir(parents=True, exist_ok=True)
PY = r"D:\新建文件夹 (3)\python.exe"
FAMS = ["gaussian", "laplace", "compound_gauss"]
CREATE_NO_WINDOW = 0x08000000

procs = []
for fam in FAMS:
    out = open(WORK / f"worker_{fam}.out.log", "w", encoding="utf-8")
    err = open(WORK / f"worker_{fam}.err.log", "w", encoding="utf-8")
    p = subprocess.Popen([PY, str(ROOT / "run_w7_worker.py"), "--family", fam],
                         stdout=out, stderr=err, creationflags=CREATE_NO_WINDOW)
    procs.append((fam, p, out, err))
    print(f"started {fam} pid={p.pid}", flush=True)

for fam, p, out, err in procs:
    rc = p.wait()
    out.close(); err.close()
    print(f"finished {fam} pid={p.pid} rc={rc}", flush=True)

# active worker count guard
active = 0
for fam, p, *_ in procs:
    if p.poll() is None:
        active += 1
print(f"active worker processes: {active}", flush=True)
sys.exit(0 if active == 0 else 1)
