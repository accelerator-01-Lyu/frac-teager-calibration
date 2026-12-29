# W11 RESULTS — 修复后固件实测（2026-12-29，全部 executed）

## 1. 全池 AUC（决定性指标，628,580 帧回放池）

| 口径 | float64 AUC | 新固件 AUC | ΔAUC |
|---|---|---|---|
| pooled | 0.89371989 | **0.89365984** | **−6.0e-5** |
| −5 dB | 0.74440977 | 0.74437400 | −3.6e-5 |
| 0 dB | 0.87020931 | 0.87015073 | −5.9e-5 |
| 5 dB | 0.95045877 | 0.95038716 | −7.2e-5 |
| 10 dB | 0.98603712 | 0.98594013 | −9.7e-5 |
| 15 dB | 0.99629734 | 0.99620190 | −9.5e-5 |

- 目标 |ΔAUC|≤0.001、期望 ≤5e-4：**达成**（pooled −6.0e-5）。
- 旧固件 pooled −0.071011 → 改善 **1,183×**。
- corr(新ψ, floatψ) = 0.99999891。
- 参考锚：E9 fixed_point（float-FFT 宽通道）ΔAUC=+2.5e-6；本实现（全整数 FFT）
  额外引入 ≈6e-5。

## 2. 等价链（bit-exact）

- V1 镜像 vs float64 转写：corr=1.0、max 0 LSB（240 帧）。
- host C（MinGW 4.7.0，audit_det.c）vs 镜像：**240/240 bit-exact**。
- Unicorn ELF（firmware_v7_Os.elf，xPack 15.2.1）vs 镜像：**1000/1000 bit-exact**。

## 3. 饱和/溢出审计（628,580 帧，host C 插桩）

- fwd / frac / inv int32 溢出事件：**0 / 0 / 0**。
- 输出 ψ Q15 饱和：**0**；|ψ|max = 27,217（Q15 余量 1.20×）。
- 对比旧固件：FFT 蝶形 clamp 7,329,202 事件（25.21% 帧受影响）、乘表 clamp 108 事件。

## 4. Unicorn ISS（1000 帧 = 240 冻结 + 760 分层真实）

- 每帧指令：median/min/max = 1,056,912 / 1,056,912 / 1,056,913（确定性，与数据无关）。
- 指令直方图（每帧均值）：ALU 580,379；LDR_STR 303,777；MUL 90,880；
  BRANCH 66,674；BITOP 3,201；DIVIDE 12,001。
- 周期包络（C1–C3，沿用 W6 模型：ALU/LDR/BITOP 1c、MUL 1–2c、BRANCH 1–3c、DIV 2c）：
  **1.07M–1.29M 周期/帧**；DIV 按 sdiv 2–12c 计入时上界 ≈1.41M（DIV=12c）。
- 对比旧固件：516,164 指令/帧、516k–710k 周期 → 新固件 2.05× 指令、~1.8× 周期上界。
- 优化位（未做，记录）：r5_25 的 `%25` 取模产生 12,001 sdiv/帧（可用查表消除，−1.1% 指令）。

## 5. 交叉编译足迹（xPack arm-none-eabi-gcc 15.2.1 20251203）

| 项 | -Os | -O2 |
|---|---|---|
| Flash（.text+.rodata） | 7,100 B（.text 2,136 + .rodata 4,964） | 7,212 B（.text 2,244 + .rodata 4,968） |
| 静态 RAM | 0 B | 0 B |
| 栈：ftq_detect_frame | 12,864 B | 12,872 B |
| 栈：inv_mixed | 3,440 B | 3,448 B |
| 链上界（detect+inv） | ≈16.3 KB | ≈16.3 KB |

- 对比旧固件：flash 6,764/6,912 B（+5%）、栈链 6,304 B（→16.3 KB，宽域 int32 代价）。
- 栈占用来自宽域缓冲（X/spec/deriv 各 3.2 KB + da/d2a 各 1.6 KB）；可用缓冲复用
  降至 ~11 KB（未做，记录）。

## 6. V1 噪声筛查（B1 闸门，240 冻结帧）

- corr(mirror, transcription) = 1.0（0 LSB）；corr(mirror, golden) = 0.9999998。
- Δψ std / ψ std = 1.05e-3（124 帧）/ 1.11e-3（240 帧）——筛查线 1e-3 差 5–11%，
  全池 AUC 实测 −6.0e-5 证明该噪声对最终指标无实质影响。
- 噪声源已定位：前向谱 Q15 量化（已用 2^30 谱尺度消除）、frac >>15<<exp 截断放大
  （已用合并移位消除）、逆变换蝶形乘积舍入（余量 ~9 LSB，未再迭代——留作
  B2c 若不达标时的第一缓解位：蝶形乘积"先精确求和再一次舍入"）。

## 7. 复现

解释器 `D:\新建文件夹 (3)\python.exe`（3.10.11，numpy 2.2.6 / pandas 2.3.3 / unicorn 2.1.4）；
主机 MinGW GCC 4.7.0；目标 xPack arm-none-eabi-gcc 15.2.1。命令序：
`gen_tables_v7.py` → `v0_golden_float.py` → `v1_q15_validate.py` →
（B2）`b2_build_fw.py` → `b2_batch.py` → `b2_unicorn.py` →
host `audit_v7.exe` 全池 → `b2_fullpool_auc.py` → `b2_equivalence_240.py`。
