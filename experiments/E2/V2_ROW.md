# E2 v2 台账行 — `run_v2_20261121_120003/`

| 字段 | 值 |
|---|---|
| protocol_version | `v2` |
| supersedes | `run_full_20261121_065854`（旧 run 与旧数字原地保留，未覆盖） |
| theory_v2_commit | `rank_invariance_check` |
| seed_expansion | `10->20, pre-registered`；`n_seeds=20` |
| 网格 | 4 噪声（white / butterworth / pink / two_band）× 20 seeds（0–19）× 5 SNR（−5/0/5/10/15）= 400 格 × 2 臂 + 配对 |
| 完成度 | **done(partial, time-boxed)**：345 / 400 格；2760 主记录 / 1380 配对 / 690 δ；侧车 261；55 格 `not-run (time-boxed)`，未估填 |
| 种子覆盖 | white 18（0–17）；butterworth 17；pink 17；two_band 17 |
| pooled 定义（沿用 v1，不改口径） | 记录级跨噪声族 × seed 在固定 (arm, score, snr) 合并分数；pooled Δ = 各 (arm, snr) 配对 AUC 差均值；v2 CI = seed 簇 bootstrap 1000 次（cluster=seed，2.5/97.5 百分位） |
| per-cell Z−raw | n=690 配对行，均值差 0.0000，max abs 0.0000，非零 0（秩不变定理恒等） |
| per-cell Z−R | n=690 配对行，均值差 0.0000，max abs 0.0000，非零 0（正缩放秩不变） |
| 独立秩复算 | 3 格（pink s9/15 dB、two_band s11/−5 dB、white s8/−5 dB，oracle raw/Z）；MWU 平均秩 × 成对胜负两法互校，对存储 AUC maxdiff = 0.0，`all_pass=true`（`indep_recompute_report.json`） |
| pooled ALL（全族） | point **+0.1597**，95% CI **[+0.1519, +0.1668]**，n_seeds=18；CI 不跨 0、下界 > 0 |
| pooled white | point −3.96e-05，CI [−1.029e-04, +2.211e-05]，CI 跨 0，方向负 |
| pooled butterworth | point −4.49e-05，CI [−8.80e-05, +1.79e-05]，CI 跨 0，方向负 |
| pooled pink | point −1.44e-04，CI [−2.566e-04, −1.657e-05]，CI 负侧排除 0，方向负 |
| pooled two_band | point −6.07e-05，CI [−1.488e-04, +9.706e-06]，CI 跨 0，方向负 |
| B 残差（v2 实测） | oracle mean +0.02208 / max\|·\| 0.13580；estimated mean −0.00742 / max\|·\| 0.06988 |
| B 残差（v1 锚点，保留对照） | oracle mean +1.16% / max 7.00%；estimated mean −3.51% / max −6.99% |
| δ_H0（v2 实测） | oracle mean 45.492（−5 dB 156.024 → 15 dB 1.560），δ_H1 1.297；estimated mean 55.327（−5 dB 189.754 → 15 dB 1.898），δ_H1 1.873 |
| δ_H0（v1 锚点，保留对照） | oracle 8.593 → 0.089（−5 → 15 dB）；estimated 12.437 → 0.129 |
| 负控制 | shuffle 0.5053（v1 锚点 0.4947，在 [0.40, 0.60] 带内，未见标签泄漏）；random-α 0.6967（出带，结构性：纯音 Ψ_α ≥ 0 对 α∈(0,1.5] 恒正，非泄漏） |
| C2 判定 | 全族 pooled CI 不跨 0 → **主 claim 保留**；逐族均不支持正增益（white/butter/two_band CI 跨 0，pink 负侧 CI），如实单列，不合并掩盖 |
| 覆盖限制 | pooled 分数库仅覆盖 261 个侧车格；pre-restart 80 格无侧车，仅贡献 checkpoint 指标行；结论限定已完成种子集合 |
| run 目录 | `experiments/E2/run_v2_20261121_120003/` |
| 产物 | `results.csv/json`、`per_seed.csv`、`paired_diffs.csv`、`delta_audit.csv`、`controls.csv`、`pooled_auc.csv`、`pooled_contrasts.csv`、`indep_recompute.jsonl`、`indep_recompute_report.json`、`summary.json`、`manifest.json`、`orders.csv`、`checkpoint.jsonl`、`cell_scores/` |
| 未完成 | butterworth/pink/two_band seed 17 尾段、seed 18/19 全族；pooled 全量复测；补跑沿用同种子同协议，不替换已完成格 |

> 上表为第一轮 345 格阶段台账（旧行文字保留不删）。第二轮全量补跑后的最终台账见下。

## 全量补跑后台账（400/400，2026-11-21 第二轮收口）

| 字段 | 值 |
|---|---|
| protocol_version | `v2` |
| supersedes | `run_full_20261121_065854`（旧 run 与旧数字原地保留，未覆盖） |
| theory_v2_commit | `rank_invariance_check` |
| seed_expansion | `10->20, pre-registered`；`n_seeds=20` |
| 网格 | 4 噪声 × 20 seeds（0–19）× 5 SNR = 400 格 × 2 臂 + 配对 |
| 完成度 | **done (full coverage)**：**400 / 400** 格；3200 主记录 / 1600 配对 / 800 δ；侧车 316；`n_cells_not_run = 0` |
| 种子覆盖 | checkpoint 指标行：4 族各 20 seeds（0–19）；pooled 分数库：seeds 4–19（16 个侧车种子），seeds 0–3 pre-restart 无侧车、仅贡献 checkpoint 行 |
| pooled 定义（沿用 v1，不改口径） | 记录级跨噪声族 × seed 在固定 (arm, score, snr) 合并分数；pooled Δ = 各 (arm, snr) 配对 AUC 差均值；v2 CI = seed 簇 bootstrap 1000 次（cluster=seed，2.5/97.5 百分位） |
| per-cell Z−raw | n=800 配对行，均值差 0.0000，max abs 0.0000，非零 0（秩不变定理恒等） |
| per-cell Z−R | n=800 配对行，均值差 0.0000，max abs 0.0000，非零 0（正缩放秩不变） |
| 独立秩复算 | 3 格（pink s11/−5 dB、two_band s12/−5 dB、white s8/−5 dB，oracle raw/Z）；MWU 平均秩 × 成对胜负两法互校，对存储 AUC maxdiff = 0.0，`all_pass=true`（`indep_recompute_report.json`） |
| pooled ALL（全族） | point **+0.1568**，95% CI **[+0.1505, +0.1624]**，n_seeds=16；CI 不跨 0、下界 > 0；−5 dB ALL oracle +0.1445 / estimated +0.1613 |
| pooled white | point −4.49e-05，CI [−9.868e-05, +1.042e-05]，CI 跨 0，方向负 |
| pooled butterworth | point −2.90e-05，CI [−7.945e-05, +2.789e-05]，CI 跨 0，方向负 |
| pooled pink | point −1.327e-04，CI [−2.220e-04, −2.828e-05]，CI 负侧排除 0，方向负（族内显著为负，单列） |
| pooled two_band | point −1.83e-05，CI [−9.097e-05, +6.121e-05]，CI 跨 0，方向负 |
| B 残差（v2 实测） | oracle mean +0.01993 / max\|·\| 0.13580；estimated mean −0.00920 / max\|·\| 0.06988 |
| B 残差（v1 锚点，保留对照） | oracle mean +1.16% / max 7.00%；estimated mean −3.51% / max −6.99% |
| δ_H0（v2 实测） | oracle mean 44.494（−5 dB 152.601 → 15 dB 1.526），δ_H1 1.287；estimated mean 54.067（−5 dB 185.434 → 15 dB 1.854），δ_H1 1.816 |
| δ_H0（v1 锚点，保留对照） | oracle 8.593 → 0.089（−5 → 15 dB）；estimated 12.437 → 0.129 |
| 负控制 | shuffle 逐族 butter 0.5053 / pink 0.5258 / two_band 0.4714 / white 0.4947（均在 [0.40, 0.60] 带内，未见标签泄漏）；random-α 0.6394 / 0.7283 / 0.7472 / 0.6967（出带，结构性：纯音 Ψ_α ≥ 0 对 α∈(0,1.5] 恒正，非泄漏） |
| **C2 最终判定** | **保留（跨族 pooled 限定 claim，措辞降级）**：ALL pooled CI 不跨 0、低 SNR > +0.02，满足 pooled 成功线；但四族族内 pooled 均不支持正增益（white/butter/two_band CI 跨 0，pink 负侧显著），如实单列、不并入 ALL 掩盖。主文引用必须带 "cross-family pooled" 限定词，不得泛化为族内 / 逐格增益主张；pink 族内显著为负作边界披露 |
| 覆盖限制 | checkpoint 指标行 20 seeds 全覆盖；pooled 分数库仅 316 个侧车格（seeds 4–19）；seeds 0–3 无侧车，仅贡献 checkpoint 指标行 |
| run 目录 | `experiments/E2/run_v2_20261121_120003/` |
| 产物 | `results.csv/json`、`per_seed.csv`、`paired_diffs.csv`、`delta_audit.csv`、`controls.csv`、`pooled_auc.csv`、`pooled_contrasts.csv`、`indep_recompute.jsonl`、`indep_recompute_report.json`、`summary.json`、`manifest.json`、`orders.csv`、`checkpoint.jsonl`、`cell_scores/` |

CONTRACT-COMPLIANCE: shared-core=yes; same-split=yes; same-threshold-rule=yes; same-alpha-grid=yes; same-metric-implementation=yes; 旧 `run_full_20261121_065854/` 与根目录 `NEGATIVE_ROOT_CAUSE.md` 未改动。
