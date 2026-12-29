PASS

# E9 REPORT — 定点 / 嵌入式实现验证（零参数 FTEO 检测器）

_生成时间：2026-11-21 13:15（本地）· run 目录：`run_20261121_130744/` · 状态：**done (full)** · 运行时长 344.67 s（时间盒 150 min 内收口）_

> 定位：Scope A 的**系统 / 实现支柱**。本实验证明零参数 FTEO 检测器可在 16-bit 定点、低内存下部署，且检测掉点可控。E9 属效率 / 实现线（同 E7，不受 E0 帧级门禁降级约束）；其检测 AUC 数值沿用 E4/E8 的 exploratory 口径，不作为「DT3 帧级检测增益」的确认证据。

## 1. 预注册成功 / 失败线（跑前锁定，verdict 见 §7）

| 判据 | 通过线（PASS） | 失败线（NEGATIVE） | 边界（PARTIAL） |
|---|---|---|---|
| Q15 相对 float AUC 掉点 | ≤ 0.01 | > 0.02 | 0.01–0.02 |
| 批量路径 RTF | < 0.10 | — | — |
| 峰值内存 | ≤ 256 MB | — | — |
| 可训练参数 | 0 | > 0 | — |
| 溢出率（saturate） | < 0.1% 帧 | > 5% 帧或出现 NaN/Inf | 0.1%–5% |

## 2. 覆盖范围（五列口径）

| n_utterances | n_speakers | n_noise_types | duration_hours | split |
|---|---|---|---|---|
| 2000 段（100 格 × 10 H1 + 10 H0，合成） | n/a（合成纯音 + 噪声，无说话人） | 4（white / butterworth / pink / two_band） | 0.2778（0.5 s/段） | 合成评测格；α / B̂ / σ̂₀ / τ 全部来自 dev noise-only 校准，test 不校准 |
| 204 句（17 环境 × 3 SNR × 4 句） | 39（LibriSpeech test-clean） | 17（DEMAND 环境） | 0.2451（单句截断上限 5 s） | DEMAND + test-clean；test-clean 与 dev-clean 说话人交集为空（运行时校验，overlap=[]） |

- 锁定前端：fs=16 kHz；帧 25 ms / 帧移 10 ms；帧长 400 样本循环 DFT（契约 FFT 上限 1024）；edge_frac=0.20；α 网格 [0, 1.5] 步长 0.01；β=0.05；段长 0.5 s。
- 校准（dev noise-only，float 黄金路径一次性完成，定点与 float 共用）：αD=**0.07**，B̂=5.301e-6，σ̂₀=1.409e-7，τ=2.317e-7，out_scale=0.08687，prod_bound=2.4687，n_null=8。
- 合成网格：4 噪声 × 5 SNR {-5,0,5,10,15} dB × 5 seeds {0,1,2,3,4} = 100 格（任务指定 5 seeds；契约默认 20 seeds，按任务口径执行并在此注明）。
- 真实网格：17 DEMAND 环境 × 3 SNR {-5,0,10} dB × 4 句 = 204 句；说话人池由固定种子抽取，与 dev-clean 互斥。

## 3. 主结果：float vs 定点（AUC / EER / ΔAUC）

### 3.1 合成基准（池化，100 格 / 2000 段）

| 路径 | AUC | EER | ΔAUC (fixed − float) | 掉点 max（格级） |
|---|---|---|---|---|
| float64 黄金 | 1.0000 | 0.0000 | — | — |
| fixed Q15 | 1.0000 | 0.0000 | +0.0000 | 0.0000 |
| fixed Q13 | 1.0000 | 0.0000 | +0.0000 | 0.0000 |
| fixed Q11 | 1.0000 | 0.0000 | +0.0000 | 0.0000 |
| fixed Q9 | 1.0000 | 0.0000 | +0.0000 | 0.0000 |

> 合成任务在当前幅度 / 段长下 H1/H0 完全可分，AUC 触及 1.0 天花板，**区分性证据主要由 §3.2 真实基准承载**（见 §8 边界）。

### 3.2 真实基准（DEMAND + LibriSpeech test-clean，池化 204 句 / 39 spk）

| 路径 | AUC | 95% CI（speaker cluster bootstrap, 1000 次） | EER | ΔAUC (fixed − float) | ΔAUC 配对 95% CI |
|---|---|---|---|---|---|
| float64 黄金 | 0.6998 | [0.6566, 0.7538] | 0.3676 | — | — |
| fixed Q15 | 0.7008 | [0.6573, 0.7548] | 0.3676 | **+0.0011** | [−0.0001, +0.0029] |
| fixed Q13 | 0.7011 | [0.6573, 0.7546] | 0.3676 | +0.0013 | [+0.0001, +0.0033] |
| fixed Q11 | 0.7008 | [0.6570, 0.7556] | 0.3676 | +0.0010 | [−0.0003, +0.0030] |
| fixed Q9 | 0.7064 | [0.6630, 0.7600] | 0.3578 | +0.0066 | [+0.0020, +0.0119] |

- Q15 相对 float 的 AUC 掉点 **−0.0011**（定点略高，属并列结构波动，非增益主张）；点估计与配对 CI 均在 ±0.01 通过线内。
- Q9 点估计 +0.0066（≤0.01），但配对 CI 上界 0.0119 略越 0.01；低位宽不作为推荐配置（见 §6）。

### 3.3 真实基准分 SNR（Q15，每桶 68 句）

| SNR (dB) | float AUC | fixed Q15 AUC | ΔAUC |
|---|---|---|---|
| −5 | 0.5785 | 0.5822 | +0.0037 |
| 0 | 0.6929 | 0.6933 | +0.0004 |
| 10 | 0.9998 | 0.9998 | 0.0000 |

## 4. 量化位宽敏感性（真实池化）

| 位宽 | fixed AUC | EER | ΔAUC | 相对 float 掉点是否 ≤0.01 |
|---|---|---|---|---|
| float64 | 0.6998 | 0.3676 | — | 参照 |
| Q15 | 0.7008 | 0.3676 | +0.0011 | 是 |
| Q13 | 0.7011 | 0.3676 | +0.0013 | 是 |
| Q11 | 0.7008 | 0.3676 | +0.0010 | 是 |
| Q9 | 0.7064 | 0.3578 | +0.0066 | 点估计是；CI 上界 0.0119 越线 |

- 图：`fig_qwidth_sensitivity.png`（合成池化）、`fig_real_float_vs_fixed.png`（17 环境 float vs Q15）、`fig_synth_scatter.png`（合成格散点）。

## 5. 性能与资源（x86 实测 + 解析计数）

### 5.1 RTF（60 s 合成白噪，批量路径，3 次重复；I/O 与离线校准不计入）

| 路径 | RTF mean | RTF p95 | RTF max | 墙钟 mean (s) |
|---|---|---|---|---|
| float64 | 0.01380 | 0.01436 | 0.01437 | 0.8280 |
| fixed Q15（仿真） | 0.02081 | 0.02152 | 0.02160 | 1.2479 |

- 两条路径 RTF 均 < 0.10 通过线。定点仿真路径在 NumPy 下比 float 慢 ~1.5×（注入了逐阶段量化 / 饱和计数），不代表目标 DSP 上的定点运算速度。

### 5.2 峰值内存（tracemalloc，10 s 音频，独立 pass）

| 路径 | 峰值字节 | 峰值 MB |
|---|---|---|
| float64 | 28,759,568 | 28.760 |
| fixed Q15（仿真） | 49,915,712 | 49.916 |

- 49.916 MB 为**主机 Python/NumPy 仿真进程足迹**（含量化表、Python 对象与中间数组），不是目标 MCU 的 RAM 占用；目标 RAM 解析估算见 §5.4。

### 5.3 每帧乘法数（解析计数，帧长 400；α=αD）

| 阶段 | 复数乘法 | 实数乘法 |
|---|---|---|
| FFT（400 点） | 1728.8 | 6915.1 |
| 导数乘子（D^α, D^{2α}，两条谱线） | 800.0 | 3200.0 |
| Ψ 瞬时项（da² − x·d²ᵃ） | — | 800 |
| **合计** | — | **10915** |

### 5.4 ROM / RAM 解析估算（目标嵌入式量级，位 / 字节）

| 位宽 | ROM (bits) | ROM (bytes) | RAM (bits) | RAM (bytes) |
|---|---|---|---|---|
| Q15 | 18496 | 2312 | 82992 | 10374 |
| Q13 | 16896 | 2112 | 82192 | 10274 |
| Q11 | 15296 | 1912 | 81392 | 10174 |
| Q9 | 13696 | 1712 | 80592 | 10074 |

- ROM = 两条 α 乘子表（实 / 虚，Qw 尾数 + 8 位表指数）+ 窗系数（16-bit）+ 常数。
- RAM = 帧缓冲 + FFT 复缓冲（32-bit）+ 两条导数缓冲（32-bit）+ Ψ 累加器（64-bit）+ Kahan 补偿字（3×64-bit）。

### 5.5 平台说明（实测 / 估算）

- **x86 CPU**：本机实测 RTF 与 tracemalloc 峰值（§5.1–5.2）；Python 3.13.18 / NumPy 2.5.4，单核 NumPy pocketfft 内核，跨机器不可直接比较。
- **ARM（Cortex-M7 / Cortex-A53）**：本机无 ARM 硬件，cycles/帧为**估算区间，非硬件实测**。假设：M7 每 DSP 乘法 1 cycle；A53 双通道 SIMD ~0.5 cycle/乘法；不含 FFT 旋转因子与 load/store 开销。
  - Cortex-M7：**10,915 – 16,372 cycles/frame**
  - Cortex-A53：**5,457 – 10,915 cycles/frame**
- FFT 内核在本机由 NumPy 仿真；目标端假设 16/32-bit FFT（CMSIS-DSP q15/q31 类），内部 32-bit 累加。

## 6. Q-format 建议（每级位宽与小数位）

| 级 | 建议格式 | 位宽 / 小数位 | 说明 |
|---|---|---|---|
| 输入 PCM | Q15 | 1.15，[-1,1) | 真实 16-bit PCM 天然归一化；饱和策略 saturate |
| α 乘子 ROM 表 | Qw 尾数 + 8 位表指数 | Q15: 1.15；Q13: 1.13；Q11: 1.11；Q9: 1.9 | 每表一个静态块指数（dev 导出常数，非学习权重）；实 / 虚各一表，α 与 2α 共两表 |
| 谱域复乘积 | 宽 64-bit 累加器 | 32-bit 乘积 + 64-bit 累加 | 仿真以 float64 建模宽累加器；禁止逐帧块归一化（会破坏 ω^{2α} 幅值尺度） |
| 导数 D^αx / D^{2α}x | 宽 32/64-bit | 跟随谱域累加器 | 高 α 逐样本跨多个数量级，窄车道无法容纳（见 §8） |
| Ψ 乘积 da² − x·d²ᵃ | Q30 诊断车道 + 64-bit 部署累加器 | 乘积 Q30；累加 64-bit | 静态产品界 prod_bound=2.4687（dev 导出，1.5× 余量）；帧均值用 Kahan / 补偿分段累加（3 字） |
| 偏置 / 阈值 B̂, σ̂₀, τ | Qw（对 out_scale 归一化） | 1.(w−1) | 定点比较器；阈值只在 dev noise-only 校准一次 |
| 输出分数 Z/R | Qw（全局 out_scale） | 1.(w−1) | 离线 AUC 两版：(a) 定点分数直接排序比阈值；(b) 分数反量化回 float 算 AUC；本仿真中反量化为线性映射，两版数值一致 |

- **推荐部署配置：Q15 I/O + Q15 ROM 尾数 + 32-bit 乘积车道 + 64-bit Ψ 累加器；saturate 策略。** Q13/Q11 在真实池化上掉点与 Q15 同档；Q9 仅在面积受限时考虑，其 ΔAUC CI 上界已贴近 0.01。

## 7. 审计与可复现性

- **黄金对拍**：批量化 float 算子 vs `common.smfteo_core.psi_alpha` 逐帧对拍，max rel diff = 2.19e-16（pass，rtol 1e-8）；max abs diff 1.953e-3（高 α 动态范围放大绝对舍入，相对口径通过）。
- **独立复算**：审计批 24 段（Q15 定点分数），手算秩平均 AUC = 1.0，`common.metrics.auc_rank` = 1.0，abs diff = 0.0（pass）。
- **负控制**：标签单次置换 shuffle AUC = 0.53125（n=24），|AUC−0.5|=0.0313 < 0.10（pass）。
- **同口径声明**：定点与 float 使用**同一 αD、同一 τ、同一 dev 校准**；定点路径未在 test 上重新调参，未引入任何学习到的权重（trainable params = 0）。
- **策略对比（Q15，固定小子集：white/pink × SNR {-5,0} × seeds {0,1}，768 帧 / 307,200 样本）**：

| 策略 | fixed AUC | EER | 32-bit 车道事件 | 溢出帧率 |
|---|---|---|---|---|
| saturate | 1.0000 | 0.0000 | 0 | 0.0000 |
| wrap | 1.0000 | 0.0000 | 0 | 0.0000 |

- 运行时红线：dev-clean / test-clean 说话人交集 = []（非 0 则 raise）；未删旧 run、未换种子、未按格挑结果；未跑格标 `not-run (time-boxed)`（本次无 not-run 格）。

## 8. 失败 / 边界 / 已知限制（如实记录）

1. **合成 AUC 天花板**：合成 100 格 AUC 全部 1.0，无法区分定点与 float；定点保真度的区分性证据来自 §3.2 真实基准。
2. **定点 H0 并列**：H0 定点分数塌缩到近常数的 Q15 LSB（5.413e-6 重复出现），H0 内部排序信息丢失；AUC 采用平均秩并列处理。H1>H0 的可分性不受影响。
3. **αD 贴近网格下界**：αD=0.07（deflection argmax，低值边界；E8 同类现象 0.14）。低导数阶使逐样本动态范围温和；本结论不外推到高 α 部署。
4. **高 α 逐样本动态范围**：调试实测 α=0.5/1.0/1.5 时 |D^{2α}x| 逐样本最大值约 4.7e4 / 1.56e9 / 8.12e13，普通窄位宽逐样本乘积车道无法容纳；**高 α 下必须用宽累加器 / 谱域矩累加，不建议逐样本 16-bit 定点 Ψ**。部署 α 为 0.07，未触及该区间。
5. **定点仿真口径**：FFT 内核由 NumPy 仿真；饱和 / 回绕在每个定点暴露的级注入；ARM cycles 为估算，无硬件实测；tracemalloc 峰值为主机仿真足迹，非目标 RAM（目标 RAM 见 §5.4）。
6. **真实子集规模**：204 句 / 39 说话人 / 0.2451 h，单句截断 5 s；CI 为 speaker cluster bootstrap，未做帧级独立重采样。
7. **Q9 边界**：点估计掉点 ≤0.01，但配对 bootstrap CI 上界 0.0119 略越线；不作为推荐位宽。
8. E9 不产出 `V2_ROW.md`（非 v2 重跑）。

## 9. 产物清单（`run_20261121_130744/`）

- `results.csv` / `results.json` / `per_seed.csv`：合成 100 格 + 真实池化结果。
- `real_utterances.csv`：204 句逐句 float / 各档定点 H1/H0 分数。
- `smoke.json`：`fixed_point.py --smoke` 自检（α=0 退化、α=0.5/1.0/1.5 Spearman=1.0、中位相对误差 5e-6~6e-6、溢出计数、独立 AUC）。
- `summary.json` / `verdict.json` / `manifest.json`：校准值、审计、资源、裁决、协议合规标记。
- `fig_qwidth_sensitivity.png`、`fig_real_float_vs_fixed.png`、`fig_synth_scatter.png`。
- E9 根目录：`fixed_point.py`（定点实现，可独立 `--smoke` 自检）、`run_e9.py`（harness）、`REPORT.md`、`STATUS.md`、`ITERATION_LOG.md`。

CONTRACT-COMPLIANCE: shared_core_used=True（frame_signal/_freq_angular/_multiplier/psi_alpha/threshold_calib/metrics 全部 import experiments/common，定点实现仅在 E9/fixed_point.py，以 core 为黄金参考对拍，未改 common）; same_split=True（dev-clean/test-clean 说话人零重叠，运行时校验）; same_threshold_rule=True（Gaussian τ=z_{1−β}σ̂₀，β=0.05，仅 dev noise-only 校准，test 不校准）; same_alpha_grid=True（[0,1.5] 步长 0.01，αD 仅在 dev 选取）; same_metric_implementation=True（common.metrics 秩平均 AUC / EER）; fixed_not_retuned=True（定点与 float 共用同一 α/τ/dev 校准，定点未在 test 重调参）; trainable_params=0; fft=frame-length circular DFT 400（≤1024 上限）; time_box=150 min（实际 344.67 s，无 not-run 格）; partial=False.
