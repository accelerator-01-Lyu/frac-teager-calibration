# E0 — 合成理论自检报告（synthetic theory self-check）

- **Run**: `run_20261121_035618`（mode=full，20 seeds 0–19，预注册扩样 10→20）
- **数据版本**: `synth-16k-N1024-edge20pct-carrier312.5Hz-bin20-SNR0dB-bands-v2`
- **结论（契约字面门禁，帧级部署检测器）**: **FAIL** — 8 个 (noise, signal) 单元格中 0 个同时通过三条门禁；按契约 §82/§92，**建议冻结 E4/E5/E8，报 blocked**。
- **理论标定口径（§2.6 瞬时 MC 挠度）**: 纯音 4 类中 3 类 argmax 误差 ≤0.05（white 0.020、butterworth 0.030、pink 0.030；two_band 0.010 但方差标定未过）；AM-FM 不在纯音 FOC 适用范围，单列。两套口径分开报告，未合并为 PASS。

## 1. 锁定协议（manifest 同步记录）

| 项 | 值 |
|---|---|
| 采样率 / 帧长 | 16000 Hz / 1024 点（64 ms，20.0 个载频周期/帧） |
| 载频 | 312.5 Hz = FFT bin 20（bin 对齐，无矩形窗泄漏） |
| 边缘剔除 | edge_frac 0.20（FFT 环绕暂态） |
| SNR | 0 dB（信号缩放、噪声电平保持不变） |
| α 网格 | [0, 1.5]，步长 0.01，151 点（`core.alpha_grid()`，未截断） |
| 划分 | 每 cell：dev null 80（仅估 B̂/σ̂₀）、test null 120、test H1 120 |
| seeds | 0–19 全部运行、全部报告；无删种子、无换种子 |
| 噪声 | white / butterworth(order 2, 450 Hz) / pink(50–600 Hz) / two_band(200–400 Hz, bw 40) |
| 信号 | tone（已知 f_s）、窄带 AM-FM（f0=312.5, FM 30 Hz@5 Hz, AM 0.3@3 Hz） |
| 规模 | 51200 条合成实现，0.910 小时等效语音；n_speakers=0（合成） |

## 2. 主结果表（20 seeds 池化，帧级检测器）

门禁：err ≤ 0.05；gain = AUC(peak) − AUC(α=1) ≥ 0.02；方差 rel-err（α≥0.10 均值）≤ 0.10。

| noise | signal | α_D* 预测 | α_AUC peak（帧级） | err 帧级 | α_Dinst（MC 瞬时） | err 瞬时 | AUC(D*) | AUC(α=1) | AUC(peak) | gain | varRel | 帧级一致 ≤0.05 | 瞬时一致 ≤0.05 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| white | tone | 0.43 | 0.21 | 0.220 | 0.41 | 0.020 | 0.9978 | 0.9829 | 0.9987 | 0.0158 | 0.052 | 0/20 | 20/20 |
| white | amfm | 0.43 | 0.25 | 0.180 | 0.68 | 0.250 | 0.9988 | 0.9962 | 0.9990 | 0.0028 | 0.052 | 0/20 | 0/20 |
| butterworth | tone | 0.35 | 0.24 | 0.110 | 0.32 | 0.030 | 0.9991 | 0.9785 | 0.9993 | 0.0208 | 0.086 | 1/20 | 20/20 |
| butterworth | amfm | 0.35 | 0.29 | 0.060 | 0.38 | 0.030 | 0.9999 | 0.9970 | 0.9999 | 0.0029 | 0.086 | 0/20 | 20/20 |
| pink | tone | 0.62 | 0.23 | 0.390 | 0.59 | 0.030 | 0.9993 | 0.9970 | 0.9997 | 0.0027 | 0.027 | 0/20 | 13/20 |
| pink | amfm | 0.62 | 0.40 | 0.220 | 0.92 | 0.300 | 1.0000 | 0.9999 | 1.0000 | 0.0001 | 0.027 | 0/20 | 0/20 |
| two_band | tone | 0.39 | 0.06 | 0.330 | 0.40 | 0.010 | 0.9991 | 0.9924 | 0.9996 | 0.0072 | 0.117 | 0/20 | 7/20 |
| two_band | amfm | 0.39 | 0.44 | 0.050 | 1.16 | 0.770 | 0.9888 | 0.9869 | 0.9888 | 0.0019 | 0.117 | 2/20 | 0/20 |

### 2.1 逐 seed 统计（mean / SD / 95% CI / 方向一致率）

| noise | signal | 帧级 \|diff\| mean (SD), 95% CI | 瞬时 \|diff\| mean (SD), 95% CI |
|---|---|---|---|
| white | tone | 0.237 (0.053), [0.213, 0.262] | 0.022 (0.013), [0.017, 0.028] |
| white | amfm | 0.231 (0.066), [0.200, 0.262] | 0.253 (0.017), [0.245, 0.261] |
| butterworth | tone | 0.154 (0.063), [0.124, 0.183] | 0.033 (0.008), [0.030, 0.037] |
| butterworth | amfm | 0.180 (0.064), [0.151, 0.210] | 0.033 (0.007), [0.030, 0.036] |
| pink | tone | 0.469 (0.130), [0.409, 0.530] | 0.037 (0.026), [0.025, 0.049] |
| pink | amfm | 0.499 (0.130), [0.438, 0.559] | 0.295 (0.013), [0.289, 0.301] |
| two_band | tone | 0.349 (0.060), [0.320, 0.377] | 0.078 (0.043), [0.057, 0.098] |
| two_band | amfm | 0.295 (0.186), [0.207, 0.382] | 0.764 (0.023), [0.753, 0.774] |

### 2.2 增益 bootstrap（1000 cluster bootstrap，seed 20261121，AUC(D*)−AUC(α=1)）

| noise | signal | gain point | 95% CI |
|---|---|---|---|
| white | tone | 0.0149 | [0.0127, 0.0174] |
| white | amfm | 0.0026 | [0.0020, 0.0033] |
| butterworth | tone | 0.0206 | [0.0178, 0.0238] |
| butterworth | amfm | 0.0029 | [0.0021, 0.0038] |
| pink | tone | 0.0022 | [0.0016, 0.0029] |
| pink | amfm | 0.0001 | [0.0000, 0.0001] |
| two_band | tone | 0.0067 | [0.0055, 0.0082] |
| two_band | amfm | 0.0019 | [0.0011, 0.0027] |

仅 butterworth tone 的增益点估计 ≥0.02，其 CI 下界 0.0178 仍跨 0.02；其余 7 格 CI 整体低于 0.02。

## 3. 门禁逐项判定

| noise | signal | err 帧级 ≤0.05 | err 瞬时 ≤0.05 | gain ≥0.02 | varRel ≤0.10 | 单元格判定 |
|---|---|---|---|---|---|---|
| white | tone | ✗ | ✓ | ✗ | ✓ | FAIL |
| white | amfm | ✗ | ✗ | ✗ | ✓ | FAIL |
| butterworth | tone | ✗ | ✓ | ✓（CI 跨线） | ✓ | FAIL（err 帧级） |
| butterworth | amfm | ✗ | ✓ | ✗ | ✓ | FAIL |
| pink | tone | ✗ | ✓ | ✗ | ✓ | FAIL |
| pink | amfm | ✗ | ✗ | ✗ | ✓ | FAIL |
| two_band | tone | ✗ | ✓ | ✗ | ✗ | FAIL |
| two_band | amfm | ✓ | ✗ | ✗ | ✗ | FAIL |

- 方差标定（α≥0.10 主口径）：white 0.052、butterworth 0.086、pink 0.027 通过；**two_band 0.117 未过**。rel>0.10 的格集中在 α≤0.12 可去奇点区（α→0, Ψ₀≡0），全网格 rel-mean 一并入 `results.csv`。
- 网格触边：8 格均未命中 α=0 或 1.5。
- AUC 平台：160/160 个 seed 出现相邻 α AUC 差 <1e-3 连续 ≥5 格（最长 150 格）；帧级 AUC argmax 在平台上不唯一，定位同时报挠度 argmax（帧级 D 与 MC 瞬时 D 两版）。

## 4. 负控制与基线

- Label-shuffle AUC = 0.5002（SD 0.0079）✓ 随机水平。
- Random-α ablation AUC = 0.793（信号在随机 α 混合下仍可分；非标签零控制）。
- Energy 基线 AUC ≈ 1.000（全部 8 格）；whitened GLRT：tone 4 格 ≈1.000，amfm 0.874 / 0.878 / 0.909 / 0.991。0 dB 下全局顶格，AUC 增益被天花板压缩，非本算子独有偏置。

## 5. 失败归因（证据链，详见 NEGATIVE_AFTER_AUDIT.md）

1. **AUC 天花板压缩增益**：经验分离度远高于 Gaussian 挠度预测（理论 AUC_th(D*) 0.73–0.81，经验 AUC 0.99+）；rank 统计在重尾零假设下把两类都推到 >0.98，peak 与 α=1 的差被压到 0.000–0.021。
2. **帧聚合使帧级最优 α 左移**：§2.6 工作式是**瞬时** Ψ(n) 二次型方差；帧均值聚合时高-α Ψ 相关长度变长、N_eff 下降，高-α 方差被平均得更少，帧级方差形状上移，D/AUC 峰值相对瞬时理论峰值左移。实测 N_eff：white α=0.10 ≈173，α=1.00 ≈25.5。
3. **AM-FM 超出纯音 FOC 适用范围**：α_D* 的 FOC 建立在恒定载频 μ_s = sin²(πα/2)·a²·ω_s^{2α} 上；AM-FM 瞬时频率时变，该信号项不成立，瞬时挠度峰值移向高 α（0.68 / 0.38 / 0.92 / 1.16）。此为理论适用边界，不计入纯音自检失败。
4. **two_band 方差标定 11.7%**：窄带 PSD 在 N=1024 频点上矩估计对 bin 分辨率敏感；设计 PSD 与实现噪声矩存在系统偏差。common 未改，留待 organizer 裁决（关联 E0-ISS-001）。

## 6. 理论自洽部分（不可掩盖）

- 纯音 4 格中，MC 瞬时挠度 argmax 与 §2.6+FOC 预测的 α_D*：white 0.41 vs 0.43（0.020，20/20 种子一致）、butterworth 0.32 vs 0.35（0.030，20/20）、pink 0.59 vs 0.62（0.030，13/20）、two_band 0.40 vs 0.39（0.010 池化，7/20）。
- 逐 α 数值上 D_mc_inst 与 D_th 贴合（white α=0.43：0.959 vs 0.958；α=1.00：0.722 vs 0.747；butterworth α=0.30：0.860 vs 0.841；α=1.00：0.213 vs 0.231）。
- DT1（理论 D 与 AUC_th argmax 重合）8/8 成立；DT2（α_D* ≠ α_SNR*）8/8 成立；DT5（empirical D 与 AUC argmax 重合）仅 2/8（butterworth 两格），其余受帧聚合与平台影响。

## 7. 产物清单（`run_20261121_035618/`）

- `results.csv` / `results.json`：25368 行（160 cell × 151 α + 8 池化 × 151 α）
- `per_seed.csv`：160 行，列 seed, noise_type, signal_type, alpha_pred, alpha_emp_peak, abs_diff, auc_pred, auc_alpha1, auc_peak, grid_edge, plateau, verdict, alpha_emp_Dinst, abs_diff_Dinst
- `manifest.json`：`seed_expansion: "10->20, pre-registered"`，`n_seeds: 20`
- `curves.json`：理论 B / var_work / D / AUC_th 全网格
- `fig_alpha_auc.png`、`fig_alpha_deflection.png`（帧级 D + MC 瞬时 D + 理论 D）、`fig_pred_vs_emp.png`
- `../STATUS.md`、`../ITERATION_LOG.md`、`../NEGATIVE_AFTER_AUDIT.md`

## 8. 复算与审计记录

- 独立 Mann–Whitney U 复算 AUC（`scipy.stats.mannwhitneyu`）：12 个抽样 α × 2 噪声，与 `metrics.auc_rank` 逐格差 0.00e+00。
- d′ 曲线排序与 AUC 一致；单元测试 6/6 PASS（common 未改）。
- 七步审计见 `NEGATIVE_AFTER_AUDIT.md`；未改 α 网格、未换种子、未删负格、未调门禁阈值。

CONTRACT-COMPLIANCE: shared_core_used=True（算子/乘子主值分支/偏置/方差工作式/α 网格/指标全部 import experiments/common，harness 仅向量化装配）；same_split=True（dev null 仅校准 B̂/σ̂₀，test 不校准）；same_threshold_rule=True（dev noise-only 校准）；same_alpha_grid=True（core.alpha_grid 151 点）；same_metric_implementation=True（metrics.auc_rank/eer/pd_at_far/dprime/cluster_bootstrap）。

---

## v2 复审：负结果追溯（run_v2_20261121_120221）

- **v2 run**: `run_v2_20261121_120221`（mode=full-v2，20 seeds 0–19，4 噪声 × tone/amfm）
- **supersedes**: `run_20261121_035618`（旧 run 目录与旧 REPORT 数字原样保留，未改一个数字）
- **改动类型**: 理论升级（RERUN_PROTOCOL_v2 §2.3 第三类）——仅接入 `theory_v2.py` 的 P1 N_eff/κ_var 修正、P3 修正 H0 方差、P2 变 CV 检测最优阶；种子、划分、α 网格 151 点、帧 25/10 ms、FFT 512/1024、指标、baseline、阈值全部冻结。
- **经验数据来源**: AUC / D / 增益 / per-seed 峰值曲线冻结自旧 run（同一批确定性种子实现）；test-null 帧均值方差按相同种子偏移补跑（每噪声 2400 条 null，信号无关）；H1 与 baseline 未重跑。
- **理论链（v2）**: `n_eff(α, N_inner=614, win=400, hop=160, psd_fn)` → `(N_eff, κ_var)`；`CV_inst(α)=√var_work(α)/B(α)`（Isserlis 工作式比值，不做 MC 截断）；`σ₀²_v2(α)=B²·CV_inst²/N_eff = var_work/N_eff`；`D_v2(α)=μ_s(α)/σ₀_v2(α)`；`α_D*_v2 = argmax D_v2`（`alpha_d_cv_corrected`，deflection 模式）。
- **耗时**: 519.9 s（含 4 噪声 null 方差补跑与 1×1 独立复核）；n_rows=1208（8 格 × 151 α）。

### v2.1 判据修订登记（§11.4）

- **旧判据原文（契约 §9 / DESIGN §4.1，原样保留）**: 单格成功线 `|α_pred−α_emp| ≤ 0.05`；峰值增益 `AUC(peak) − AUC(α=1) ≥ 0.02`；MC 方差标定相对误差 `≤ 10%`。止损线：峰值误差 >0.05 或增益 <0.02 → FAIL，冻结 E4/E5/E8。
- **新判据（v2，阈值不变）**: 阈值仍为 0.05 / 0.02 / 10%；仅替换预测输入——α_pred 取 `α_D*_v2`（N_eff 修正方差 + 变 CV 挠度目标），方差参考取 `σ₀²_v2 = var_work/N_eff`，对照经验帧均值零假设方差 `Var(Z_null)`。
- **修订理由**: 本轮只修方差/选阶输入（P1/P2/P3），**未修订任何阈值**；0.05 / 0.02 / 10% 与 v1 完全一致，harness 内无静默放宽。旧判据结果在下表并列保留。

### v2.2 主结果表（20 seeds 池化；旧判据 / 新判据并列）

| noise | signal | α_D* 旧 | α_D* v2 | α_AUC 经验 | err 旧 | err v2 | α_Dinst | err 瞬时(旧) | err 瞬时(v2) | gain | gain 95% CI | varRel 旧 | varRel v2 | 一致 旧 | 一致 v2 | 旧判定 | v2 判定 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| white | tone | 0.43 | 0.29 | 0.21 | 0.220 | 0.080 | 0.41 | 0.020 | 0.120 | 0.0158 | [0.0127, 0.0174] | 0.052 | 0.658 | 0/20 | 5/20 | FAIL | FAIL |
| white | amfm | 0.43 | 0.29 | 0.25 | 0.180 | 0.040 | 0.68 | 0.250 | 0.390 | 0.0028 | [0.0020, 0.0033] | 0.052 | 0.658 | 0/20 | 4/20 | FAIL | FAIL |
| butterworth | tone | 0.35 | 0.28 | 0.24 | 0.110 | 0.040 | 0.32 | 0.030 | 0.040 | 0.0208 | [0.0178, 0.0238] | 0.086 | 30.490（中位 0.701，max 537.8） | 1/20 | 3/20 | FAIL | FAIL |
| butterworth | amfm | 0.35 | 0.28 | 0.29 | 0.060 | 0.010 | 0.38 | 0.030 | 0.100 | 0.0029 | [0.0021, 0.0038] | 0.086 | 30.490（中位 0.701） | 0/20 | 5/20 | FAIL | FAIL |
| pink | tone | 0.62 | 0.08 | 0.23 | 0.390 | 0.150 | 0.59 | 0.030 | 0.510 | 0.0027 | [0.0016, 0.0029] | 0.027 | 0.713 | 0/20 | 9/20 | FAIL | FAIL |
| pink | amfm | 0.62 | 0.08 | 0.40 | 0.220 | 0.320 | 0.92 | 0.300 | 0.840 | 0.0001 | [0.0000, 0.0001] | 0.027 | 0.713 | 0/20 | 14/20 | FAIL | FAIL |
| two_band | tone | 0.39 | 0.03 | 0.06 | 0.330 | 0.030 | 0.40 | 0.010 | 0.370 | 0.0072 | [0.0055, 0.0082] | 0.117 | 0.750 | 0/20 | 15/20 | FAIL | FAIL |
| two_band | amfm | 0.39 | 0.03 | 0.44 | 0.050 | 0.410 | 1.16 | 0.770 | 1.130 | 0.0019 | [0.0011, 0.0027] | 0.117 | 0.750 | 2/20 | 6/20 | FAIL | FAIL |

- **旧判据门禁**: 0/8 PASS（与 v1 记录一致；旧链复算 α_D* 0.43/0.35/0.62/0.39 与旧 manifest 逐噪声吻合）。
- **新判据门禁**: **0/8 PASS**。err v2 ≤0.05 计 4/8（white amfm、butterworth tone、butterworth amfm、two_band tone）；gain ≥0.02 仅 butterworth tone 点估计 0.0208，其 95% CI [0.0178, 0.0238] 仍跨 0.02 线；varRel v2 ≤0.10 计 **0/8**。
- **瞬时/解析口径复核**: 冻结 MC 瞬时挠度 argmax 对照旧预测：纯音 white 0.020 / butterworth 0.030 / pink 0.030 / two_band 0.010（3/4 ≤0.05，two_band 方差标定旧判据未过）；对照 v2 预测仅 butterworth tone 0.040 ≤0.05。AM-FM 四格瞬时误差 0.10–1.13，仍在恒定载频 FOC 适用域外。

### v2.3 方差标定与 N_eff 锚点（P1 工作式尺度核查）

经验帧均值方差 `Var_frame` 与瞬时 MC 方差 `var_inst_mc` 之比给出经验 N_eff：

| noise | N_eff 经验 α=0.10 | N_eff 经验 α=1.00 | N_eff 工作式 α=0.10 | N_eff 工作式 α=1.00 |
|---|---|---|---|---|
| white | 189.2 | 24.8 | 511.3 | 82.8 |
| butterworth | 198.0 | 229.8 | 511.5 | 83.3 |
| pink | 53.8 | 22.7 | 510.0 | 79.9 |
| two_band | 30.8 | 16.5 | 511.2 | 82.7 |

- 工作式复现 **方向**（N_eff 随 α 下降、κ_var 随 α 上升；white 经验 189/24.8 与旧 run 实测 173/25.5 同量级），但 **绝对尺度偏高约 3 倍**（provisional ρ̄_s=ρ̄_f=0.90 上界，C2 未闭合）；pink/two_band 低 α 经验 N_eff 仅 30–54，窄带/1/f 长记忆未被带宽钩子充分刻画。
- var0_v2 ≡ var_work/N_eff（恒等式逐格核对 ratio=1.000）；经验帧方差与预测帧方差相对误差：white 0.658、pink 0.713、two_band 0.750，butterworth 均值 30.49（高 α 爆炸 bin 主导，中位 0.701）。
- **重叠项敏感性（诊断，非门禁口径）**: E0 合成实现为单条 1024 样本帧、统计量为内部均值，无相邻帧；若令 hop=win（o=0，关闭 ρ_f），α_D*_v2：white 0.32、butterworth 0.30、pink 0.27、two_band 0.04。主口径仍按 THEORY_UPGRADE §4 取契约帧参数 win=400/hop=160；ρ_f 在单帧合成统计量上的适用性列为未决项。

### v2.4 负控制、基线与独立复算

- Label-shuffle AUC = 0.5002（SD 0.0079，冻结自旧 run 同批分数）✓ 随机水平；random-α ablation 0.793（非标签零控制）。
- Energy ≈1.000 全部 8 格；whitened GLRT tone ≈1.000、amfm 0.874–0.909（two_band amfm 0.991）；同划分同实现，baseline 未弱化。
- **独立复算**: white tone seed 0 全格重生成，`scipy.stats.mannwhitneyu` 独立 AUC 与 `metrics.auc_rank` 逐抽样 α 差 **0.00e+00**；该 seed 经验峰值 α=0.18，与旧 `per_seed.csv` 记录一致。
- 增益 bootstrap（1000 cluster，seed 20261121，冻结自旧 run）：除 butterworth tone 外 7 格 CI 上界 ≤0.0082；样本量足以检出 ≥0.02 增益而未检出。

### v2.5 七步负结果审计（v2，negative-after-audit）

1. **代码正确性**: v2 链恒等式 var0_v2=var_work/N_eff 逐格 ratio=1.000；旧链复算 α_D* 与旧 manifest 逐噪声吻合；MWU 独立差 0.00。numpy 2.x 下 `np.trapz→np.trapezoid` 为 runner 进程内兼容垫片，common 源文件未改。未发现 v2 接入引入的公式/bin/帧长类 bug。
2. **数据完整性**: 20 seeds 0–19 全跑全报；null 补跑种子偏移 base+5000+j 与旧 harness 一致；dev 仅校准 B̂/σ̂₀，test 不校准；无删种子、无挑格。
3. **种子敏感性**: v2 逐 seed 方向一致率 3–15/20；pooled 误差方向不依赖个别种子。
4. **Baseline 公平性**: 同划分、同实现、同前置；0 dB 全局顶格是 SNR/难度现象，非本算子被不公对照。
5. **指标独立复算**: MWU AUC 差 0.00；d′ 排序与 AUC 一致（旧审计结论沿用）；方差热点集中 α≤0.12 可去奇点区。
6. **功效分析**: 2400 null + 2400 H1 池化/格；7/8 增益 CI 上界 <0.02；天花板 regime 下阶间差不可测，理论修正不改变秩饱和。
7. **仍为负——替代解释排查**:
   - **P1 工作式尺度未标定**（主因）：ρ̄ 上界 provisional，N_eff 工作值偏大约 3 倍，帧方差标定 0/8 不过；属 C2 开放余项，非实现错误。
   - **AUC 天花板压缩增益**：0 dB 经验 AUC >0.98，阶间差压至 0.0001–0.0208；N_eff 修正不改变秩统计饱和。
   - **AM-FM 出界**：时变载频使恒定载频 μ_s 项不成立，v2 挠度峰值继续移向高 α。
   - **窄带/1/f 长记忆**：pink/two_band 经验 N_eff 低，带宽钩子 β_bw 未充分刻画。
   - **ρ_f 帧间重叠项**在单帧合成统计量上缺对应实现；o=0 敏感性改善 pink 选阶，但主口径保持契约帧参数。

### v2.6 判定与正文处置

- **最终判定**: **negative-after-audit (v2)**——旧判据 0/8 FAIL，新判据 **0/8 FAIL**；两套数字并列保留。
- **D1 处置（对齐 PAPER_SCOPE_DECISION §2）**: 帧级 claim 继续从正文删除，只留附录一行；C7 瞬时/解析口径维持进正文（限瞬时纯音）。v2 未满足复活条件（新判据下通过且旧 FAIL 同列），E4/E5/E8 维持 exploratory/blocked 降级。
- **旧负结果保留位置**: `run_20261121_035618/REPORT.md` §2–§8、`NEGATIVE_AFTER_AUDIT.md`、`per_seed.csv`；本 v2 节不回调、不粉饰上述任何旧数字。
- **产物**（`run_v2_20261121_120221/`）: `results.csv` / `results.json`（1208 行）、`per_seed_v2.csv`（160 行）、`manifest.json`（`protocol_version="v2"`、`theory_v2_commit`、`supersedes`、`n_seeds=20`）。

CONTRACT-COMPLIANCE v2: shared_core_used=True（算子/乘子/偏置/矩/网格/指标仍 import experiments/common，v2 仅新增 theory_v2 工作式接入）；same_split=True（dev null 仅校准，test 不校准）；same_threshold_rule=True（0.05/0.02/10% 未放宽）；same_alpha_grid=True（151 点锁定）；same_metric_implementation=True（auc_rank/eer/pd_at_far/dprime/cluster_bootstrap 沿用）；theory_upgrade_only=True；old_run_untouched=True；thresholds_relaxed=False。
