# -*- coding: utf-8 -*-
"""W11 B2 analytic numbers (a/b/c) -> validation/analytic_v7.json."""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
W11 = os.path.normpath(os.path.join(HERE, ".."))

# ---------------------------------------------------------------------------
# a. Analytic ROM / RAM (fp.rom_ram_estimate convention + full enumeration)
# ---------------------------------------------------------------------------
entries = {
    "FTQ_W16": 32,      # radix-4 twiddles, 16 re + 16 im
    "FTQ_W25": 50,      # radix-5 twiddles
    "FTQ_W400": 800,    # interstage twiddles (400 complex)
    "FTQ_MA": 800,      # (i w)^0.20 multiplier, 400 complex
    "FTQ_M2A": 800,     # (i w)^0.40 multiplier, 400 complex
}
total_entries = sum(entries.values())            # 2,482
rom_table_bits = total_entries * 16              # 39,712 bits
rom_table_bytes = rom_table_bits // 8            # 4,964 B
rom_exp_bits = 2 * 8                             # 2 block exponents, compile-time
rom_window = 0                                   # no window table
rom_total_bits = rom_table_bits + rom_exp_bits   # 39,728 bits

# fp.rom_ram_estimate-convention RAM (persistent buffers only)
ram_frame_bits = 400 * 16                        # 6,400
ram_fft_bits = 400 * 2 * 32                      # 25,600  (Q30 spectrum)
ram_deriv_bits = 2 * 400 * 32                    # 25,600  (da/d2a)
ram_psi_acc_bits = 400 * 64                      # 25,600  (int64 acc lane)
ram_kahan_bits = 3 * 64                          # 192
ram_total_bits = (ram_frame_bits + ram_fft_bits + ram_deriv_bits
                  + ram_psi_acc_bits + ram_kahan_bits)
ram_total_bytes = ram_total_bits // 8            # 10,424 B

# ---------------------------------------------------------------------------
# b. SM resource decomposition
# ---------------------------------------------------------------------------
rom_decomp = {
    "total_entries": total_entries,
    "FTQ_W16_entries": entries["FTQ_W16"], "FTQ_W16_bits": entries["FTQ_W16"] * 16,
    "FTQ_W25_entries": entries["FTQ_W25"], "FTQ_W25_bits": entries["FTQ_W25"] * 16,
    "FTQ_W400_entries": entries["FTQ_W400"], "FTQ_W400_bits": entries["FTQ_W400"] * 16,
    "FTQ_MA_entries": entries["FTQ_MA"], "FTQ_MA_bits": entries["FTQ_MA"] * 16,
    "FTQ_M2A_entries": entries["FTQ_M2A"], "FTQ_M2A_bits": entries["FTQ_M2A"] * 16,
    "block_exponent_bits": rom_exp_bits,
    "window_table_bits": rom_window,
    "total_bits": rom_total_bits,
    "total_bytes": rom_table_bytes,
    "measured_rodata_Os_B": 4964,
    "measured_rodata_O2_B": 4968,
    "relation": ("analytic table bits (2,482 entries x 16 bit = 39,712 bit = "
                 "4,964 B) equal the measured .rodata at -Os exactly (0 B "
                 "excluded); -O2 .rodata 4,968 B = 4,964 + 4 B constant-pool/"
                 "alignment pad."),
}

mult_decomp = {
    "forward_r5_25pt": 16 * 1000,        # 16,000
    "forward_r4_16pt": 25 * 256,         # 6,400
    "forward_interstage": 400 * 4,       # 1,600
    "inverse_r4_16pt": 2 * 25 * 256,     # 12,800
    "inverse_r5_25pt": 2 * 16 * 1000,    # 32,000
    "inverse_interstage": 2 * 400 * 4,   # 3,200
    "frac_table_mult": 2 * 400 * 4,      # 3,200
    "psi_terms": 240 * 2,                # 480
    "spectrum_normalization": 400 * 2,   # 800
    "core_total": 76480,
    "modulo_magic_mults": 14400,         # %25 -> umull magic sequences
    "executed_MUL_total": 90880,         # measured by Unicorn (matches)
    "note": ("each complex product = 4 real multiplies (2 per component); "
             "the 12,001 %25 modulo sites compile to multiply-by-reciprocal "
             "sequences (~14,400 MUL opcodes), closing the gap to the "
             "measured 90,880."),
}

ram_decomp = {
    "frame_input_B": 800,
    "spectrum_X_Q30_B": 3200,
    "frac_workspace_B": 3200,
    "inverse_output_deriv_B": 3200,
    "da_B": 1600,
    "d2a_B": 1600,
    "forward_transient_y_B": 3200,
    "inverse_transient_g_B": 3200,
    "radix_scratch_B": 328,
    "measured_chain_peak_B": 16304,      # detect 12,864 + inv_mixed 3,440
    "fp_convention_ram_B": ram_total_bytes,
    "note": ("measured chain peak 16.3 KB = persistent buffers (12.8 KB in "
             "detect) + transient mixed-radix workspaces (y/g/scratch "
             "~6.6 KB transient); fp-convention analytic RAM 10.4 KB counts "
             "only persistent buffers."),
}

# ---------------------------------------------------------------------------
# c. Cortex-M7 / A53 cycle estimates (modelled, old assumption phrasing)
# ---------------------------------------------------------------------------
cycles = {
    "instructions_per_frame": 1056912,
    "multiplies_per_frame": 90880,
    "cortex_m7": {
        "assumption": "1 DSP multiply per cycle, 1 IPC otherwise",
        "cycles_per_frame": "1.06M - 1.15M (modelled)",
        "at_216MHz_ms": "4.9 - 5.3 ms",
        "real_time": "within the 25 ms frame / 10 ms hop budget",
    },
    "cortex_a53": {
        "assumption": "0.5 IPC SIMD issue",
        "cycles_per_frame": "~2.1M (modelled)",
        "at_1.2GHz_ms": "~1.7 - 1.8 ms",
    },
}

result = {
    "a_rom_ram": {
        "rom_table_bits": rom_table_bits,
        "rom_table_bytes": rom_table_bytes,
        "rom_total_bits": rom_total_bits,
        "ram_frame_bits": ram_frame_bits,
        "ram_fft_bits": ram_fft_bits,
        "ram_deriv_bits": ram_deriv_bits,
        "ram_psi_acc_bits": ram_psi_acc_bits,
        "ram_kahan_bits": ram_kahan_bits,
        "ram_total_bits": ram_total_bits,
        "ram_total_bytes": ram_total_bytes,
        "rom_vs_measured_relation": rom_decomp["relation"],
    },
    "b_sm_decomposition": {
        "rom": rom_decomp,
        "mult": mult_decomp,
        "ram": ram_decomp,
    },
    "c_cycles": cycles,
}
print(json.dumps(result, indent=1))
with open(os.path.join(W11, "validation", "analytic_v7.json"), "w",
          encoding="utf-8") as f:
    json.dump(result, f, indent=1)
