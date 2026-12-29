# -*- coding: utf-8 -*-
"""W6 step 1: cross-compile the copied firmware sources for Cortex-M4 (-Os/-O2),
record toolchain version, commands, size, map/objdump summary and stack usage.

Everything is built inside the W6 workspace; the manuscript firmware tree is
never written to. Outputs:
  firmware/firmware_Os.elf, firmware/firmware_O2.elf (+ .o, .su)
  work/footprint.json, work/size_report_w6.txt
"""
import hashlib, json, os, re, subprocess, sys, datetime, pathlib

HERE = pathlib.Path(__file__).resolve().parent
FW = HERE.parent / "firmware"
WORK = HERE.parent / "work"
WORK.mkdir(parents=True, exist_ok=True)

BIN = r"D:\SCI_Agent_Workspace\toolchains\xpack-arm-none-eabi-gcc-15.2.1-1.1\bin"
GCC = os.path.join(BIN, "arm-none-eabi-gcc.exe")
SIZE = os.path.join(BIN, "arm-none-eabi-size.exe")
OBJDUMP = os.path.join(BIN, "arm-none-eabi-objdump.exe")
NM = os.path.join(BIN, "arm-none-eabi-nm.exe")

BASE = ["-mcpu=cortex-m4", "-mthumb", "-std=c99", "-Wall", "-Wextra",
        "-ffreestanding", "-fno-strict-aliasing", "-D", "FTQ_CORTEX_M4",
        "-nostdlib"]

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()

def run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr

def parse_size_a(out):
    secs = {}
    for line in out.splitlines():
        m = re.match(r"^\s*(\.text|\.rodata|\.data|\.bss)\s+(\d+)\s+", line)
        if m:
            secs[m.group(1)] = secs.get(m.group(1), 0) + int(m.group(2))
    return secs

def parse_su(path):
    """Return {function: stack_bytes} from -fstack-usage .su files."""
    out = {}
    if not os.path.exists(path):
        return out
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^.*?:\d+:\d+:(.*?)\s+(\d+)\s+", line.strip())
        if m:
            out[m.group(1)] = int(m.group(2))
    return out

log_lines = []
def emit(s):
    print(s, flush=True)
    log_lines.append(s)

t0 = datetime.datetime.now().astimezone().isoformat()
emit(f"=== W6 cross-compile footprint report ===")
emit(f"generated: {t0}")
emit(f"toolchain: {GCC}")

rc, ver, err = run([GCC, "--version"])
toolchain_version = ver.splitlines()[0].strip() if ver else err
emit(f"toolchain_version: {toolchain_version}")

src_hash = {f.name: sha256(str(f)) for f in FW.glob("ftq_*.c")}
src_hash.update({f.name: sha256(str(f)) for f in FW.glob("ftq_*.h")})
emit(f"source_sha256: {json.dumps(src_hash, indent=1)}")

summary = {"work_package": "W6", "generated": t0, "toolchain": GCC,
           "toolchain_version": toolchain_version, "source_sha256": src_hash,
           "optimizations": {}}

for opt, tag in [("-Os", "Os"), ("-O2", "O2")]:
    emit("-" * 70)
    emit(f"optimization: {opt}")
    objs = []
    stack = {}
    for src in ("ftq_detector.c", "ftq_tables.c"):
        obj = str(FW / f"ftq_{src[:-2].split('_')[1]}_{tag}.o")
        # deterministic obj names
        obj = str(FW / f"{src[:-2]}_{tag}.o")
        cmd = [GCC] + BASE + [opt, "-fstack-usage", "-c", str(FW / src), "-o", obj]
        emit("+ " + " ".join(cmd))
        rc, o, e = run(cmd, cwd=str(FW))
        if rc != 0:
            emit("STDERR: " + e)
            raise SystemExit(f"compile failed {src} {opt}")
        objs.append(obj)
        su = obj.replace(".o", ".su")
        stack.update(parse_su(su))

    elf = str(FW / f"firmware_{tag}.elf")
    link = [GCC, "-mcpu=cortex-m4", "-mthumb", opt, "-ffreestanding",
            "-fno-strict-aliasing", "-D", "FTQ_CORTEX_M4", "-nostdlib",
            "-T", "fw.ld"] + objs + ["-o", elf, "-Wl,-e,ftq_detect_frame"]
    emit("+ " + " ".join(link))
    rc, o, e = run(link, cwd=str(FW))
    if rc != 0:
        emit("STDERR: " + e)
        raise SystemExit("link failed")

    rc, sa_obj, _ = run([SIZE, "-A"] + objs)
    emit("--- size -A (objects) ---")
    for l in sa_obj.splitlines():
        emit(l)
    rc, sa_elf, _ = run([SIZE, "-A", elf])
    emit("--- size -A (elf) ---")
    for l in sa_elf.splitlines():
        emit(l)
    rc, sb, _ = run([SIZE, elf])
    emit("--- size Berkeley ---")
    for l in sb.splitlines():
        emit(l)

    sec = parse_size_a(sa_elf)
    flash = sec.get(".text", 0) + sec.get(".rodata", 0) + sec.get(".data", 0)
    static_ram = sec.get(".data", 0) + sec.get(".bss", 0)

    # objdump static instruction histogram per function (static body only)
    rc, dis, _ = run([OBJDUMP, "-d", elf])
    func_static = {}
    cur = None
    INS = re.compile(r"^\s*[0-9a-f]+:\s+(?:[0-9a-f]{2,8}\s+)+([A-Za-z][A-Za-z0-9\.]*)")
    HDR = re.compile(r"^[0-9a-f]+ <([^>]+)>:")
    for line in dis.splitlines():
        m = HDR.match(line)
        if m:
            cur = m.group(1); func_static[cur] = 0; continue
        if INS.match(line) and cur:
            func_static[cur] += 1

    rc, nm_out, _ = run([NM, elf])
    syms = [l for l in nm_out.splitlines() if "ftq_" in l]

    summary["optimizations"][opt] = {
        "elf": os.path.basename(elf),
        "sections": sec,
        "flash_total": flash,
        "static_ram": static_ram,
        "stack_static_per_function": stack,
        "stack_max_func": max(stack.values()) if stack else 0,
        "static_instructions_by_function": func_static,
        "symbols": syms,
        "elf_sha256": sha256(elf),
    }

(WORK / "size_report_w6.txt").write_text("\n".join(log_lines), encoding="utf-8")
(WORK / "footprint.json").write_text(
    json.dumps(summary, indent=1, default=str), encoding="utf-8")
emit(f"\nfootprint.json -> {WORK / 'footprint.json'}")
print(json.dumps({k: {"flash": v["flash_total"], "static_ram": v["static_ram"],
                      "sections": v["sections"]} for k, v in summary["optimizations"].items()}, indent=1))
