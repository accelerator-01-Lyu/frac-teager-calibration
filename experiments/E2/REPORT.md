# E2 偏置校正消融 — 报告

**实验:** E2 bias-correction ablation（raw Ψ / Z=Ψ−B / R=Z/B / max(Z,0)）
**状态:** v2 **full coverage 400/400**（`run_v2_20261121_120003/`，见 §8；pooled 分数库覆盖 16 个侧车种子）；旧 `run_full_20261121_065854/` 为 full-partial 时间盒收口，其数字原地保留、不改写。
**全量 run:** `run_full_20261121_065854/`（checkpoint  consolidation；20 seeds 中 white 全部完成，butterworth 仅 seed 0–1，pink / two_band 未跑）
**pilot run:** `run_pilot_20261121_035942/`（v4，PASS-conditional；pooled 跨噪声臂证据来自此 run）
**负结果审计:** 见 §6 七步审计；未写 `NEGATIVE_AFTER_AUDIT.md`（per-cell 零增益为秩不变定理，非审计干净的负结果；pooled 臂为正证据）

## 1. 结论

- **Per-cell（同质噪声格内）：raw / Z / R 三种分数 AUC 逐格恒等。** 218 个 cell-arm 的配对差 Z−raw = 0.000，CI [0.000, 0.000]；Z−R = 0.000。这是 **AUC 秩不变性**的直接推论：同一帧内减去常数 B 不改变排序，除以正数 B 也不改变排序；它是定理恒等，**不是代码 bug**（逐帧恒等式核验 `check_z_identity_maxerr = 0`，样本 Ψ/B/Z 三数落盘）。
- **跨异质噪声池化（POOLED，次要臂，pilot v4 5 seeds 证据）：校正带来正增益。** Z−raw pooled 均值 **+0.1278**，95% CI **[0.1211, 0.1338]**；−5 dB 分臂：oracle **+0.1308 [0.1146, 0.1465]**，estimated **+0.1481 [0.1327, 0.1637]**；5 dB +0.2435 / +0.2444；15 dB 天花板差 0。raw 在 pooled 池里按噪声族 null 偏置分层，Z 用各自 dev B 中心化后去掉该族间混淆——这是偏置校正的实际作用点。
- **white 20 seeds 主指标（oracle / estimated 两臂几乎重合）：** −5 dB AUC **0.8782（SD 0.0211）**，EER 0.2058，P_D@1% 0.3683，P_D@5% 0.5950，d′ 1.639；0 dB AUC **0.9986（SD 0.0021）**，EER 0.0142，P_D@5% 0.9925；≥5 dB 全部天花板 AUC=1.0。可区分 regime 仅 −5 / 0 dB。
- **截断正偏 δ=E[Z^-]，Z^-=max(−Z,0)≥0（Prop. 6(b)），white 20 seeds：** oracle 臂 δ_H0 由 −5 dB **8.593** 降到 15 dB **0.089**；estimated 臂由 **12.437** 降到 **0.129**；δ_H1 均值 0.152（oracle）/ 0.275（estimated）。δ 随 null  spread 收缩，H1 侧负质量很小。
- **B 估计残差（dev null 经验 B_emp 相对理论/估计 B）：** oracle 臂 mean **+1.16%**，max **+7.00%**；estimated 臂 mean **−3.51%**，min **−6.99%**。oracle 残差为 dev 60 次抽样波动（跨 SNR 同值）；estimated 臂 B̂ 系统性偏高约 3.5%，对应 mean_Z_H0 = −1.61（oracle +0.52，接近无偏）。
- **高 SNR 回归：** ≥5 dB 四分数全部天花板 1.0，Z 相对 raw 掉点 0.000，**未观察到 >0.02 的回归**。
- **负控制：** shuffle 标签 AUC **0.4947**（∈[0.4,0.6]，未见标签泄漏）；random-α AUC **0.6967**（出带，口径见 §5：纯音 Ψ(s) 对 α∈(0,1.5] 恒正，随机阶不能消除信号存在性信息；代码路径无 test 统计参与 α/σ̂0 选择）。

## 2. 工况与样本（契约 §4/§5）

| 项 | 值 |
|---|---|
| 采样率 | 16 kHz |
| 信号 | 300 Hz 纯音，幅度 1.0，相位 0 |
| 帧长 | 1024 样本 = 64 ms；edge_frac=0.20 |
| α 网格 | [0, 1.5] 步长 0.01（`core.alpha_grid()`），α_D* 每噪声取 oracle 设计矩 deflection 最优 |
| seeds | 预注册 20（0–19），`seed_expansion="10->20, pre-registered"`，`n_seeds=20`；**本次完成度：white 20/20，butterworth 2/20（seed 0,1），pink 0/20，two_band 0/20** |
| 每格样本 | R=60 realization/class，dev=60 noise-only；cluster bootstrap 1000 次按 realization 簇 |
| 噪声族 | white（600 Hz 带限）、butterworth（2 阶 450 Hz）已部分跑；pink（50–600 Hz）、two_band（200/400 Hz，带宽 40 Hz）`not-run (time-boxed)` |
| 合成元数据 | n_utterances=120/行，n_speakers=0，n_noise_types=1，duration_hours=0.002133/行，split=test（dev 仅用于 B̂/σ0 阈值校准，test 不校准） |
| 阶选择（oracle PSD，`orders.csv`） | white α_D*=0.35（D=0.4674）；butterworth α_D*=0.26（D=0.4283）；pink / two_band 待补跑 |

## 3. 主表：white 20 seeds，AUC（mean, SD）/ EER / P_D@1% / P_D@5% / d′

oracle 臂（estimated 臂 AUC/EER/PD 与 oracle 相同到四位小数，d′ 差异 <0.01）：

| SNR dB | 分数 | AUC (SD) | EER | P_D@1% | P_D@5% | d′ |
|---|---|---|---|---|---|---|
| −5 | raw | 0.8782 (0.0211) | 0.2058 | 0.3683 | 0.5950 | 1.6387 |
| −5 | Z | 0.8782 (0.0211) | 0.2058 | 0.3683 | 0.5950 | 1.6387 |
| −5 | R | 0.8782 (0.0211) | 0.2058 | 0.3683 | 0.5950 | 1.6387 |
| −5 | trunc | 0.8731 (0.0238) | 0.2058 | 0.3683 | 0.5950 | 1.5798 |
| 0 | raw / Z / R | 0.9986 (0.0021) | 0.0142 | 0.9792 | 0.9925 | 3.8817 |
| 0 | trunc | 0.9986 (0.0021) | 0.0142 | 0.9792 | 0.9925 | 3.8843 |
| 5 | 全部 | 1.0000 (0.0000) | 0.0000 | 1.0000 | 1.0000 | 7.9440 |
| 10 | 全部 | 1.0000 (0.0000) | 0.0000 | 1.0000 | 1.0000 | 14.9212 |
| 15 | 全部 | 1.0000 (0.0000) | 0.0000 | 1.0000 | 1.0000 | 27.0459 |

butterworth（seed 0,1，n=2，仅作占位，不作种子敏感性结论）：−5 dB AUC 0.9131（SD 0.0232），0 dB 0.9994，≥5 dB 天花板；明细见 `per_seed.csv`。

逐 seed 明细：`per_seed.csv`（列：seed, noise_type, snr_db, score_type, psd_mode, auc, eer, pd_far05, delta_H0, mean_B_rel_residual）；条件级聚合见 `results.csv` / `results.json`。

## 4. 配对差（cluster bootstrap + Holm）

| 范围 | 对照 | 均值差 | 95% CI | 格数 | 说明 |
|---|---|---|---|---|---|
| per-cell | Z−raw | 0.0000 | [0.0000, 0.0000] | 218 | 秩不变恒等（常数平移不改排序） |
| per-cell | Z−R | 0.0000 | [0.0000, 0.0000] | 218 | 正缩放不改排序 |
| pooled（pilot v4） | Z−raw | +0.1278 | [0.1211, 0.1338] | 6 | 跨异质 null 偏置池化后中心化可重排 |
| pooled（pilot v4） | Z−R | −0.0175 | [−0.0219, −0.0127] | 6 | R 相对归一化在 pooled 略低于 Z |

Holm 校正列见 `paired_diffs.csv`（`p_holm`）。per-cell 差恒为 0，Holm 不产生显著格；pooled 臂本次时间盒未重跑，沿用 pilot v4 数字并已标注来源。

## 5. 负控制与挂起口径

- **shuffle 标签 AUC=0.4947**：标签随机化后回到机会水平，未见标签泄漏。
- **random-α AUC=0.6967**：出 [0.4,0.6] 带。复核代码路径：α 由 `rng.choice(GRID)` 逐 realization 抽取；B_rand 仅从 dev noise-only 估计；test 只打分，无 test H0/H1 统计参与 α 或 σ̂0 选择。残留 >0.5 的结构性原因：纯音响应 Ψ_α(a cos ωt)=a²ω^{2α}sin²(πα/2)≥0，对 α∈(0,1.5] 恒正（数值复核 α=0.1→1.5 全 ≥0），随机阶不能消除信号存在性线索。该控制度量的是"非最优 α 下的可检性"，标签泄漏检验由 shuffle 承担。
- **≥5 dB 天花板**：四分数 AUC=1.0，阶数/校正方式差异不可测；可区分 regime 仅 −5/0 dB。

## 6. 七步负结果审计（契约 §10）

1. **代码正确性**：算子 Ψ、偏置 B、α 网格、阈值、指标全部 import `common`，未重写；逐帧恒等式 Z=Ψ−B 核验 `check_z_identity_maxerr=0`；B 齐次性 B(var_n)=B_unit·var_n 与二次算子齐次性一致。✓
2. **数据完整性**：dev 全部 noise-only（无信号段混入）；H0/H1 同一 unit 噪声 × 同一 SNR 尺度配对；PSD Welch 仅从 dev null 估计，归一化 ∫P df=E[n²]；test 不校准。✓
3. **种子敏感性**：white 20 seeds 全报，AUC SD 已列（−5 dB 0.0211，0 dB 0.0021）；无坏种子删除/替换。butterworth 仅 2 seeds，不做方向结论。✓（部分）
4. **baseline 公平性**：raw/Z/R/trunc 同帧、同 α_D*、同 dev 阈值规则、同 realization 配对；bootstrap 同 realization 簇。✓
5. **指标独立复算**：手写成对秩统计 `auc_pairwise` 与 `metrics.auc_rank` 最大差 = **0.0**（全部 main 行）。✓
6. **功效分析**：可区分 regime 仅 −5/0 dB；−5 dB white AUC 0.878、d′ 1.64，20 seeds × 60 realization/class 的 cluster bootstrap 1000 次；≥5 dB 天花板区无功效区分校正方式。pooled 臂本次未在全量重跑，其增益证据来自 pilot 5 seeds，CI 已报。⚠ 部分
7. **仍为负？** per-cell 零增益不是"校正无效"的负结果，而是秩不变定理的预期表现；校正的可观测收益在 pooled 电平不变性与阈值 FAR 校准（pilot：raw 经验 FAR≈1.0，Z/R≈0.025–0.075 标称 5%）。未触发 `NEGATIVE_AFTER_AUDIT.md`；pooled 全量复测留待补跑。

## 7. 证据链与可复现性

- 数据：`results.csv/json`、`per_seed.csv`、`paired_diffs.csv`、`delta_audit.csv`、`orders.csv`、`manifest.json`、`checkpoint.jsonl`（逐格落盘原始记录）。
- 图：`heatmap_auc_oracle.png`、`heatmap_auc_estimated.png`、`delta_vs_snr.png`、`paired_gain_vs_snr.png`。
- 复现命令：
  ```
  python experiments/E2/run_e2.py --mode pilot
  python experiments/E2/run_e2.py --mode full
  python experiments/E2/scratch/consolidate.py <run_dir>   # 时间盒收口
  ```
- 未完成项（`not-run (time-boxed)`）：butterworth seed 2–19、pink 全部、two_band 全部；pooled 臂全量复测；补跑时沿用同一组种子与协议，不替换已完成格。

## 8. v2 复审：负结果追溯（`run_v2_20261121_120003/`）

> 本节为协议 §4 要求的 v2 增节；旧 `run_full_20261121_065854/` 与旧 pilot v4 数字原地保留、不改写、不覆盖。v2 网格 4 噪声 × 20 seeds × 5 SNR = 400 格 × 2 臂 + 配对；pooled 沿用 v1 记录级跨噪声族 × seed 在固定 (arm, score, snr) 合并分数的旧定义，v2 新增 seed 簇 bootstrap（1000 次，cluster=seed，2.5/97.5 百分位）作为报告 CI。旧 pilot v4 仅 3 SNR（−5/5/15），v2 为全量 5 SNR（含 0/10），两者 pooled 数字不可直接对标。

### 8.1 完成度（full coverage，400/400）

第二轮在同一 checkpoint / 侧车上断点续跑剩余 55 格（seed 17 尾段 + seed 18/19 全族），未重算已落盘格；pooled / 负控制 / 独立复算 / summary / manifest 在全量 checkpoint 上重建。

| 项 | v2 全量实测 | 旧 v1 / pilot v4 锚点 |
|---|---|---|
| 格完成数 | **400 / 400**，`not-run = 0` | v1：white 20/20，butter 2/20，pink 0/20，two_band 0/20 |
| 种子覆盖（checkpoint 指标行） | 4 族各 20 seeds（0–19） | v1：seed 0,1；pilot v4：5 seeds × 3 SNR |
| 主记录 / 配对 / δ 记录 | 3200 / 1600 / 800 | v1：218 cell-arm |
| 分数侧车（pooled 重建用） | 316；pooled 记录级分数库覆盖 seeds 4–19（16 个侧车种子） | — |
| 未跑格 | 无 | 同口径，不估填 |

> **覆盖度如实标注**：seeds 0–3 为 pre-restart 格，无分数侧车，其聚合指标保留在 checkpoint 行内但不进入 pooled 记录级分数库；pooled bootstrap 按 16 个侧车种子（4–19）成簇。checkpoint 指标行覆盖全部 20 seeds × 4 族 × 5 SNR。
>
> 侧车缺口 4 格（white, seed 4, −5/0/5/10 dB）：仅影响记录级 pooled 分数库的该 4 格，checkpoint 指标行与 per-cell 结果完整；C2 的 ALL pooled 结论不依赖这 4 格（pooled seed 覆盖 4–19，共 16 seeds）。

### 8.2 per-cell 配对差（秩不变定理恒等，非实现漏算）

| 对照 | n 配对行 | 均值差 | 最大绝对差 | 非零行数 | 说明 |
|---|---|---|---|---|---|
| Z−raw | 800 | 0.0000 | 0.0000 | 0 | AUC 对单元内常数平移 / 正缩放秩不变（THEORY_UPGRADE P3） |
| Z−R | 800 | 0.0000 | 0.0000 | 0 | 正缩放不改排序（同上） |

独立秩复算：抽 3 格（pink seed 11 / −5 dB、two_band seed 12 / −5 dB、white seed 8 / −5 dB，oracle raw/Z），手写 MWU 平均秩与成对胜负两法对存储 AUC，最大差 **0.0**，`all_pass=true`（`indep_recompute_report.json`）。

### 8.3 pooled 记录级 Δ + 95% CI（seed 簇 bootstrap 1000，cluster=seed；全量 400 格 checkpoint，侧车种子 4–19）

| scope | point Z−raw | 95% CI | n_seeds | CI 跨 0 | 方向 | C2 逐族判定 |
|---|---|---|---|---|---|---|
| ALL（全族合并） | **+0.1568** | **[+0.1505, +0.1624]** | 16 | 否（下界 > 0） | 正 | 跨族 pooled 口径 CI 不跨 0（见 §8.6 限定） |
| white | −4.49e-05 | [−9.868e-05, +1.042e-05] | 16 | 是 | 负 | 族内不成立 |
| butterworth | −2.90e-05 | [−7.945e-05, +2.789e-05] | 16 | 是 | 负 | 族内不成立 |
| pink | −1.327e-04 | [−2.220e-04, −2.828e-05] | 16 | 否（上界 < 0） | 负 | 族内显著为负，单列，不并入 ALL 掩盖 |
| two_band | −1.83e-05 | [−9.097e-05, +6.121e-05] | 16 | 是 | 负 | 族内不成立 |

逐 arm × SNR 的 pooled 点估计见 `pooled_contrasts.csv`。ALL 臂点估计：oracle −5 dB +0.1445、0 dB +0.1747、5 dB +0.2037、10 dB +0.1034、15 dB +0.1282；estimated −5 dB +0.1613、0 dB +0.1929、5 dB +0.2134、10 dB +0.1113、15 dB +0.1346。逐族在各 SNR 上 ≈ 0（estimated −5 dB：butter −0.0003、pink −0.0013、two_band −0.0002、white −0.0004），天花板 / 秩不变区不可区分。

### 8.4 B 相对残差与 δ_H0 逐族复核（与 v1 锚点并列，不覆盖旧值）

| 族 | 臂 | v2 mean B_rel | v2 max\\|B_rel\\| | v1 锚点 mean / max |
|---|---|---|---|---|
| overall | oracle | +0.01993 | 0.13580 | v1：+1.16% / 7.00% |
| overall | estimated | −0.00920 | 0.06988 | v1：−3.51% / 6.99% |
| white | oracle / estimated | +0.01106 / −0.03555 | 0.07000 / 0.06988 | — |
| butterworth | oracle / estimated | +0.01557 / −0.03425 | 0.06521 / 0.05916 | — |
| pink | oracle / estimated | +0.05104 / +0.02531 | 0.13580 / 0.05505 | — |
| two_band | oracle / estimated | +0.00207 / +0.00771 | 0.03307 / 0.03668 | — |

δ_H0（mean，by SNR 见 `summary.json` / `v2_analysis.json`）：

| 臂 | v2 mean δ_H0 | v2 mean δ_H1 | v2 −5 dB / 15 dB | v1 锚点 −5 → 15 dB |
|---|---|---|---|---|
| oracle | 44.494 | 1.287 | 152.601 → 1.526 | v1：8.593 → 0.089 |
| estimated | 54.067 | 1.816 | 185.434 → 1.854 | v1：12.437 → 0.129 |

口径提示：v2 为全量 5 SNR 网格；v1 锚点来自 3 SNR pilot，绝对值不可直接对标，仅作方向 / 量级并列。

### 8.5 负控制（逐族，−5 dB oracle）

| 控制 | 族 | v2 AUC | v1 锚点 | 判定 |
|---|---|---|---|---|
| shuffle 标签 | butterworth | 0.5053 | 0.4947 | ∈ [0.40, 0.60] |
| shuffle 标签 | pink | 0.5258 | — | ∈ [0.40, 0.60] |
| shuffle 标签 | two_band | 0.4714 | — | ∈ [0.40, 0.60] |
| shuffle 标签 | white | 0.4947 | 0.4947 | ∈ [0.40, 0.60]；未见标签泄漏 |
| random-α | butterworth | 0.6394 | 0.6967 | 出带 |
| random-α | pink | 0.7283 | — | 出带 |
| random-α | two_band | 0.7472 | — | 出带 |
| random-α | white | 0.6967 | 0.6967 | 出带；结构性原因：纯音 Ψ_α(a cos ωt)=a²ω^{2α}sin²(πα/2) ≥ 0 对 α∈(0,1.5] 恒正，随机阶不能消除信号存在性线索；非泄漏，标签泄漏检验由 shuffle 承担 |

### 8.6 C2 收口判定（全量 400 格）

- **全族 pooled（ALL）**：point +0.1568，CI [+0.1505, +0.1624] 不跨 0、下界 > 0；−5 dB ALL oracle +0.1445 / estimated +0.1613，均 > +0.02，满足 pooled 成功线（增益 > 0 且 95% CI 不跨 0，低 SNR > +0.02）。
- **逐族**：white / butterworth / two_band CI 跨 0、点估计为负；pink 点估计为负且 CI 负侧排除 0。**四个噪声族族内 pooled 均不支持正增益**，如实单列，不并入 ALL 掩盖。
- **判定**：C2 保留为**跨异质噪声族 pooled 记录级 AUC** 的限定 claim（ALL pooled CI 不跨 0）；**不得泛化为族内 / 逐格增益主张**。族内 pooled 零增益是 P3 秩不变定理的预期表现；pink 族族内显著为负作为边界披露。措辞降级：主文若引用 C2，必须带"cross-family pooled"限定词，并并列逐族 null/负结果。
- **覆盖限制**：checkpoint 指标行 20 seeds 全覆盖；pooled 分数库仅由 316 个侧车格（seeds 4–19）重建，seeds 0–3 无侧车、不进 pooled 分数库；结论限定于该侧车种子集合。

### 8.7 中间记录：345 格阶段（time-boxed partial，保留不删）

> 以下为第一轮时间盒截断在 345/400 时的收口数字，作为阶段记录保留；全量数字以 §8.1–8.6 为准。

- 完成 345/400；种子覆盖 white 18（0–17）、butterworth 17、pink 17、two_band 17；侧车 261；2760 行 / 1380 配对 / 690 δ；55 格 `not-run (time-boxed)`。
- per-cell：Z−raw / Z−R n=690，均值差 0.0000，max abs 0.0000，非零 0。
- pooled ALL：+0.1597 [+0.1519, +0.1668]，n_seeds=18；white −3.96e-05 [−1.029e-04, +2.211e-05]；butterworth −4.49e-05 [−8.80e-05, +1.79e-05]；pink −1.44e-04 [−2.566e-04, −1.657e-05]；two_band −6.07e-05 [−1.488e-04, +9.71e-06]。
- B：oracle mean +0.02208 / max 0.13580；estimated mean −0.00742 / max 0.06988。δ_H0 oracle 45.492（156.024→1.560）、δ_H1 1.297；estimated 55.327（189.754→1.898）、δ_H1 1.873。
- 负控制：shuffle 0.5053（summary 0.4947）；random-α 0.6967。独立复算 3 格 ALL PASS，maxdiff 0.0。

CONTRACT-COMPLIANCE: shared-core=yes（Ψ/偏置/α 网格/deflection 阶选择/指标均 import common，未重写）; same-split=yes（同配对 H0/H1 realization、同 dev noise-only）; same-threshold-rule=yes（同 Gaussian 校准 β=0.01/0.05，B̂/σ0 仅 dev noise-only，test 不校准）; same-alpha-grid=yes（core.alpha_grid [0,1.5] step 0.01，test 不细扫）; same-metric-implementation=yes（AUC/EER/P_D/d′/CI 均 common.metrics，cluster bootstrap 按 realization 簇，Holm 校正）。
