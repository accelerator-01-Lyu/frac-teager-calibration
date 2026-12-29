# -*- coding: utf-8 -*-
"""W11 B2 chain a: Unicorn Cortex-M4 ISS of firmware_v7_Os.elf over the
1000-frame batch (240 frozen + 760 stratified real). Per-frame instruction
count + opcode histogram + psi (vs mirror bit-exact check).
"""
import json, os, re, statistics, subprocess, sys
import numpy as np
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_PROT_ALL
from unicorn.arm_const import *

HERE = os.path.dirname(os.path.abspath(__file__))
W11 = os.path.normpath(os.path.join(HERE, ".."))
ELF = os.path.join(W11, "work", "build", "firmware_v7_Os.elf")
TOOL = r"D:\SCI_Agent_Workspace\toolchains\xpack-arm-none-eabi-gcc-15.2.1-1.1\bin"

FLASH_BASE = 0x08000000
FLASH_SIZE = 0x80000
SRAM_BASE = 0x20000000
SRAM_SIZE = 0x20000
FRAME_PTR = 0x20001000
PSI_PTR = 0x20000000
Z_PTR = 0x20000004
STACK_TOP = 0x2001FFE0
MAGIC = 0xDEAD0000

CATS = ["ALU", "LDR_STR", "MUL", "BRANCH", "BITOP", "DIVIDE", "OTHER"]
MEM_OPS = {"ldr", "str", "ldrb", "strb", "ldrh", "strh", "ldrsb", "ldrsh",
           "ldrd", "strd", "ldrex", "strex"}
MUL_OPS = {"mul", "mla", "mls", "smull", "smlal", "umull", "umlal",
           "smlabb", "smlatb", "smladb", "smlald", "smul", "uxta"}
BR_OPS = {"b", "b.n", "beq", "bne", "bcs", "bcc", "bmi", "bpl", "bvs", "bvc",
          "bhi", "bls", "bge", "blt", "bhi", "bl", "blx", "bx",
          "cbz", "cbnz", "bgt", "ble"}
BIT_OPS = {"lsl", "lsr", "asr", "ror", "uxtb", "uxth", "sxtb", "sxth",
           "bfc", "bfi", "sbfx", "ubfx", "rev", "rev16", "revsh"}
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


def parse_categories(elf):
    out = subprocess.run([os.path.join(TOOL, "arm-none-eabi-objdump.exe"), "-d", elf],
                         capture_output=True, text=True).stdout
    addr_mnem = {}
    for line in out.splitlines():
        m = re.match(r"\s*([0-9a-f]+):\s+(?:[0-9a-f]{2,8}\s+)+([A-Za-z][A-Za-z0-9.]+)", line)
        if m:
            addr_mnem[int(m.group(1), 16)] = m.group(2)
    return {a: classify(m) for a, m in addr_mnem.items()}


def load_elf(uc, elf):
    from elftools.elf.elffile import ELFFile
    with open(elf, "rb") as f:
        e = ELFFile(f)
        sym = {}
        for sec in e.iter_sections():
            if sec.header["sh_type"] == "SHT_PROGBITS" and sec.header["sh_size"] > 0:
                addr = sec.header["sh_addr"]
                if FLASH_BASE <= addr < FLASH_BASE + FLASH_SIZE:
                    uc.mem_write(addr, sec.data())
        s = e.get_section_by_name(".symtab")
        if s:
            for x in s.iter_symbols():
                if x.name:
                    sym[x.name] = x.entry["st_value"]
    return sym


class UniRunner:
    def __init__(self, elf):
        self.objmap = parse_categories(elf)
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.uc.mem_map(FLASH_BASE, FLASH_SIZE, UC_PROT_ALL)
        self.uc.mem_map(SRAM_BASE, SRAM_SIZE, UC_PROT_ALL)
        self.uc.mem_map(MAGIC, 0x1000, UC_PROT_ALL)
        self.sym = load_elf(self.uc, elf)
        self.detect = self.sym["ftq_detect_frame"]
        self.hist = {c: 0 for c in CATS}
        self.total_ins = 0
        self._cur = None
        self._stop = False
        self.uc.hook_add(UC_HOOK_CODE, self._hook)

    def _hook(self, uc, addr, size, user):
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
        uc.mem_write(FRAME_PTR, np.array(frame, dtype=np.int16).tobytes())
        uc.mem_write(PSI_PTR, (0).to_bytes(2, "little", signed=True))
        uc.mem_write(Z_PTR, (0).to_bytes(2, "little", signed=True))
        uc.reg_write(UC_ARM_REG_SP, STACK_TOP)
        uc.reg_write(UC_ARM_REG_LR, MAGIC)
        uc.reg_write(UC_ARM_REG_R0, FRAME_PTR)
        uc.reg_write(UC_ARM_REG_R1, 0)
        uc.reg_write(UC_ARM_REG_R2, PSI_PTR)
        uc.reg_write(UC_ARM_REG_R3, Z_PTR)
        self._cur = {"ins": 0, "hist": {c: 0 for c in CATS}}
        self._stop = False
        uc.emu_start(self.detect, MAGIC, 0, 20_000_000)
        psi = int.from_bytes(uc.mem_read(PSI_PTR, 2), "little", signed=True)
        z = int.from_bytes(uc.mem_read(Z_PTR, 2), "little", signed=True)
        fire = uc.reg_read(UC_ARM_REG_R0)
        return {"psi": psi, "z": z, "fire": fire, "ins": self._cur["ins"],
                "hist": dict(self._cur["hist"])}


def main():
    sys.path.insert(0, os.path.join(W11, "scripts"))
    import q15replica_v7 as Q7

    batch = np.load(os.path.join(W11, "work", "batch_v7.npz"))
    frames = batch["frames"]
    runner = UniRunner(ELF)
    det = Q7.Detector()
    per = []
    for k in range(len(frames)):
        fr = frames[k]
        r = runner.run_frame(fr.tolist())
        m = det.detect(fr.tolist())
        r["mirror_psi"] = int(m)
        r["match"] = int(r["psi"] == m)
        per.append(r)
    ins = [r["ins"] for r in per]
    hist = dict(runner.hist)
    result = {
        "n_frames": len(per),
        "ins": {"median": statistics.median(ins), "min": min(ins),
                "max": max(ins), "p95": float(np.percentile(ins, 95)),
                "mean": float(np.mean(ins))},
        "hist": hist,
        "mismatch_frames": int(sum(1 for r in per if not r["match"])),
        "elf": ELF,
    }
    print(json.dumps(result, indent=1))
    with open(os.path.join(W11, "validation", "b2_unicorn_1000.json"), "w",
              encoding="utf-8") as f:
        json.dump(result, f, indent=1)
    np.savetxt(os.path.join(W11, "work", "unicorn_v7_perframe.csv"),
               np.array([[r["ins"], r["psi"], r["mirror_psi"], r["match"]]
                         for r in per], dtype=np.int64),
               delimiter=",", fmt="%d",
               header="ins,psi,mirror_psi,match", comments="")


if __name__ == "__main__":
    main()
