# -*- coding: utf-8 -*-
"""Unicorn ARM Cortex-M4 instruction-level simulator for the shipped firmware ELF.

Loads the freshly cross-compiled firmware_Os.elf into a Cortex-M4 (Thumb-2)
address map, executes ftq_detect_frame on real Q15 frames, and hooks every
executed instruction: per-frame instruction count, opcode category histogram,
and the returned psi/z/fire. Mnemonic classification is taken from the objdump
disassembly of the same ELF (address -> mnemonic), so the histogram reflects the
actually compiled Thumb-2 body.

Evidence tags: instruction counts and opcode histogram are EXECUTED (Unicorn
emulation of the target binary). Cycle numbers are MODELED (C1-C3 Cortex-M4
issue model, documented in REPORT.md); nothing here is an on-device meter reading.
"""
import os, re, json, subprocess, sys, statistics
import numpy as np
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_PROT_ALL
from unicorn.arm_const import *

HERE = os.path.dirname(os.path.abspath(__file__))
W6 = os.path.dirname(HERE)
FIRM = os.path.join(W6, "firmware")
TOOL = r"D:\SCI_Agent_Workspace\toolchains\xpack-arm-none-eabi-gcc-15.2.1-1.1\bin"

FLASH_BASE = 0x08000000
FLASH_SIZE =  0x80000
SRAM_BASE = 0x20000000
SRAM_SIZE = 0x20000
FRAME_PTR = 0x20001000
PSI_PTR = 0x20001400
Z_PTR = 0x20001404
STACK_TOP = 0x2001FFE0
MAGIC = 0xDEAD0000

CATS = ["ALU", "LDR_STR", "MUL", "BRANCH", "BITOP", "DIVIDE", "OTHER"]

MEM_OPS = {"ldr", "str", "ldrb", "strb", "ldrh", "strh", "ldrsb", "ldrsh",
           "ldrd", "strd", "ldrex", "strex", "ldrd", "strd", "ldrsb", "ldrsh"}
MUL_OPS = {"mul", "mla", "mls", "smull", "smlal", "umull", " umlal",
           "smlabb", "smlatb", "smladb", "smlald", "smul", "smlabb", "uxta"}
BR_OPS = {"b", "b.n", "beq", "bne", "bcs", "bcc", "bmi", "bpl", "bvs", "bvc",
          "bhi", "bls", "bge", "blt", "bhi", "bl", "blx", "bx", "blx",
          "cbz", "cbnz", "bcc", "bcs", "bgt", "ble"}
BIT_OPS = {"lsl", "lsr", "asr", "ror", "uxtb", "uxth", "uxtw", "sxtb", "sxth",
           "sxtw", "bfc", "bfi", "sbfx", "ubfx", "rev", "rev16", "revsh"}
DIV_OPS = {"sdiv", "udiv"}


def classify(mnem):
    m = mnem.strip().lower().replace(".n", "").replace(".w", "")
    m = m.split()[0]
    if m in DIV_OPS:
        return "DIVIDE"
    if m in MUL_OPS:
        return "MUL"
    if m in BR_OPS:
        return "BRANCH"
    if m in MEM_OPS:
        return "LDR_STR"
    if m in BIT_OPS:
        return "BITOP"
    if m in ("stmia", "stmdb", "ldmia", "ldmdb"):
        return "LDR_STR"
    return "ALU"


def parse_objdump(elf):
    obj = os.path.join(TOOL, "arm-none-eabi-objdump.exe")
    out = subprocess.run([obj, "-d", elf], capture_output=True, text=True).stdout
    addr_mnem = {}
    for line in out.splitlines():
        m = re.match(r"\s*([0-9a-f]+):\s+(?:[0-9a-f]{2,8}\s+)+([A-Za-z][A-Za-z0-9.]+)", line)
        if m:
            addr_mnem[int(m.group(1), 16)] = m.group(2)
    return addr_mnem


def parse_categories(elf):
    """addr -> category, resolved once from the objdump mnemonic."""
    mnem = parse_objdump(elf)
    return {a: classify(m) for a, m in mnem.items()}


def load_elf(uc, elf):
    from elftools.elf.elffile import ELFFile
    with open(elf, "rb") as f:
        e = ELFFile(f)
        for seg in e.iter_segments():
            if seg.header["p_type"] != "PT_LOAD":
                continue
            addr = seg.header["p_vaddr"]
    # load sections explicitly
    with open(elf, "rb") as f:
        e = ELFFile(f)
        sym = {}
        for sec in e.iter_sections():
            if sec.header["sh_type"] == "SHT_PROGBITS" and sec.header["sh_size"] > 0:
                addr = sec.header["sh_addr"]
                if addr < FLASH_BASE or addr >= FLASH_BASE + FLASH_SIZE:
                    continue
                data = sec.data()
                uc.mem_write(addr, data)
        s = e.get_section_by_name(".symtab")
        if s:
            for x in s.iter_symbols():
                if x.name:
                    sym[x.name] = x.entry["st_value"]
    return sym


class UniRunner:
    def __init__(self, elf):
        self.elf = elf
        self.objmap = parse_categories(elf)
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.uc.mem_map(FLASH_BASE, FLASH_SIZE, UC_PROT_ALL)
        self.uc.mem_map(SRAM_BASE, SRAM_SIZE, UC_PROT_ALL)
        self.uc.mem_map(MAGIC, 0x1000, UC_PROT_ALL)
        self.sym = load_elf(self.uc, elf)
        self.detect = self.sym["ftq_detect_frame"]  # keep Thumb LSB
        self.per_frame = []
        self.hist = {c: 0 for c in CATS}
        self.total_ins = 0
        self._cur = None
        self._last = 0
        self._stop = False
        self.uc.hook_add(UC_HOOK_CODE, self._hook)

    def _hook(self, uc, addr, size, user):
        self._last = addr
        cat = self.objmap.get(addr, "OTHER")
        self.hist[cat] += 1
        self.total_ins += 1
        if self._cur is not None:
            self._cur["ins"] += 1
            self._cur["hist"][cat] += 1
        if addr == MAGIC:
            self._stop = True
            uc.emu_stop()

    def run_frame(self, frame):
        uc = self.uc
        # reset scratch frame/out/stack (keep Flash intact)
        uc.mem_write(FRAME_PTR, np.array(frame, dtype=np.int16).tobytes())
        uc.mem_write(PSI_PTR, (0).to_bytes(2, "little", signed=True))
        uc.mem_write(Z_PTR, (0).to_bytes(2, "little", signed=True))
        uc.reg_write(UC_ARM_REG_SP, STACK_TOP)
        uc.reg_write(UC_ARM_REG_LR, MAGIC)
        uc.reg_write(UC_ARM_REG_R0, FRAME_PTR)
        uc.reg_write(UC_ARM_REG_R1, 0)  # tau
        uc.reg_write(UC_ARM_REG_R2, PSI_PTR)
        uc.reg_write(UC_ARM_REG_R3, Z_PTR)
        self._cur = {"ins": 0, "hist": {c: 0 for c in CATS}}
        self._stop = False
        try:
            uc.emu_start(self.detect, MAGIC, 0, 10_000_000)
        except Exception as e:
            last = self._last
            raise RuntimeError(f"emu fault at 0x{last:08x}: {e}")
        psi = int.from_bytes(uc.mem_read(PSI_PTR, 2), "little", signed=True)
        z = int.from_bytes(uc.mem_read(Z_PTR, 2), "little", signed=True)
        fire = uc.reg_read(UC_ARM_REG_R0)
        res = {"psi": psi, "z": z, "fire": fire, "ins": self._cur["ins"],
               "hist": dict(self._cur["hist"])}
        self.per_frame.append(res)
        return res


if __name__ == "__main__":
    import csv
    AUD = r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\rev"
    elf = os.path.join(FIRM, "firmware_Os.elf")
    runner = UniRunner(elf)
    rows = list(csv.reader(open(os.path.join(AUD, "rev_bitcompare_v4_inputs.csv"), encoding="utf-8")))
    inputs = [[int(x) for x in r[1:]] for r in rows]
    for k, fr in enumerate(inputs):
        runner.run_frame(fr)
    bad = sum(1 for r in runner.per_frame if r["psi"] is None)
    print("frames", len(runner.per_frame), "total ins", runner.total_ins)
    print("hist", runner.hist)
    ins = [r["ins"] for r in runner.per_frame]
    print("ins median", statistics.median(ins), "min", min(ins), "max", max(ins))
