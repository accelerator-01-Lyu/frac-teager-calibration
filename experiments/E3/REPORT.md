# E3 — 跨噪声迁移 + PSD 敏感性 · REPORT

- 实验：E3 cross-noise transfer + PSD sensitivity（`EXPERIMENT_DESIGN.md` §4 E3；契约 §9 E3）
- 全量 run：`run_full_20261121_052853/`（`python run_e3.py --mode full`，elapsed 4403.74 s，exit 0）
- 数据版本：`synthetic-v1: 16kHz tone + 4 Gaussian colored-noise families`；真实噪声 DEMAND 17 环境（16 kHz mono int16，ch01.wav）
- 判定：**PASS_WITH_BOUNDARY**（宽带平稳族迁移达标；结构化双窄带源迁移崩塌与 −5 dB 入结构化目标的个别格为适用边界，非可修 bug）
- 生成时间：2026-11-21；RNG 种子 `20261121`；cluster bootstrap 1000 次，seed-realization 块级重采样

---

## 1. 结论摘要

1. **宽带平稳族（white / butterworth / pink）跨噪声迁移达标**：BB→BB within-cell 迁移差（transferred − oracle_test）n=560，mean **+0.0001**，min **−0.0156**，降幅 >0.03 的格占比 **0/560**，满足"平稳噪声跨迁移 AUC 降幅 ≤ 0.03"成功线。
2. **PSD 估计误差对 AUC 近乎不敏感**：oracle vs estimated 对角 AUC 差 mean **−0.0004**，SD **0.0028**（n=360）；注入 0→8.3% PSD 矩相对误差，AUC 曲线持平（0.859–0.957）。秩统计量对 B 常数平移不变，迁移成本体现在 **B 残差与经验 FAR**，而非 AUC。
3. **适用边界（如实标注，不泛化为"跨噪声不可行"）**：
   - 结构化双窄带（two_band）源：α_D\* 卡在网格边界 α=0.01（边界钳制，反例 e），迁移到 white/butterworth 崩塌至 AUC 0.595–0.606；within-cell 结构化源差 mean **−0.1874**，min **−0.470**，52.1% 格 < −0.03。
   - 宽带源 → two_band 目标：mean −0.0045，min **−0.0378**，3.3% 格（6/180，均为 −5 dB）略破 0.03 线。
   - transferred 臂经验 FAR 偏高（目标 1%/5% → 实测 **0.102 / 0.159**），B 相对残差重尾（mean 0.021，SD 1.210，区间 −6.937 ~ +7.976）；oracle/estimated 臂 FAR 0.015/0.080 与 0.010/0.051，校准良好。
4. **非平稳**：幅度调制（am_mod）与分段方差跳变（piecewise）三臂 AUC 0.965–0.970，未退化到随机；漂移（quarter-mean 相对漂移）mean 0.095、max 0.186。
5. **短窗单调退化**：10 ms（10 个载频周期）AUC 0.797–0.846；25 ms 0.859–0.952；50 ms 0.939–0.986。窗长 < 10 周期时检测能力明显下降。
6. **真实噪声（evaluated，17 环境 ≥8）**：合成训练 → DEMAND 真实测试 AUC 0.774（DKITCHEN）–0.996（TCAR），跨环境 mean 0.938；oracle 与 transferred AUC 相同，系秩统计量对 B 常数平移不变的预期行为，差异须看 B 残差/FAR。

## 2. 协议冻结（与 E1/E2 硬门禁工况一致）

| 项 | 值 |
|---|---|
| 采样率 / 载频 / 信号幅度 | 16 kHz / 1000 Hz / A_s=1.0（纯音 a·cos(2πf_s t)） |
| edge_frac | 0.20 |
| α 网格 | [0, 1.5] 步长 0.01（`core.alpha_grid`） |
| 主窗 / 短窗臂 | 25 ms；{10, 25, 50} ms |
| seeds | **20（0–19）全部跑、全部报**，`seed_expansion: "10->20, pre-registered"` |
| SNR 档 | {−5, 0, 10} dB |
| 每格样本 | r_per_class=30（H1）/30（H0），r_dev=30；dev noise-only 估 B̂/σ0，test 绝不校准 |
| bootstrap | 1000 次，seed-realization 块级重采样（块=seed，统计量=块 AUC 均值），95% CI |
| 噪声族 | white / butterworth（低通）/ pink（1/f）/ two_band（双窄带），参数同 E1 冻结工况 |

### 三臂分解（每格 train A → test B）

- `oracle_test`：B 用测试噪声 B 的解析 oracle PSD；σ0 来自 B dev noise-only（上界）。
- `estimated_test`：B 由 B dev noise-only Welch PSD 估计；σ0 来自 B dev（隔离 PSD 估计误差）。
- `transferred`：B/σ0 全部来自训练噪声 A dev noise-only（跨噪声迁移本体）。

## 3. 数据规模（每格口径，results.csv 实读）

| 字段 | 合成主线 | 真实噪声臂 |
|---|---|---|
| n_utterances | 60（30 H1 + 30 H0） | 60（10 seeds × 2 SNR × 30/类口径） |
| n_speakers | 0（合成探针，无真实说话人） | 0（DEMAND 环境噪声，无说话人划分） |
| n_noise_types | 1（该格测试噪声族） | 1（单环境 wav） |
| duration_hours | 0.000417（每格） | 同口径折算 |
| split | test（dev noise-only 仅用于 B/σ0 阈值估计） | test（合成训练 dev → 真实环境测试） |
| n_small | False（0 格样本不足） | False |

- 主线 main：**3240 行**；全表 **4562 行**；`per_seed.csv` **4560 行**，20 seeds 全覆盖；tags = main / psd_sweep / short_window / real_noise / negative_control。
- 真实臂：17 环境 × 40 行（10 seeds × 2 SNR × 2 臂）。

## 4. 迁移矩阵（transferred 臂，seeds/SNR 均值 AUC）

行 = 训练噪声 A，列 = 测试噪声 B。

| train \ test | butterworth | pink | two_band | white |
|---|---:|---:|---:|---:|
| butterworth | 0.980 | 0.986 | 0.949 | 0.972 |
| pink | 0.980 | 0.984 | 0.948 | 0.970 |
| two_band | **0.595** | 0.983 | 0.953 | **0.606** |
| white | 0.979 | 0.982 | 0.947 | 0.968 |

对照（按测试噪声 B 聚合）：

| 臂 | butterworth | pink | two_band | white |
|---|---:|---:|---:|---:|
| oracle_test | 0.980 | 0.984 | 0.953 | 0.969 |
| estimated_test | 0.980 | 0.982 | 0.951 | 0.969 |

### within-cell 迁移差（transferred − oracle_test）

| 口径 | n 格 | mean | min | 占比 < −0.03 |
|---|---:|---:|---:|---:|
| 全部 | 980 | −0.0466 | −0.470 | 13.4% |
| 宽带源（white/butterworth/pink） | 740 | −0.0010 | −0.0378 | 0.81%（6/740，均 −5 dB 入 two_band） |
| — 其中 BB→BB | 560 | +0.0001 | −0.0156 | 0% |
| — 其中 BB→two_band | 180 | −0.0045 | −0.0378 | 3.33% |
| 结构化源（two_band） | 240 | −0.1874 | −0.470 | 52.1% |

- 种子方向：宽带迁移差 per-seed 负号占比 **0.141**，中位数 **0.0**；无系统性单向崩塌。
- 对角匹配迁移差（transferred vs 同测试噪声对角参考）：mean −0.0631，median 0.0，max −0.4695，n=720，降幅 >0.03 占比 22.5%（全部来自 two_band 源）；−5 dB 档 mean −0.0687，median −0.0107，max −0.4246，占比 34.2%。
- CI：3240/3240 主线格 95% cluster-bootstrap CI 填充，平均宽 0.009。

## 5. PSD 误差敏感性（对角，扰动阶 + B）

注入 PSD 矩相对误差网格 {0, 5, 10, 20, 40}%（实测矩相对误差 0 → 8.3%），AUC 均值 ± SD：

| 训练噪声 | 0% | 5% | 10% | 20% | 40% |
|---|---:|---:|---:|---:|---:|
| butterworth | 0.941±0.021 | 0.941±0.021 | 0.941±0.021 | 0.942±0.021 | 0.943±0.020 |
| pink | 0.952±0.028 | 0.952±0.028 | 0.953±0.027 | 0.953±0.027 | 0.957±0.026 |
| two_band | 0.859±0.038 | 0.859±0.038 | 0.859±0.038 | 0.859±0.038 | 0.859±0.038 |
| white | 0.909±0.028 | 0.910±0.028 | 0.910±0.028 | 0.912±0.028 | 0.914±0.028 |

曲线：`fig_psd_error_curve.png`。结论：AUC 对 PSD 矩误差平坦；PSD 误差的传导通道是 B 校准残差与阈值 FAR，不是秩可分性。

## 6. 非平稳边界

| 模式 | oracle_test | estimated_test | transferred | 说明 |
|---|---:|---:|---:|---|
| am_mod（2 Hz，调制深度 0.5） | 0.969±0.047 | 0.970±0.046 | 0.969±0.047 | 未退化到随机 |
| piecewise（方差跳变 1.0→1.6） | 0.965±0.051 | 0.966±0.050 | 0.965±0.051 | 未退化到随机 |

- 段间漂移（quarter-mean 相对漂移）：mean **0.095**，max **0.186**（`ns_drift.csv`）。
- 图：`fig_nonstationary.png`。

## 7. 短窗退化边界（AUC ± SD，括号内为载频周期数）

| 测试噪声 | 10 ms（10） | 25 ms（25） | 50 ms（50） |
|---|---:|---:|---:|
| butterworth | 0.826±0.048 | 0.941±0.021 | 0.986±0.013 |
| pink | 0.846±0.028 | 0.952±0.028 | 0.985±0.014 |
| two_band | 0.797±0.039 | 0.859±0.038 | 0.939±0.025 |
| white | 0.802±0.049 | 0.909±0.028 | 0.967±0.022 |

单调退化成立；10 ms（10 周期）为可用下限附近，two_band 最差 0.797。图：`fig_short_window.png`。

## 8. 真实噪声（DEMAND，17 环境，evaluated）

合成白噪训练 → 真实环境测试，AUC 跨环境 **0.774 – 0.996**，mean 0.938：

| 环境 | AUC | 环境 | AUC |
|---|---:|---|---:|
| DKITCHEN | 0.774 | PCAFETER | 0.952 |
| DLIVING | 0.945 | PRESTO | 0.943 |
| DWASHING | 0.980 | PSTATION | 0.982 |
| NFIELD | 0.989 | SPSQUARE | 0.968 |
| NPARK_16k | 0.882 | STRAFFIC | 0.965 |
| NRIVER | 0.877 | TBUS | 0.968 |
| OHALLWAY_16k | 0.937 | TCAR | 0.996 |
| OMEETING | 0.920 | TMETRO | 0.923 |
| OOFFICE | 0.941 | | |

- 图：`fig_real_noise.png`。oracle_test 与 transferred AUC 相等（秩统计量对 B 常数平移不变），真实迁移代价看 B 残差/FAR；本臂种子取前 10、SNR {−5, 0}、r=30。
- 注：MS-SNSD 解压状态未阻塞本实验；真实线以 DEMAND 17 环境为准，未拿少量环境当全量。

## 9. 负控制与七步审计留痕

负控制（`negative_control` tag，n 见 results.csv）：

| 控制 | AUC | 判定 |
|---|---:|---|
| shuffle 标签 | 0.5856 | 在 [0.4, 0.6] 门禁内，通过 |
| random-α（打乱 α 与目标，仅诊断不门禁） | 0.790 | 保留音调能量可分性，不作 null-AUC 门禁（同 E2 约定） |

七步负结果审计（本实验未触发 `NEGATIVE_AFTER_AUDIT.md`：宽带主线不在 chance 水平）：

1. **代码正确性**：common 基座单测 6/6 PASS（本代理与审计各跑一次）；指标走 `common.metrics`；harness 三臂复用同一组 realization。
2. **数据完整性**：每格 60 条（30 H1/30 H0）；SNR 实际值记录；dev/test 划分不交叉；n_small=0；20 seeds 无删除、无替换、无按种子挑选。
3. **种子敏感性**：20 seeds 全报 mean/SD/CI/per-seed 方向；宽带迁移差负号占比 0.141、中位数 0.0；two_band 源崩塌在全部种子方向一致（结构性）。
4. **baseline 公平性**：同帧、同阈值规则、同训练噪声预算；oracle/estimated/transferred 共享 realization 集；α 网格一致；指标实现一致（manifest `contract_compliance`）。
5. **指标独立复算**：pairwise AUC 独立交叉核验，maxdiff **0.0**（`auc_indep_maxdiff`）。
6. **功效分析**：每格 60 样本 × 20 seeds × 3 SNR；bootstrap CI 平均宽 0.009；宽带主效应 CI 不跨 0。
7. **仍负才写 `NEGATIVE_AFTER_AUDIT.md`**：未触发。two_band 源崩塌经 audit-1（`scratch/audit_twoband.py`）定位为边界钳制优化器边界解（反例 e），非 PSD 估计/oracle/噪声生成/窗长缺陷；只修 bug、不补掩盖性样本。

## 10. 适用边界（如实标注）

- 结论限于 **1000 Hz 纯音 + 四类合成彩色噪声 + DEMAND 17 环境**；宽带平稳族之间迁移成立。
- 结构化窄带噪声作为**训练源**时阶选择落在网格边界，校准不可迁移；此类源不建议直接外推迁移。
- 极低 SNR（−5 dB）入结构化目标时个别格 AUC 降幅 0.031–0.038；transferred 臂阈值 FAR 显著上飘，部署前需用目标噪声 dev 重校 B/σ0。
- 窗长须 ≥10 个载频周期；10 ms 窗已接近退化下限。
- AUC 对 B 常数平移不敏感，评估迁移须同时报告 B 残差、经验 FAR、d′，不能只看 AUC。

## 11. 产物清单（`run_full_20261121_052853/`）

- 数据：`results.csv`（4562 行）、`results.json`、`per_seed.csv`（4560 行 / 20 seeds）、`manifest.json`、`orders.csv`、`ns_drift.csv`、`summary.json`
- 图：`fig_transfer_heatmap_oracle_test.png`、`fig_transfer_heatmap_estimated_test.png`、`fig_transfer_heatmap_transferred.png`、`fig_psd_error_curve.png`、`fig_short_window.png`、`fig_nonstationary.png`、`fig_real_noise.png`
- 脚本：`../run_e3.py`；审计脚本：`../scratch/audit_twoband.py`
- 历史归档：`run_pilot_20261121_041743/`（v2 误判留档）、`run_pilot_20261121_044542/`（pilot v3）；更早两次中止 run（pilot 035824、full v1 050758）未留归档目录，过程见 `ITERATION_LOG.md`

---

CONTRACT-COMPLIANCE: shared_core=true（核心算子/偏置/α 网格/点指标全部 import common，未另写一套）; same_split=true（三臂共享同一 realization 集，dev noise-only 估 B̂/σ0，test 不校准）; same_threshold_rule=true（dev 阈值规则一致，FAR 0.01/0.05 同口径）; same_alpha_grid=true（[0,1.5] step 0.01）; same_metric_implementation=true（AUC/EER/P_D@1%/5%/d′ 走 common.metrics，pairwise 独立复算 maxdiff 0.0）; n_seeds=20（0–19 全跑全报，per_seed.csv 覆盖 20 seeds，seed_expansion="10->20, pre-registered"）; bootstrap=1000 次 seed-realization 块级重采样，95% CI，无 frame 级独立重采样; negative_control=shuffle 0.5856 门禁通过，random-α 仅诊断; PSD 误差–AUC 曲线已出图; 迁移矩阵 4×4 完整; 非平稳/短窗边界如实标注; 真实噪声 17 环境 evaluated（≥8），未拿少量环境当全量; 只写 E3/，未动 13_SMFTEO_Manuscript、common/* 与契约; NEGATIVE_AFTER_AUDIT.md 未触发（宽带主线非 chance 水平）; verdict=PASS_WITH_BOUNDARY。
