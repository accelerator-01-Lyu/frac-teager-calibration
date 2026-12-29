# -*- coding: utf-8 -*-
from elftools.elf.elffile import ELFFile
import os, json
elfp = r"D:\SCI_Agent_Workspace\15_Closure_Exp\W6_embedded\firmware\firmware_Os.elf"
with open(elfp, "rb") as f:
    e = ELFFile(f)
    print("entry", hex(e.header["e_entry"]))
    for sec in e.iter_sections():
        if sec.header["sh_size"] > 0:
            print(sec.name, hex(sec.header["sh_addr"]), sec.header["sh_size"], sec.header["sh_type"])
    print("--- symbols ---")
    sym = e.get_section_by_name(".symtab")
    if sym:
        for s in sym.iter_symbols():
            if s.name:
                print(s.name, hex(s.entry["st_value"]), s.entry["st_size"], s.entry["st_info"]["type"])
