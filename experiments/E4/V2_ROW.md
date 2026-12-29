# E4 V2_ROW — 帧级 VAD benchmark 台账回填行（供 Organizer 统一回填；本代理不改根目录文件）

> 纪律：根目录 `NEGATIVE_ROOT_CAUSE.md` 不在本代理写入范围；本行台账文本在此落盘。
> v1 原判定与原数字原样保留，v2 仅追加。

## 台账行（markdown 表行）

| 实验 | 原判定与原数字 | 根因（机制层） | 证据（run 目录 + 文件 + 数字） | 理论升级 | 重跑计划（run_v2 命名） | 正文处置 | 最终判定 |
|---|---|---|---|---|---|---|---|
| **E4** 帧级说话人存在检测 `experiments/E4/run_full_20261121_065830/` → v2 `run_v2_20261121_123205/` | v1 `exploratory verdict: tie`，tag `exploratory-negative`：vs TEO AUC +0.02 计 4/5，EER 相对降 ≥10% 计 0/5，CI vs TEO 3/5 干净；60 句 utterance-level、speaker 不可辨。v2 speaker-independent full：2,620 句 / 80 spk（dev 40 / test 40，交集 0）/ 14 噪声 / 5 SNR / 493,050 帧；vs best baseline AUC +0.02 **0/5**，EER 相对降 ≥10% **0/5**，best-baseline 配对 CI 跨 0；Holm 仅对弱基线显著，对 energy/fixed_05 差为负且显著 | ① 帧级 FTEO 相对最强基线（energy / 固定阶 fixed_05）无可测增益：−5 dB 输 fixed_05（AUC 0.7495 vs 0.7586，EER 0.3169 vs 0.3060），10/15 dB 输 energy（AUC 0.9881/0.9992 vs 0.9930/0.9997，EER 0.0523/0.0214 vs 0.0489/0.0162）。② `score_d_star = ψ_d − B[a_d]` 相对 `raw_psi_d = ψ_d` 仅常数平移，秩 AUC/EER 平移不变，两者逐档恒等，d*−raw_ψ_d 对比恒 0，不构成独立增益。③ 高 SNR 落入 AUC≈1.0 天花板，阶间差被压缩；E0 帧聚合 N_eff 上游问题未解。④ 审计未发现基线泄漏/划分串味/种子异常/指标实现错误 | `E4/run_v2_20261121_123205/`：`summary.json`（verdict EXPLORATORY, scope_b_met=true）、`pooled_by_snr.csv`、`paired_diffs.csv`、`holm.csv`、`results.csv/json`、`manifest.json`、`inventory.json`；shuffle 控制 0.4996 / 0.5006 / 0.5005；独立复算 air_conditioner @−5 dB 7,068 帧 rank 0.7638 vs pairwise 0.7780，abs_diff 0.0142（400/类封顶子集）；pilot `run_v2_20261121_120124` 保留 | Scope A（theory + real-noise + edge implementation）锁定；`theory_v2.n_eff / null_variance / alpha_d_cv_corrected` 已接入，n_eff 272.07，κ_var 1.470，null std0 4.08e-4，cv_corrected α=1.50（边界）；α_D*=0.20，α_SNR*=0.01，ω_s=120 Hz；dev 经验 argmax D=1.50 / SNR=0.06（解析-经验分歧登记） | 按 2026-11-21 定稿指令：不达线即止，**不再跑第二轮 full、不换基线、不调阈值**；E4 不升 Scope B；未跑格为 0（`not_run=[]`） | **D1：帧级检测增益 claim 不进正文**，仅附录一行 exploratory benchmark；C7 瞬时/解析口径限瞬时纯音；E4 维持 exploratory 降级 | **EXPLORATORY (v2)：覆盖门禁 Scope B 达标，但成功线未过**；相对 best baseline 两支（AUC/EER）均未达线、CI 跨 0，negative-after-audit v2，不确认 DT3 帧级增益 |

## 同一行纯文本（回填粘贴用）

- **实验**: E4 帧级说话人存在检测；v1 `experiments/E4/run_full_20261121_065830/`；v2 `experiments/E4/run_v2_20261121_123205/`。
- **原判定**: v1 `exploratory verdict: tie`，`exploratory-negative`；vs TEO AUC +0.02 计 4/5，EER 相对降 ≥10% 计 0/5，CI vs TEO 3/5 干净；60 句 utterance-level、speaker 不可辨。
- **v2 覆盖**: 2,620 test 句 / 80 spk（dev-clean 40 校准，test-clean 40 评估，脚本断言交集 0）/ 14 噪声类 / SNR −5,0,5,10,15 dB 全 5 档 / 493,050 帧（每 SNR 98,610，2,620 clusters）；`not_run=[]`，`deadline_hit=false`，elapsed 4,450.4 s，bootstrap 1000 seed 20261121。
- **v2 主数字（d* vs best baseline，池化）**:
  - −5 dB vs fixed_05：AUC 0.7495 vs 0.7586（Δ −0.0091），EER 0.3169 vs 0.3060（相对 −3.55%），CI low −0.0258。
  - 0 dB vs raw_psi_d：AUC 0.8624 = 0.8624（Δ 0.0000），EER 0.2092 = 0.2092，CI 0.0000。
  - 5 dB vs raw_psi_d：AUC 0.9601 = 0.9601（Δ 0.0000），EER 0.1147 = 0.1147，CI 0.0000。
  - 10 dB vs energy：AUC 0.9881 vs 0.9930（Δ −0.0049），EER 0.0523 vs 0.0489（相对 −6.97%），CI low −0.0094。
  - 15 dB vs energy：AUC 0.9992 vs 0.9997（Δ −0.0004），EER 0.0214 vs 0.0162（相对 −31.46%），CI low −0.0010。
- **成功线（OR）**: AUC +0.02 0/5；EER 相对降 ≥10% 0/5；best-baseline 配对 CI 跨 0；Holm ≥1 条 p<0.05 为真，但显著对比仅 vs teo_a1 / fixed_15 / snr_star / hf_energy 等弱基线；vs energy / fixed_05 逐句 AUC 差为负且 Holm 后显著（−5 dB vs fixed_05 −0.0203, p_holm 1.45e-37；10 dB vs energy −0.0038, 1.71e-40；15 dB vs energy −0.0019, 7.06e-22）。
- **审计**: speaker 交集 0（inventory 断言）；shuffle 控制 d* 0.4996 / teo 0.5006 / energy 0.5005（|AUC−0.5|≤0.10 通过）；独立复算 abs_diff 0.0142（pairwise 400/类封顶子集，非全量外积）；α/B̂/σ₀/τ 仅 dev 校准，test 未参与。
- **机制判断**: 帧级 FTEO 相对能量/固定阶 TEO 无可测增益；d* 为 raw ψ_d 的常数平移（秩口径恒等）；高 SNR AUC 天花板压缩阶间差；E0 帧聚合 N_eff 上游问题未解。审计排除代码/数据/种子/基线/指标实现作为负结果来源。
- **已知登记瑕疵**: manifest `n_test_speakers=64` 为计数伪影，records/inventory 独立复核均为 test 40；早期缓存行帧封顶 24/24、resume7 起 18/18，池化帧混用两档；pairwise 复算为封顶子集。
- **判定变化**: v1 tie（utterance-level, 60 句）→ v2 speaker-independent full 仍 **EXPLORATORY**；覆盖门禁 Scope B 达标（2,620/80/14/5 SNR），但成功线未过，**不升 Scope B**。
- **是否进主 claim**: 否。帧级检测增益维持删除，仅附录一行 exploratory benchmark；E4 不构成 DT3 帧级增益的确认证据。
- **旧结果位置**: v1 `experiments/E4/run_full_20261121_065830/` 与 `NEGATIVE_AFTER_AUDIT.md` 原样保留；pilot `run_v2_20261121_120124/` 保留；v2 产物 `experiments/E4/run_v2_20261121_123205/`。

CONTRACT-COMPLIANCE: protocol_version=v2, supersedes=run_full_20261121_065830; shared_core=True, same_split=True, same_threshold_rule=True, same_alpha_grid=True, same_metric_implementation=True; dev-only calibration; test-clean never calibrated; bootstrap 1000 seed 20261121; speaker intersection 0; v1/pilot artifacts unchanged; verdict EXPLORATORY, Scope B not promoted.
