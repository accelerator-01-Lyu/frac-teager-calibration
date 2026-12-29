# -*- coding: utf-8 -*-
"""W11 B2 chain 1b: cross-compile the v9 firmware (c_impl) for Cortex-M4.
Writes ELF/objects/size/.su into W11/work/build/. W6 firmware/ untouched.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
W11 = os.path.normpath(os.path.join(HERE, ".."))
CIMPL = os.path.join(W11, "c_impl")
OUT = os.path.join(W11, "work", "build")
os.makedirs(OUT, exist_ok=True)

BIN = r"D:\SCI_Agent_Workspace\toolchains\xpack-arm-none-eabi-gcc-15.2.1-1.1\bin"
GCC = os.path.join(BIN, "arm-none-eabi-gcc.exe")
SIZE = os.path.join(BIN, "arm-none-eabi-size.exe")
BASE = ["-mcpu=cortex-m4", "-mthumb", "-std=c99", "-Wall", "-Wextra",
        "-ffreestanding", "-fno-strict-aliasing", "-D", "FTQ_CORTEX_M4",
        "-nostdlib"]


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
    out = {}
    if not os.path.exists(path):
        return out
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^.*?:\d+:\d+:(.*?)\s+(\d+)\s+", line.strip())
        if m:
            out[m.group(1)] = int(m.group(2))
    return out


summary = {"optimizations": {}}
for opt, tag in [("-Os", "Os"), ("-O2", "O2")]:
    objs = []
    stack = {}
    for src in ("ftq_detector.c", "ftq_tables.c"):
        obj = os.path.join(OUT, "%s_%s.o" % (src[:-2], tag))
        cmd = [GCC] + BASE + [opt, "-fstack-usage", "-c",
                              os.path.join(CIMPL, src), "-o", obj]
        rc, o, e = run(cmd, cwd=CIMPL)
        if rc != 0:
            print("COMPILE FAIL", src, opt, e)
            sys.exit(1)
        objs.append(obj)
        stack.update(parse_su(obj.replace(".o", ".su")))
    elf = os.path.join(OUT, "firmware_v7_%s.elf" % tag)
    link = [GCC, "-mcpu=cortex-m4", "-mthumb", opt, "-ffreestanding",
            "-fno-strict-aliasing", "-D", "FTQ_CORTEX_M4", "-nostdlib",
            "-T", os.path.join(CIMPL, "fw.ld")] + objs + \
        ["-o", elf, "-Wl,-e,ftq_detect_frame"]
    rc, o, e = run(link, cwd=CIMPL)
    if rc != 0:
        print("LINK FAIL", opt, e)
        sys.exit(1)
    rc, sa, _ = run([SIZE, "-A", elf])
    secs = parse_size_a(sa)
    flash = secs.get(".text", 0) + secs.get(".rodata", 0) + secs.get(".data", 0)
    static_ram = secs.get(".data", 0) + secs.get(".bss", 0)
    summary["optimizations"][opt] = {
        "elf": elf, "sections": secs, "flash_total": flash,
        "static_ram": static_ram, "stack": stack,
        "stack_max_func": max(stack.values()) if stack else 0,
    }
    print(json.dumps({opt: summary["optimizations"][opt]}, indent=1))

with open(os.path.join(OUT, "footprint_v7.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=1)
print("footprint ->", os.path.join(OUT, "footprint_v7.json"))
