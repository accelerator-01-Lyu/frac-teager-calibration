# W8 REPORT — R2.4 replay 三档 FAR + DKW 自洽 / R8.12 帧数账（REWORK）

- 工作包：W8_replay；解释器 `D:\新建文件夹 (3)\python.exe`（3.10）；种子 20261228。
- 只读证据树：`13_SMFTEO_Manuscript\**`、`12_SMFTEO_Proof\**`（未改动、未重编译）。
- 机器：LAPTOP-1O4KUTOC，20 逻辑核 / 16 GB；补充重放单进程，后台作业 + 日志握手。

## 1. 闸门结论

| 闸门 | 条目 | 判定 | 要点 |
|---|---|---|---|
| G3 | R2.4 三档 FAR 与 DKW 自洽 | **partially_resolved** | 落点齐、n 复算 = 73,778；三档超半径重定性为**系统性漂移**（1.79–2.55 pp）；20k 结果单列补充重放，不进 E3-D 表 |
| G7 | R8.12 帧数账 | **partially_resolved** | E3-T 内部账做平 32,400=10,800+10,800+5,400+5,400；5,400 缺口点名；73,778 明确为 dev 设计量 |

## 2. R2.4 三档 FAR 溯源（persisted E3-D replay, α=0.20）

设置：17 个真实 DEMAND 环境 × 2 SNR（−5, 0 dB）× 10 种子 = 340 格；每格 30 null 帧；每臂 `n_h0=340×30=10,200`。nominal 目标 **β=1%**（写死，非 3% / 5%）；δ=0.05。

| 臂（JSON 名） | 答复信标签 | FAR@1% | Wilson 95% CI | n_h0 | 出处 |
|---|---|---|---|---|---|
| `transfer_uncal` | transferred | 2.8235% | [2.5194, 3.1632] | 10,200 | `audit/revA/rev_g1_summary_a020.json#arm_pooled[transfer_uncal]` |
| `noise_recal` | recalibrated | 3.5490% | [3.2071, 3.9259] | 10,200 | 同文件 `[noise_recal]` |
| `same_family` | same-family | 2.7941% | [2.4916, 3.1322] | 10,200 | 同文件 `[same_family]` |

落点：`submission/response_letter.tex:110`（R2.4 (i)）、`:532`（汇总行）。正文 `sec6_experiments.tex` 与 `SM/sm_sc_protocol.tex` 未出现 2.82/3.55/2.79。

文本 vs JSON（门槛 ≤0.01 pp）：点值差 0.0035 / 0.0010 / 0.0041 pp，CI 最大差 0.0085 pp，全部通过。

## 3. DKW 自洽表（ε、n、nominal 关系式写全）

协议固定：nominal β=0.01，δ=0.05，ln(2/δ)=ln 40=3.688879。

- 半径（`sec5_theory.tex:280-283`、`sec7_envelope.tex:44-48`）：`ε(n) = sqrt(ln(2/δ)/(2n)) + 1/n`（第二项为 1/n 格点项）。
- 紧反解：`n = ⌈ln(2/δ)/(2ε²)⌉`。
- 推论松弛界（`sec5_theory.tex:287-296`）：`n ≥ max{2 ln(2/δ)/ε², 2/ε}`。

| 量 | 值 | 算式 |
|---|---|---|
| n_required，紧反解 ε=0.005 | **73,778** | ⌈3.688879/(2·0.005²)⌉ = ⌈73,777.59⌉ |
| n_required，推论 ε=0.01 | **73,778** | ⌈2·3.688879/0.01²⌉ = ⌈73,777.59⌉ |
| ε at n=73,778 | 0.005014 | sqrt(3.688879/(2·73,778))+1/73,778（revA JSON 0.0050135 吻合） |
| ε at n=30 | 0.281288 | sqrt(3.688879/60)+1/30（答复信 0.2813 吻合） |
| ε at n=10,200（旧 replay 记录量） | 0.013545 | sqrt(3.688879/20,400)+1/10,200 |
| ε at n=20,000（补充重放） | 0.009653 | sqrt(3.688879/40,000)+1/20,000 |
| ε at n=28,800 / 32,400 | 0.008037 / 0.007576 | 同上 |

n 复算：紧反解与推论两口径均得 73,778，与正文差 0（≤1 通过）。
口径提醒：73,778 在推论里对应 ε=0.01，在紧半径公式下 n=73,778 的实际半径是 0.0050；两套常数共用同一上界，PATCH 文本分开标注，避免误读为半径 0.01。

## 4. 三档越半径的定性：系统性漂移，不是抽样噪声

| 臂 | FAR | ｜FAR−β｜ | ε(n=10,200) | 判定 |
|---|---|---|---|---|
| transfer_uncal | 2.824% | 1.824 pp | 1.355 pp | 超半径 |
| noise_recal | 3.549% | 2.549 pp | 1.355 pp | 超半径 |
| same_family | 2.794% | 1.794 pp | 1.355 pp | 超半径 |

可发表结论：跨环境重放把 FAR 从 1% 设计点**系统抬升 1.79–2.55 pp**；该偏离显著大于同 n 下 DKW 半径 1.355 pp，故属**系统性漂移而非抽样噪声**。73,778 帧是按 ε=0.5 pp 反解的 dev 设计量，该规模半径 0.00501，足以分辨 ≥1.79 pp 的漂移。这条偏离正是"跨环境后必须重标定"的定量依据；不再表述为"三次重放都在半径内"或"数字算错"。

## 5. 独立补充重放（不进 E3-D 表）

### 5.1 设置与隔离

20,000 帧三臂重放跑在共享 14 类噪声清单上，**与 E3-D 的 17 环境真实回放是两个实验**，单列于 `results.json#supplementary_replay`，不并入 E3-D 表。

| 维度 | 本包补充重放 | E3-D persisted replay |
|---|---|---|
| 环境集 | 14 类清单按 7/7 切成不相交两半（源 66 行 / 目标 76 行） | 17 个真实 DEMAND 环境 |
| held-out 帧数 | 20,000 | 10,200（340 格 ×30） |
| 操作阶 α | 0.45（部署点） | 0.20 |
| same_family 规则 | 经验 1−β 分位 | Gaussian 规则 |
| 帧协议 / ψ 统计量 | 16 kHz，400/160，edge 0.20，共享 `ψ_α` | 同一套 E3 harness |

### 5.2 结果（n=20,000，ε=0.009653）

| 臂 | FAR@1% | Wilson 95% CI | k | ｜FAR−β｜ | ≤ε |
|---|---|---|---|---|---|
| transferred | 6.805% | [6.464, 7.162] | 1,361 | 5.805 pp | 否 |
| recalibrated | 2.160% | [1.968, 2.371] | 432 | 1.160 pp | 否 |
| same_family | 0.620% | [0.520, 0.739] | 124 | 0.380 pp | 通过 |

### 5.3 为什么 6.805% 与 2.82/3.55/2.79 差这么多

- **协议不同为主因**：补充重放的源/目标是不相交的 7 类两半，分布偏移比 E3-D 的 17 个 DEMAND 环境更宽；α=0.45 vs 0.20；目标 null 是 babble/neighbor/typing/vacuum/traffic/road/squeaky 的混合，与 E3-D 真实环境成分不同。
- **实现相同**：帧切分、`ψ_α`、Gaussian/分位规则都走共享 E3 路径，不是另写一套实现。
- 数字支撑：补充 transferred CI [6.46,7.16] 与 persisted transferred CI [2.52,3.16] **不相交**；差值不是小样本抖动（20k 帧半径仅 0.00965）。

## 6. R8.12 帧数账（做平）

### 6.1 原文落点

| 说法 | file:line |
|---|---|
| dev 每格 30 帧 | `sec5_theory.tex:298`；`sec7_envelope.tex:60`；`sec6_experiments.tex:523`；`response_letter.tex:110` |
| 三臂来源 | `sec6_experiments.tex:221-224`；`SM/sm_sc_protocol.tex:210-214` |
| 73,778 | `sec5_theory.tex:295,298`；`sec7_envelope.tex:53`；`sec6_experiments.tex:524`；`response_letter.tex:110,112,170,532` |
| E3-T 28,800 | `SM/sm_sc_protocol.tex:250-255`；`sec6_experiments.tex:250-252`；`response_letter.tex:112` |
| E3-D 10,200 / E4 246,525 / 120 段 | `sec6_experiments.tex:128,264`；`SM:342`；`sec7:61` |

### 6.2 E3-T 四层账（persisted 证据，每臂）

| 层 | 格数 | null 帧 | 说明 |
|---|---|---|---|
| diagonal（train=test） | 360 | 10,800 | 对角 |
| broadband off-diag | 360 | 10,800 | 白/butterworth/pink 互离对角 |
| two_band_target | 180 | 5,400 | 宽带 → two_band 目标侧 |
| two_band_source | 180 | 5,400 | two_band → 宽带源侧 |
| **合计** | **1,080** | **32,400** | 四层和 = pooled ✓ |

### 6.3 旧 Pd 表 5,400 缺口点名

旧表（`sec6_experiments.tex:503-513`）分项 10,800+10,800+5,400=27,000，比 pooled 32,400 少 **5,400**。缺口 = **`two_band_source` 层**（two_band 训练 → 宽带测试的离对角，180 格 ×30）：旧表每个臂只列了一个 two-band 方向，互补方向漏列。四层 Pd/FAR 重算见 `audit_probe/e3t_layer_agg.json`。

### 6.4 28,800 vs 32,400 唯一口径

- 28,800 = 旧 960 格 / 3-SNR（−5,0,10）切分；persisted 4 桶（−5,0,10,5）为 1,080 格 / **32,400**。
- 唯一口径采用 **32,400**；SM/正文的 28,800 应替换（PATCH B1）。

### 6.5 73,778 与臂帧数是两个量

- 设计量：`n_design = ⌈ln(2/δ)/(2ε²)⌉ = 73,778`（dev 标定样本）。
- 臂计数：`n_arm = cells × frames/cell` = 32,400（E3-T）/ 10,200（E3-D）/ 246,525（E4）。
- 臂计数不进入设计反解，故 `Σ臂` 不预期等于 73,778；E3-T 去重 32,400、三臂槽位 97,200，均不等于 73,778。

## 7. 复算入口

- `run_replay.py`：20k 三臂补充重放（`--n-t 20000 --n-dev 510`，种子 20261228）。
- `agg_layers.py` / `agg_twoband.py` / `agg_pd_table.py`：E3 persisted 分层聚合。
- `build_outputs.py`：由 `replay_raw.json` + `e3t_layer_agg.json` 生成 `results.json` / `results.csv`。
- `audit_probe/verify_out.py`：JSON 可解析、CSV 6 行、四层和=32,400、缺口 5,400、DKW=73,778 自检。

## Addendum (2026-12-28, Batch 3): the three-arm FAR is a resolution floor, not drift

The old reading of `results.json#r24_persisted_replay` ("systematic drift") is withdrawn.
A 1 % quantile estimated from 30 null frames can only return an extreme order statistic:
expected CDF position 30/31 = 0.9677, so the FAR floor is 1/31 = 3.2258 % whatever the noise
family. All three persisted arms sit on that floor (2.8235 / 3.5490 / 2.7941 %), including
same_family, which transfers nothing. Recalibration is 0.73 pp worse because the two rules
straddle the floor (-0.402 / +0.323 pp) and because per-cell bias/scale re-estimation gives
the recalibrated threshold 7.80x the scatter of the transferred one.

Resolution experiments (new package `../W10_resolution/`, gates pre-registered in
`audit/verify_1228/GATES_W10_resolution.md`): pooled 54,400-frame calibration -> 0.8346 %
(alpha=0.20) / 0.7996 % (alpha=0.45); per-cell 320-frame calibration -> 1.2978 % / 1.2812 %;
controlled replay of the 30-frame rules -> 3.5533 % and 3.0294 %, reproducing both persisted
arms. Tolerance is quoted as a 340-cell cluster bootstrap ([2.38,3.28] / [3.03,4.06] /
[1.84,3.82] %); the DKW radius 0.01355 is a uniform CDF band under i.i.d. frames and is no
longer used as a pointwise criterion.

Machine-readable pointer: `w10_resolution.json` in this directory.
