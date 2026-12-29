"""Patch batch 2: W6 executed-ISS numbers + footprint, W9 g4 rows/caption, W8 frame account.

Every entry is a regex over whitespace-tolerant text; each must match exactly once.
Dry run by default; pass --apply to write.
"""
import re
import sys
from pathlib import Path

ROOT = Path(r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript")
APPLY = "--apply" in sys.argv
LOG = []


def rw(path, pat, new, tag):
    text = path.read_text(encoding="utf-8")
    hits = list(re.finditer(pat, text, re.S))
    if len(hits) != 1:
        LOG.append((tag, path.name, "SKIP matches=%d" % len(hits)))
        return
    LOG.append((tag, path.name, "ok"))
    if APPLY:
        m = hits[0]
        path.write_text(text[: m.start()] + new + text[m.end():], encoding="utf-8")


ABS = ROOT / "sections" / "abstract.tex"
S1 = ROOT / "sections" / "sec1_intro.tex"
S6 = ROOT / "sections" / "sec6_experiments.tex"
S7 = ROOT / "sections" / "sec7_envelope.tex"
S8 = ROOT / "sections" / "sec8_conclusion.tex"
SM = ROOT / "SM" / "sm_se_resources.tex"

# ---------------- footprint numbers (executed build, -Os) ----------------
rw(ABS, r"needs \$6\{,\}740\$ B of flash", "needs $6{,}764$ B of flash", "abs flash")
rw(ABS, r"and a \$4\{,\}128\$ B peak frame", "and a $4{,}136$ B peak frame", "abs stack")

rw(S1, r"occupies \$6\{,\}740\$ B of flash with no static RAM and a \$4\{,\}128\$ B peak\s+stack frame",
   "occupies $6{,}764$ B of flash with no static RAM and a $4{,}136$ B peak\n          stack frame",
   "intro footprint")
rw(S1, r"implementation at \$6\{,\}740\$ B flash and a \$4\{,\}128\$ B peak stack frame",
   "implementation at $6{,}764$ B flash and a $4{,}136$ B peak stack frame",
   "intro table footprint")

# ---------------- sec6 stage-cost row: executed ISS instead of analytical model ----------------
ROW_OLD = (r"Signal path \(FFT, multiplier, iFFT\) & \$O\(N\\log N\)\$ per frame; "
           r"instruction-level cycle model of the cross-compiled build: \$402\{,\}329\$--\$600\{,\}487\$ "
           r"cycles/frame at \$N_\{\\mathrm\{FFT\}\}=512\$ \(\$402\{,\}325\$ instructions, \$32\{,\}624\$ "
           r"multiplies \$=6\.44\$--\$9\.61\\times10\^\{9\}\$ cycles/s of audio\)")
ROW_NEW = ("Signal path (FFT, multiplier, iFFT) & $O(N\\log N)$ per frame; "
           "instruction-set simulation of the cross-compiled build: $516{,}164$ executed "
           "instructions/frame (median, IQR $1$; p95 $516{,}301$), $25{,}232$ of them multiplies, "
           "which a Cortex-M4 issue model places at $516{,}185$--$709{,}965$ modelled cycles/frame "
           "at $N_{\\mathrm{FFT}}=512$")
rw(S6, ROW_OLD, ROW_NEW, "sec6 stage-cost row")

FOOT_OLD = (r"Measured \(primary caliber\): \$6\{,\}740\$ B flash \(\$-Os\$\), \$6\{,\}884\$ B flash "
            r"\(\$-O2\$\), \$0\$ B static RAM, \$4\{,\}128\$ B peak frame, \$6\{,\}216\$ B chain upper bound\.")
FOOT_NEW = ("Measured (primary caliber): $6{,}764$ B flash ($-Os$; $6{,}912$ B at $-O2$), "
            "$0$ B static RAM, $4{,}136$ B peak frame, $6{,}304$ B chain upper bound.")
rw(S6, FOOT_OLD, FOOT_NEW, "sec6 footprint row")

rw(S6, r"the working set is the \$4\{,\}128\$ B frame stack",
   "the working set is the $4{,}136$ B frame stack", "sec6 footprint row tail")

# ---------------- sec7 cycle bracket ----------------
S7_OLD = (r"and by the instruction-level cycle model of the\s+"
          r"cross-compiled build \(\$402\{,\}325\$ instructions per frame, \$32\{,\}624\$\s+"
          r"of them multiplies, giving \$402\{,\}329\$--\$600\{,\}487\$ cycles at\s+"
          r"\$N_\{\\mathrm\{FFT\}\}=512\$\),")
S7_NEW = ("and by the executed-instruction count of the cross-compiled build run on a Thumb-2\n"
          "instruction-set simulator ($516{,}164$ instructions per frame, IQR $1$, $25{,}232$ of\n"
          "them multiplied, which a Cortex-M4 issue model places at $516{,}185$--$709{,}965$\n"
          "modelled cycles at $N_{\\mathrm{FFT}}=512$),")
rw(S7, S7_OLD, S7_NEW, "sec7 cycle bracket")

# ---------------- sec8 conclusion prose ----------------
S8_OLD = (r"measures \$6\.74\$ kB flash \(\.text \$820\$ B \+ \.rodata \$5\{,\}920\$ B, a\s+"
          r"\$2\{,\}960\$-entry Q15 table for the deployed order\), \$0\$ B static RAM, and a\s+"
          r"\$4\{,\}128\$ B peak stack frame \(upper bound \$6\{,\}216\$ B if both callees stack\)\.")
S8_NEW = ("measures $6.76$ kB flash (.text $844$ B + .rodata $5{,}920$ B, a\n"
          "  $2{,}960$-entry Q15 table for the deployed order), $0$ B static RAM, and a\n"
          "  $4{,}136$ B peak stack frame (upper bound $6{,}304$ B if both callees stack).\n"
          "  Executed on a Thumb-2 instruction-set simulator the same binary runs a median\n"
          "  $516{,}164$ instructions per frame (IQR $1$, p95 $516{,}301$, max $516{,}909$ over\n"
          "  $1{,}000$ real frames), which a Cortex-M4 issue model places at\n"
          "  $516{,}185$--$709{,}965$ modelled cycles per frame. No per-frame energy figure is\n"
          "  reported: the build target has no recorded device class, supply voltage or\n"
          "  current-per-MHz datum, so no mJ/frame, $\\mu$A or V number is claimed.")
rw(S8, S8_OLD, S8_NEW, "sec8 footprint prose")

S8_TAB_OLD = (r"Flash \$6\{,\}740\$ B \(\$-Os\$; \$6\{,\}884\$ B at \$-O2\$\): \$\.text\$ \$820\$ B plus\s+"
              r"\$\.rodata\$ \$5\{,\}920\$ B \(\$2\{,\}960\$-entry Q15 table\); static RAM \$0\$ B; single-frame\s+"
              r"peak \$4\{,\}128\$ B; chain upper bound \$6\{,\}216\$ B")
S8_TAB_NEW = ("Flash $6{,}764$ B ($-Os$; $6{,}912$ B at $-O2$): $.text$ $844$ B ($992$ B at $-O2$)\n"
              "  plus $.rodata$ $5{,}920$ B ($2{,}960$-entry Q15 table); static RAM $0$ B;\n"
              "  single-frame peak $4{,}136$ B; chain upper bound $6{,}304$ B")
rw(S8, S8_TAB_OLD, S8_TAB_NEW, "sec8 table footprint")

# ---------------- SM resources table ----------------
rw(SM, r"Instructions per frame & \$402\{,\}325\$ & from opcode histogram \\\\",
   "Executed instructions/frame (ISS) & $516{,}164$ median & IQR $1$; p95 $516{,}301$, max $516{,}909$ \\\\\n"
   "  Static instructions/frame & $402{,}325$ & opcode histogram of the binary \\\\",
   "SM instruction rows")
rw(SM, r"Multiplies per frame & \$32\{,\}624\$ & executed multiply opcodes \\\\",
   "Executed multiplies/frame & $25{,}232$ & simulator multiply opcodes \\\\", "SM multiplies")
rw(SM, r"Cycles per frame, lower & \$402\{,\}329\$ & C2 lower schedule \\\\",
   "Modelled cycles/frame, lower & $516{,}185$ & C2 lower schedule \\\\", "SM cycles lower")
rw(SM, r"Cycles per frame, upper & \$600\{,\}487\$ & C2 upper schedule \\\\",
   "Modelled cycles/frame, upper & $709{,}965$ & C2 upper schedule \\\\", "SM cycles upper")

# ---------------- report ----------------
for tag, name, st in LOG:
    print("| %-28s | %-24s | %s |" % (tag, name, st))
print("\n%s" % ("APPLIED" if APPLY else "DRY RUN (pass --apply to write)"))
