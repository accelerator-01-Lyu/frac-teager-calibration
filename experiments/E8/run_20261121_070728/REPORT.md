EXPLORATORY (E0 gate FAIL; not confirmatory)

# E8 REPORT — noise-domain shift zero-shot (P2 fallback)

_生成时间：2026-11-21 07:44:52 · run 目录：`run_20261121_070728` · 状态：**full**_

## 1. 任务口径（重要）

- 本实验为 **noise-domain shift（噪声域迁移）**，**不是 whisper 跨语料**。
  无第二 whisper 语料可用（wSPIRE/AISHELL6/CHAINS/Whi-Speech 均 blocked，见 DATA_FALLBACK_MATRIX.md §5），按 fallback 矩阵 P2 执行噪声域迁移。
- **源域（校准）**：MS-SNSD `noise_train` 噪声实例 + LibriSpeech **dev-clean** 语音按 SNR 混合；α、B̂、σ̂0、阈值仅在源域 calib noise-only 段校准。
- **目标域（测试）**：DEMAND 环境噪声 + LibriSpeech **test-clean** 语音，同 SNR 混合；目标域不参与任何校准，α 未用目标标签选取，PSD/B̂ 未用目标段估计。
- speaker-independent：dev-clean / test-clean 说话人交集为空（已校验）。

## 2. 覆盖范围

- seeds（固定 0–9）：10/10，实际 [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
- SNR 网格 (dB)：[-5.0, 0.0, 5.0, 10.0, 15.0]
- 目标环境：17/17 — ['DKITCHEN', 'DLIVING', 'DWASHING', 'NFIELD', 'NPARK', 'NRIVER', 'OHALLWAY', 'OMEETING', 'OOFFICE', 'PCAFETER', 'PRESTO', 'PSTATION', 'SPSQUARE', 'STRAFFIC', 'TBUS', 'TCAR', 'TMETRO']
- 校准 αD（源域 dev deflection argmax）：0.14

## 3. 主结果（primary detector: Z@αD）

| 域 | 噪声/语音 | mean AUC | SD | 95% CI (seed block) | 单元格数 |
|---|---|---|---|---|---|
| source | MS-SNSD noise_train + dev-clean | 0.8066 | 0.1399 | [0.7784, 0.8392] | 50 |
| target | DEMAND + test-clean | 0.8972 | 0.1089 | [0.8834, 0.9104] | 850 |

- **ΔAUC（target − source，池化）**：+0.0906，seed-block 95% CI [+0.0554, +0.1217]（n=10 seeds/格）。

### 3.1 环境级 target AUC

| DEMAND 环境 | mean AUC | 95% CI | 单元格数 |
|---|---|---|---|
| PRESTO | 0.7914 | [0.7704, 0.8128] | 50 |
| OMEETING | 0.8320 | [0.8070, 0.8552] | 50 |
| STRAFFIC | 0.8338 | [0.8098, 0.8588] | 50 |
| PCAFETER | 0.8360 | [0.8094, 0.8638] | 50 |
| NRIVER | 0.8436 | [0.8238, 0.8634] | 50 |
| PSTATION | 0.8468 | [0.8206, 0.8728] | 50 |
| DLIVING | 0.8574 | [0.8362, 0.8770] | 50 |
| NPARK | 0.8700 | [0.8394, 0.8992] | 50 |
| SPSQUARE | 0.8888 | [0.8634, 0.9102] | 50 |
| TMETRO | 0.8978 | [0.8768, 0.9170] | 50 |
| NFIELD | 0.9128 | [0.8946, 0.9312] | 50 |
| DWASHING | 0.9610 | [0.9570, 0.9652] | 50 |
| TCAR | 0.9678 | [0.9544, 0.9802] | 50 |
| OHALLWAY | 0.9696 | [0.9610, 0.9772] | 50 |
| TBUS | 0.9714 | [0.9596, 0.9824] | 50 |
| DKITCHEN | 0.9762 | [0.9634, 0.9864] | 50 |
| OOFFICE | 0.9958 | [0.9924, 0.9988] | 50 |

### 3.2 检测器对照（池化 AUC）

| detector | mean AUC | SD | mean EER | mean d′ |
|---|---|---|---|---|
| energy | 0.7892 | 0.1332 | 0.2581 | 1.0591 |
| raw_alphaD | 0.8922 | 0.1127 | 0.1537 | 1.4207 |
| teo_classical | 0.8746 | 0.1136 | 0.1677 | 1.0634 |
| z_a0.5 | 0.8803 | 0.1051 | 0.1597 | 1.4811 |
| z_a1.0 | 0.8746 | 0.1136 | 0.1677 | 1.0634 |
| z_a1.5 | 0.8580 | 0.1194 | 0.1881 | 0.8316 |
| z_alphaD | 0.8922 | 0.1127 | 0.1537 | 1.4207 |

## 4. 负控制

  - shuffle_labels: AUC 0.535 [perm min 0.280, max 0.790, n=20]
  - random_alpha: AUC 0.440
  - 注：本批次负控制为单次重复；pilot 阶段 shuffle 经 500 次置换零分布检验 （mean 0.494 / SD 0.125 / 95% [0.250, 0.743]），见 ITERATION_LOG.md。

## 5. 数据规模与划分

| n_utterances | n_speakers | n_noise_types | duration_hours | split |
|---|---|---|---|---|
| 18000（900 格 × 20 段，target-present/absent 各半） | source dev-clean 40；target test-clean 40（交集为空） | source MS-SNSD noise_train 128 实例；target DEMAND 17 环境 × 16 通道 | 2.5000（0.5 s/段） | source = dev-clean 70% calib / 30% eval + noise_train 70% calib / 30% eval；target = test-clean 全部 + DEMAND 全部；calib/eval 说话人与噪声文件互斥 |

## 6. 限制与适用边界

- **EXPLORATORY**：E0 帧级门禁 FAIL（0/8），E4/E5/E8 已降级为探索性，本结果不得作为 DT3 帧级检测增益的确认证据（E0_GATE_VERDICT.md §3）。
- 本迁移仅覆盖噪声域；语音域同为 LibriSpeech（英语 clean），结论不外推到跨语言、跨设备或 whisper 语音检测。
- 17/17 目标环境、10/10 seeds、5/5 SNR 格全部跑完；AUC 无 NaN、无有限性异常。
- 段长 0.5 s，帧 25 ms / 10 ms / 16 kHz；α 网格 [0,1.5] 步长 0.01。

## 7. 审计留痕

- 红线审计：源/目标噪声路径交集 0；目标说话人未进入源域 calib；α/B̂/σ̂0/τ 仅来自源域 calib noise-only。
- 批量化算子与 common.smfteo_core.psi_alpha 逐帧对拍：max rel diff 2.19e-16。
- 未删除坏种子、未换种子、未按 seed 挑选结果；未跑格如实标 not-run。

CONTRACT-COMPLIANCE: shared-core=True (operator/bias/alpha-grid/metrics imported from common); same-split=True (dev/test speaker-disjoint, verified empty overlap); same-threshold-rule=True (Gaussian tau on source calib noise-only, target never calibrated); same-alpha-grid=True ([0,1.5] step 0.01, selected on source dev only); same-metric-implementation=True (common.metrics AUC/EER/P_D/d′/balanced accuracy); fallback=P2 noise-domain shift (not whisper cross-corpus); partial=False.
