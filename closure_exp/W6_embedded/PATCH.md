# PATCH — W6 嵌入式实测（仅正文/答复信拟改文本；源文件未改）

每条主张后标注证据落点与档位：**[executed]** 目标 ELF/同源主机件实跑；**[modelled]** Cortex-M4 发行期模型换算；**[claimed]** 不主张。证据键对应 `results.json`。

## 1. R2.6 — 时序 / 内存 / 能耗 / 选择成本（Sec.7 `sec7_envelope.tex` L238-255；Sec.8 `sec8_conclusion.tex` L49-52, L91-94；Table `tab:validation-level`）

### 1.1 拟替换资源段（Sec.8 L49-52）

> The cross-compiled Cortex-M4 build (`-Os`, GCC 15.2.1), executed instruction-by-instruction on an instruction-set simulator of the target Thumb-2 binary, measures a median **516,164** instructions per frame (IQR 1, p95 516,301, max 516,909 over 1,000 real frames) [executed; `results.json#iss.instruction_stats`], with the opcode histogram 44.8% ALU, 33.6% load/store, 4.9% multiply, 13.1% branch, 3.5% bit-operation, 28 divide per frame [executed; `results.json#iss.opcode_histogram_per_frame`]. The C1–C3 Cortex-M4 issue model places the modelled envelope at **516,185–709,965 cycles/frame** [modelled; `results.json#iss.cycle_model`]. The measured footprint is 6,764 B flash (`-Os`; 6,912 B at `-O2`: .text 844/992 B + .rodata 5,920 B), 0 B static RAM, 4,136 B peak frame stack, 6,304 B chain upper bound [executed; `results.json#iss.footprint`].

### 1.2 拟替换 Table `tab:validation-level` 周期模型行（L96-97）

> Cycle model (C1–C3) — instruction histogram measured on the cross-compiled target binary (Unicorn emulation of `firmware_Os.elf`), Cortex-M4 issue table, 516,185–709,965 modelled cycles/frame; 0 output-saturation events on the 628,580-frame real replay pool [executed histogram / modelled cycles; `results.json#iss`, `results.json#bounds.saturation`].

### 1.3 能耗边界（新增一句，Sec.7/ Sec.8 资源段末）

> No per-frame energy figure is reported: the build target has no recorded device class, supply voltage, or current-per-MHz datum, so the per-frame cost is stated in instructions and modelled cycles only; no mJ/frame, µA, or V number is claimed [claimed=false; `results.json#energy`].

### 1.4 与旧解析包络的差异（答复信 R2.6 补充）

> The earlier analytical count of 402,325 instructions and the 402,329–600,487-cycle envelope were source-level loop-iteration estimates. The simulator-executed histogram raises the median to 516,164 instructions/frame: the compiled loop-control overhead (index increment, bounds compare, taken branches), stack spill/reload of the 512-point complex work arrays, and the three FFT call prologues were not charged in the source-level estimate. The measured multiply count (25,232/frame) is below the earlier 32,624 estimate; both cycle bounds remain a modelled envelope, not an on-device timing reading [executed instruction counts / modelled cycles; `results.json#iss.comparison_to_old_model`].

## 2. R4.13 — 定点 FAR 误差界：圆化 / 累积量化 / 饱和（Sec.5.6 `cor:q15` L398-418；App. S-C）

### 2.1 拟在 Cor.10 后补三项显式界

> The Q15 budget decomposes into three explicit worst-case bounds (LSB = 2^-15 normalized):
>
> **(i) Rounding.** Each Q15×Q15 half-up product carries a per-operator residual |e| ≤ 2^-16 normalized (0.5 LSB); an n=10^6 Monte Carlo over random Q15 pairs gives max |e| = 0.5 LSB, mean 0.250 LSB, p99.9 = 0.4996 LSB [executed MC; `results.json#bounds.rounding`].
>
> **(ii) Accumulated quantization.** For the interior mean over N=240 samples, the worst-case bias is |Δψ| ≤ 0.5 LSB = 2^-16 normalized, with RMS ≤ 0.5/√240 = 0.0323 LSB = 9.85×10^-7 normalized; the n=10^6 Monte Carlo gives max |Δψ| = 0.0912 LSB, std 0.0187 LSB, p99.9 = 0.0612 LSB [analytic + executed MC; `results.json#bounds.accumulated_quantization`].
>
> **(iii) Saturation.** On the 628,580-frame real replay pool (covering all 493,050 recorded test cells), the output statistic never saturates: 0 output clamps, max |ψ|/32767 = 0.3811 (headroom ≥ 2.62×), and zero decision disagreements between the saturated and unsaturated lanes. Internal FFT butterfly and multiplier-bin clamps occur in 25.21% and 4.14×10^-5 of frames respectively, but do not flip a decision [executed clamp counts; `results.json#bounds.saturation`].
>
> These split the two relative channels (εσ, εB) folded into the existing |ΔFAR| ≤ 2.7055×10^-6 bound; the Cor.10 figure remains the operating-point first-order FAR statement.

## 3. R4.14 / R7.5 — 平台验证替代件（答复信 R4.14、R7.5）

> The fixed-point path was validated without a physical Cortex-M4 board through a three-way bit-exact chain: (a) the shipped detector source cross-compiled for the target and run on a host MinGW build; (b) a line-for-line Python Q15 mirror; (c) the same cross-compiled `firmware_Os.elf` executed on an Unicorn Thumb-2 instruction-set simulator. On the 240 frozen frames the host build and mirror agree on psi/z/fire with 0 mismatches; the simulator and mirror agree on 1,000/1,000 frames with abs_err_lsb = 0 [executed; `results.json#iss.equivalence`, `results.json#equivalence_anchor`]. The footprint (flash, static RAM, stack high-water) is measured from the cross-compiled ELF; the cycle envelope is a modelled Cortex-M4 issue table, not an on-device measurement. This substitute covers functional equivalence and resource footprint; silicon timing, interrupt latency, and current draw remain out of scope and are not claimed [executed equivalence/footprint; modelled cycles; claimed=false energy; `results.json#iss.footprint`, `results.json#energy`].

## 4. 数字一致性待办（PATCH 落地前核对）

- Sec.8 L50/L92 flash `.text` 820 → 844（-Os）/ 992（-O2）；flash 6,740→6,764、6,884→6,912；栈 4,128→4,136；链 6,216→6,304（`results.json#iss.footprint`）。
- Sec.7 L250 解析 402,325 指令 / 32,624 乘法 → 实测 516,164 指令 / 25,232 乘法；周期包络 402,329–600,487 → 516,185–709,965（modelled）。
- 上述替换均以 `results.json` 键为准；旧值仅在答复信差异说明中保留。
