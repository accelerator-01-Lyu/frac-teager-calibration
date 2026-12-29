# W6 嵌入式实测：指令级模拟、饱和审计、能耗边界 — 报告（2026-12-28）

工作包：`15_Closure_Exp\W6_embedded\`。闸门：**G10**（R4.13 三项上界）、**G11**（R2.6/R4.14/R7.5 执行证据）。
证据三档标注：**executed**（在目标 ELF 或同源主机编译件上实际跑出）、**modelled**（按 Cortex-M4 发行期模型换算，非片上实测）、**claimed**（无设备级参数，不主张）。

## 1. 范围与产物

- `results.json#iss`：G11 指令/周期/足迹/等价证据；`results.json#bounds`：G10 三项界。
- `results.csv`：1000 帧 Unicorn 逐帧记录（id, tag, ins, psi, psi_mirror, mirror_match）。
- `work/`：中间证据（聚合 JSON、饱和审计摘要、MC 界、足迹、等价锚点、回放校验）。
- 只读区未改动：`submission\source.zip`、`submission\*.pdf`、`SM\build_sm3.ps1` 均未触碰。

## 2. 帧池回放（饱和审计样本）

回放协议逐条复刻 `run_e4_v2.score_utterance_cell`：test-clean 2620 句按说话人轮询交织；`noise_cat=class[orig_idx%14]`，`rng=default_rng(20261121+orig_idx)`；每句一次噪声实现；SNR 格 [-5,0,10,5,15]；H1 取活动帧、H0 取等数纯噪声帧。量化 K=2（headroom 1/4）：`q=clip(round(fr·2^-2·32768), -32768, 32767)`。

- 回放帧 **628,580**，覆盖 `frames.csv` 全部 26,200 个 (utt, snr, cat, label) 单元（set 级 0 缺、0 多）；记录在册帧池 493,050。
- 口径说明：在册帧池每单元 H1 上限为 24（per-cell 直方图 14/17/18/20/24，活动受限），当前源码常量 18 为后次收紧；回放按 24 上限选取，因此部分单元取帧多于在册快照。饱和界按更 speech-rich 的回放池（上界括号）读取，结论对在册池保守。
- 证据：`work/regen_validation.json`（executed）。

## 3. 交叉编译足迹（executed）

xPack arm-none-eabi-gcc 15.2.1 20251203，`-Os` / `-O2`，`arm-none-eabi-size -A` + `-fstack-usage`：

| 项 | -Os | -O2 |
| --- | --- | --- |
| Flash（.text+.rodata） | 6,764 B（.text 844 + .rodata 5,920） | 6,912 B（.text 992 + .rodata 5,920） |
| 静态 RAM | 0 B | 0 B |
| 单帧栈（detect_frame） | 4,136 B | 4,136 B |
| 链上界（detect+frac+fft） | 6,304 B | 6,304 B |

- 与稿件在册值（6,740 / 6,884、栈 4,128、链 6,216）的小差异来自当前 v6 源码（MA/M2A 块指数左移 + 逐级 headroom 回路）；`.rodata` 5,920 B 与在册一致。
- 证据：`work/footprint.json`、`results.json#iss.footprint`（executed）。

## 4. Unicorn 指令级模拟（G11）

加载交叉编译 `firmware_Os.elf`（pyelftools 读段+符号），Thumb-2 Cortex-M4 地址映射；每帧执行 `ftq_detect_frame`，指令钩子逐条计数并按 objdump 地址→助记符归类。样本 **1000 帧**（240 冻结 v4 + 760 分层抽样回放真实帧）。

### 4.1 每帧指令数（executed，模拟器实测，非解析包络）

| 统计量 | 全样本 | 冻结 240 | 真实 760 |
| --- | --- | --- | --- |
| median | 516,164 | 516,164 | 516,164 |
| IQR | 1 | 101.5 | 0 |
| p95 | 516,301.1 | 516,462.6 | 516,190.0 |
| max | 516,909 | 516,909 | 516,449 |
| min / mean | 516,164 / 516,184.5 | — | — |

### 4.2 指令类型分布（executed，每帧均值）

| 类别 | 指令/帧 | 占比 |
| --- | --- | --- |
| ALU | 231,380.2 | 44.83% |
| LDR_STR | 173,502.0 | 33.61% |
| MUL | 25,232.0 | 4.89% |
| BRANCH | 67,865.3 | 13.15% |
| BITOP | 18,177.0 | 3.52% |
| DIVIDE | 28.0 | 0.0054% |

### 4.3 周期模型（modelled）

沿用 C1–C3 Cortex-M4 发行期发行表（ALU/LDR-STR/BITOP 1 周期；MUL 1–2；BRANCH 1–3；DIV 2；load-use 对 32,790/帧计入上界）。由实测直方图换算：**516,185 – 709,965 周期/帧**（modelled）。

### 4.4 与旧解析包络的差异解释

- 旧解析模型：402,325 指令/帧、32,624 乘法、周期 402,329–600,487（`audit/rev/rev_cycle_model.json`）。
- 实测中位 516,164 指令/帧，为旧解析的 **1.283×**；新模型周期包络整体上移。差异来源：
  1. 旧模型按源码级循环迭代次数计费（窗 400、补零 112、内部 240、表乘 512×2、拷贝 512×2、蝶形 2,304×3、逆变换缩放 512×2），未计编译后每条循环的下标自增、边界比较、命中分支，以及 512 点复数工作数组的栈上 spill/reload 和三次 FFT 调用序言。
  2. 实测 MUL 25,232/帧，低于旧解析 32,624：旧乘法计数为偏上估计，部分乘积在编译后落入 ALU/移位。
  3. 旧周期包络的两条边界都随实测指令直方图上移；两条包络均为 modelled，非片上计时。
- 证据：`work/unicorn_aggregate.json`（executed 指令/直方图；modelled 周期）。

### 4.5 功能等价（bit-exact）

- 同源主机编译件（`host_audit.exe`，链接 shipped `ftq_detector.c`）对 240 冻结帧 vs Python Q15 镜像：psi/z/fire **0 失配**。
- 插桩审计件 `audit_det.c` 转写对 shipped 主机件：240/240 bit-exact（`work/audit_det_equivalence.json`）。
- Unicorn ELF vs Python 镜像：1000/1000 匹配，`abs_err_lsb=0`（`results.csv`）。
- 口径分叉：冻结 `rev_bitcompare_v4.json` 的旧链快照列与当前 v6 链仅 92/240 对齐；本包的等价锚点是「shipped 主机 C ≡ Python 镜像 ≡ Unicorn ELF」内部三方一致，不复用旧链快照数值。

## 5. G10 三项上界（R4.13）

Q15：LSB = 2^-15 归一化；q=2^-15=3.0518e-5。既有 Cor.10 的 |ΔFAR| ≤ 2.7055e-6 把 PSD 偏置与定点圆化折进两个相对通道（各取 q）；下列三项把圆化、累积量化、饱和显式拆开。

### 5.1 圆化界（rounding）

- 解析式：Q15×Q15 半上取整乘积，单算子残差 |e| ≤ 2^-16 归一化 = 0.5 LSB。
- MC（n=1,000,000 随机 Q15 对）：max |e| = 0.5 LSB，mean 0.250 LSB，p99.9 = 0.4996 LSB。

### 5.2 累积量化界（accumulated quantization）

- 解析式：内部统计 ψ = (1/240)·Σ_{i=80}^{319}(dαx_i² − x_i d2αx_i)。每分项积圆化残差 ≤ 0.5 LSB；对 240 项取均值，最坏偏置 |Δψ| ≤ 0.5 LSB = 2^-16 归一化；RMS ≤ 0.5/√240 = 0.0323 LSB = 9.85e-7 归一化。
- MC（n=1,000,000，240 项均匀圆化残差）：max |Δψ| = 0.0912 LSB，std 0.0187 LSB，p99.9 = 0.0612 LSB。

### 5.3 饱和界（saturation，实测 clamp 计数支撑）

回放池 628,580 真实帧（覆盖在册 493,050 单元）实测：

| 通道 | clamp 事件 | clamp 帧（占比） | 最大预钳位比 |
| --- | --- | --- | --- |
| 输出 ψ | 0 | 0 / 628,580（0%） | 0.3811（\|ψ\|_max=12,488/32767） |
| FFT 内部蝶形 | 7,329,202 | 158,435（25.21%） | 2.4143 |
| 乘表内部 | 108 | 26（4.14e-5） | 2.0157 |

- 解析式（输出通道）：|ψ| ≤ (1/240)Σ|dαx_i² − x_i d2αx_i| ≤ 2 归一化（松弛上界）；实测输出余量 ≥ 1/0.3811 = **2.62×**，输出通道零饱和。
- 判决一致性：饱和 vs 去饱和两条链路决策分歧 **0 帧**；内部 FFT/乘表钳位不改变最终判决。
- 证据：`work/sat_summary.json`、`work/bounds.json`（executed 计数；解析式见 §5.1–5.3）。

## 6. 能耗边界（claimed=false）

无器件类别、供电电压、每 MHz 电流等可核验参数入库；本包**不主张**任何 mJ/帧、µA、V 数字。资源主张范围限于指令数、modelled 周期与交叉编译足迹。此句写入 PATCH 的 R2.6 段。

## 7. 局限与未决

- 未在物理 Cortex-M4 板上计时；Unicorn 为指令集仿真，周期为 modelled 包络。
- 回放池部分单元取帧多于在册快照（见 §2）；饱和界按 speech-rich 上界括号读取。
- 校准槽位 shipped 为 0（中性）；B_hat/σ0/τ 由 dev 池外部传入，本包审计决策分歧在中性槽位下测量。
- 旧链 v4 快照列与当前 v6 链分叉，未做逐数值对齐。

## 8. 复现

解释器 `D:\新建文件夹 (3)\python.exe` 3.10.11；numpy 2.2.6、pandas 2.3.3、unicorn 2.1.4、pyelftools、scipy 1.15.3、soundfile；主机 MinGW GCC 4.7.0；目标 arm-none-eabi-gcc 15.2.1。
命令顺序：`regen_frames.py` → `build_batch.py` → `w6_worker.py`（0-500 / 500-1000 并行）→ `w6_aggregate.py` → `bounds_mc.py` → `assemble_results.py`。审计件编译见 RUN_LOG.txt。

## 9. W11 固件算法修复（2026-12-29，追加；§1–§8 保留为旧链历史记录）

工作包：`15_Closure_Exp\W11_firmware_fix\`。目标：让 cross-compiled 固件计算与论文
检测器相同的统计量（无窗 400 点循环 DFT、400-bin (iω)^α/(iω)^2α 乘法器、内部样本
80:320 均值，`common/smfteo_core.psi_alpha(fr,0.20,dt=1/16000,edge_frac=0.20)`）。

### 9.1 旧固件缺陷的归因修正（数值实验裁决）

- **主因是逆 FFT twiddle 取反 bug**：`tw=(-tw)&255` 在 256 项半波表上翻转 COS，
  逆变换不是前向的伴随（δ→F→F⁻¹ round-trip 完全失败，实测 pos5 期望 32768/0 得
  7/−16）。旧 ψ 第二项 x·d2a 实际变号：固件近似算 mean(Da²+x·D2a)。
- **§5 及 q15_frontend_auc 报告的"1:128 项权重"归因是错的，废弃**。正确分解
  （628,580 帧全池，float64 忠实转写）：Hann+512 平衡形态单独 AUC=0.4865；
  逆 twiddle 符号缺陷拉到 0.8239；纯 Q15 量化再 −0.0012 → 0.8227（float 0.8937）。
  块指数 MA<<4/M2A<<6 本身在精确算术下尺度平衡，不是失衡源。

### 9.2 新设计（W11/c_impl，镜像逐位一致）

混合基 16×25 整数 DFT（radix-4² × radix-5²），宽域 int32 数据通路（64 位乘积、
无逐级 headroom、无中间饱和），2^30 谱尺度末端归一化，乘法器 m/2^exp 峰归一 +
合并移位，int64 ψ 累加。详见 `W11_firmware_fix\README.md`。

### 9.3 实测（全部 executed）

| 指标 | 旧固件 | 新固件 |
|---|---|---|
| 全池 pooled AUC（628,580 帧） | 0.8227（Δ=−0.071011） | **0.89365984（Δ=−6.0e-5）** |
| per-SNR ΔAUC | −0.042…−0.086 | −3.6e-5…−9.7e-5 |
| 饱和/溢出事件 | FFT 蝶形 7,329,202（25.21% 帧） | **0 / 0 / 0，输出饱和 0** |
| 每帧指令（Unicorn 实测） | 516,164 | 1,056,912 |
| 周期包络（C1–C3，modelled） | 516k–710k | 1.07M–1.29M |
| Flash（-Os / -O2） | 6,764 / 6,912 B | 7,100 / 7,212 B（.rodata 4,964/4,968） |
| 栈（detect / 链上界） | 4,136 / 6,304 B | 12,864 / ≈16,304 B |

- 等价链（bit-exact）：host C vs 镜像 **240/240**；Unicorn ELF vs 镜像
  **1000/1000**（abs_err_lsb=0）。
- 解析 ROM：2,482 表项 × 16 bit = 39,712 bit = 4,964 B，**与实测 .rodata 精确相等**
  （无窗表、无排除项；-O2 多 4 B 常数池/对齐）。
- 解析 RAM（fp 口径，仅常驻缓冲）：83,392 bit = 10,424 B；实测链峰值 16.3 KB
  （含混合基临时工作区 y/g/scratch ≈6.6 KB，为宽域 int32 的代价）。
- 每帧乘法分解：76,480 核心实数乘（前向 24,000 + 两路逆变换 48,000 + 表乘 3,200
  + ψ 480 + 归一化 800）+ %25 取模魔数乘 ≈14,400 = 实测 MUL 90,880。
- M7（1 DSP 乘/周期）：1.06M–1.15M 周期/帧（216 MHz ≈ 4.9–5.3 ms，满足 25 ms
  帧/10 ms hop）；A53（0.5 IPC SIMD）：≈2.1M 周期（1.2 GHz ≈ 1.7–1.8 ms）。
- 证据：`W11_firmware_fix\validation\`（v0/v1/b2_*.json）、`RESULTS.md`、
  `work\build\footprint_v7.json`。

注：本节数字由 W11 包（host C + 镜像 + Unicorn）实测；W6 的 §1–§8 与 results.json
仍为旧链记录，未改动。
