# E2 — 偏置校正消融 STATUS

- 实验：E2 bias-correction ablation（raw Ψ / Z=Ψ−B / R=Z/B / max(Z,0)）
- 状态：**done (partial: full-partial, time-boxed)** — `run_full_20261121_065854/`
- 完成度：white 20/20 seeds × 5 SNR 全完成；butterworth 2/20 seeds（0,1）；pink 0/20、two_band 0/20（`not-run (time-boxed)`，未用估计值填充）
- 最近 run：run_pilot_20261121_031601（v1 FAIL）、run_pilot_20261121_032935（v2 FAIL）、run_pilot_20261121_034224（v3 PASS-conditional）、run_pilot_20261121_035942（v4 PASS-conditional）、run_full_20261121_065854（full-partial）；均归档不覆盖
- 判定：**PARTIAL**。per-cell Z−raw=0（AUC 秩不变定理，非 bug）；pooled 臂 pilot v4 Z−raw +0.1278，CI [0.1211,0.1338]；shuffle 0.4947 在带；random-α 0.6967 结构出带（见 REPORT §5）；B 残差 oracle +1.16%/max 7.00%，estimated −3.51%/max −6.99%；δ_H0 oracle 8.59→0.089（−5→15 dB），estimated 12.44→0.129。

## 成功线（契约 §9 E2 / 任务书）
- Z 相对 raw 的 AUC 增益 > 0 且 95% CI 不跨 0；低 SNR（-5 dB）增益 > +0.02。
- 高 SNR（15 dB）掉点 > 0.02 记为回归（本次天花板，掉点 0.000）。
- 截断正偏 δ=E[Z^-]，Z^-=max(−Z,0)≥0，H0/H1 分别如实报。
- 负控制：shuffle 标签、随机 α，AUC ≈ 0.5。

## v1 失败与修复（2026-11-21）
1. H0/H1 噪声电平不对称：common.synth 连续/离散归一化失配（实际方差 ~5.8e-5），
   H0 用未缩放噪声、H1 经 mix_at_snr 缩放 → 条件被人为拉到可分。
   修复（E2 harness 侧，common 未改）：噪声单位化；H0/H1 共用同一 SNR 匹配尺度；
   B 按目标噪声方差 var_n 缩放（二次算子齐次性 E[Ψ(c n)]=c²E[Ψ(n)]）。
2. oracle B 未按测试噪声方差缩放，残差 −0.9999；改 B(var_n)=B_unit·var_n。
3. 随机 α 负控制放在 5 dB 天花板桶（主 AUC=1.0）→ 移到最低 SNR 桶；α 与 B 均只来自 dev noise-only。
4. 增补逐帧恒等式审计：sample Ψ / B / Z，check_z_identity_maxerr=0。
5. δ 口径按 Prop.6(b) 改正部 E[max(−Z,0)]≥0，保留 signed 审计列。
6. 全量首轮 pooled 大簇 bootstrap 被资源回收（exit −1，空目录）；二轮加逐格 checkpoint.jsonl 落盘，pooled 臂以 `E2_NO_POOLED=1` 跳过，时间盒收口。

## 边界
- 只写 `experiments/E2/`；只 import `common`；不动 manuscript、common 与契约。
- 未跑完格标 `not-run (time-boxed)`；不删坏种子、不换种子、不补估计值。

## v2 复审补跑（2026-11-21，RERUN_PROTOCOL_v2.md）
- started_at: 2026-11-21 11:59:24 (CST)；deadline: 2026-11-21 14:14:24（135 min 进程盒，总任务盒 ≤150 min）；stopped_at: 待收口回填。
- 状态：**running**；run 目录：`run_v2_<timestamp>/`（manifest: protocol_version="v2"，supersedes=`run_full_20261121_065854`，n_seeds=20，seed_expansion="10->20, pre-registered"，theory_v2_commit="rank_invariance_check"）。
- 网格：4 噪声 × 20 seeds × 5 SNR = 400 格 × 2 臂 × 4 分数 + 配对；逐格 checkpoint.jsonl 续跑；单 Python 重进程；process_time 估剩余。
- 旧 run `run_full_20261121_065854/` 与旧 REPORT 数字原地保留，不改写、不覆盖。
- 30 min 粒度进度更新见本文件下方「v2 进度」小节。

### v2 进度
- 11:59 启动；首格复现性对照锚点：white seed0 −5 dB oracle AUC 0.91028、B 残差 +0.924%/−3.434%、δ_H0 9.438/13.641（v1 旧值），逐帧恒等式 err=0，per-cell 配对差全 0。
- 12:30 节点：80/400 格 checkpointed（seed→族→SNR 均衡覆盖）；per-cell Z−raw/Z−R 非零差 0；white −5 dB AUC≈0.88、0 dB≈0.996、≥5 dB 天花板，形态同 v1。
- 12:38 诊断：单格 ~20 s wall，瓶颈为 common.metrics 簇 bootstrap（口径冻结不改写）；已加 BLAS 线程帽（结果不变，仅去线程开销）；断点续跑，已完成格不重算；侧车 npz 保存新格分数供 pooled 重建。
- 续跑 deadline：14:10（进程盒 90 min）；未跑完格标 not-run (time-boxed)，不填估计值。
- 13:24 节点：214/400 格 checkpointed（white/butter/pink 各 55 格、two_band 50 格，族间均衡）；侧车 131 个；速率 ~17.3 s/格（并发 E4/E6 v2 同跑）；per-cell 配对差仍全 0。

## v2 复审收口（2026-11-21 CST）

- `stopped_at`：2026-11-21 15:08 CST；`elapsed_wall_sec=5407.2`，`process_time_sec=728.11`；进程盒到点后由精简收口脚本完成 pooled/controls/indep/manifest 落盘。
- 状态：**done(partial, time-boxed)**。完成 **345/400** 格 checkpointed（2760 行主记录 / 1380 配对 / 690 δ 记录）；种子覆盖：white 18（0–17）、butterworth 17、pink 17、two_band 17；侧车 261 个。
- `not-run (time-boxed)`：seed 17 尾段 4 族 ×5 SNR、seed 18 全 4 族 ×5 SNR、seed 19 全 4 族 ×5 SNR，共 55 格；未填估计值，清单见 `summary.json` / `v2_analysis.json`。
- pooled 覆盖度说明：pooled 记录级分数仅由 261 个侧车重建；pre-restart 80 格无侧车，其聚合指标保留在 checkpoint 行内，不进入 pooled 分数库。
- 独立复算：3 格（pink s9/15 dB、two_band s11/−5 dB、white s8/−5 dB，oracle raw/Z）MWU 平均秩 × 成对胜负两法互校，对存储 AUC 最大差 **0.0**，`all_pass=true`（`indep_recompute_report.json`）。
- 判定指针：全族 pooled CI 不跨 0（主 claim 保留）；逐族 CI 跨 0 或方向为负，如实单列，不合并掩盖；明细见 `REPORT.md` §8「v2 复审：负结果追溯」。

## v2 全量补跑收口（2026-11-21 第二轮，同一 checkpoint/侧车续跑）

- 状态：**done（full coverage，400/400）**；`run_v2_20261121_120003/`。续跑 `--cells-only` 从 345 补到 400，未重算已完成格；pooled/controls/indep/summary/manifest 在全量 checkpoint 上由 `scratch/consolidate_v2.py` 重建，CSV 由 `scratch/export_csvs_v2.py` 从 checkpoint 对齐重发。
- 完成度：**400/400** 格，`not-run = 0`；4 族各 20 seeds（0–19）；3200 主记录 / 1600 配对 / 800 δ；侧车 316 个，pooled 分数库覆盖 seeds 4–19（16 个侧车种子），seeds 0–3 为 pre-restart 无侧车、仅贡献 checkpoint 指标行。
- 侧车缺口 4 格（white, seed 4, −5/0/5/10 dB）：仅影响记录级 pooled 分数库的该 4 格，checkpoint 指标行与 per-cell 结果完整（`results.csv` 对应格无 NaN）；C2 的 ALL pooled 结论不依赖这 4 格（pooled seed 覆盖 4–19，共 16 seeds）。
- per-cell：Z−raw / Z−R 各 n=800，均值差 0.0000，max abs 0.0000，非零 0（秩不变定理恒等）。
- pooled（seed 簇 bootstrap 1000）：ALL **+0.1568 [+0.1505, +0.1624]**，n_seeds=16，CI 不跨 0；white −4.49e-05 [−9.868e-05, +1.042e-05]；butterworth −2.90e-05 [−7.945e-05, +2.789e-05]；pink −1.327e-04 [−2.220e-04, −2.828e-05]（负侧排除 0）；two_band −1.83e-05 [−9.097e-05, +6.121e-05]。四族族内点估计均为负，无一族正显著。
- 独立复算：3 格（pink s11/−5、two_band s12/−5、white s8/−5，oracle raw/Z）MWU × 成对胜负两法互校，maxdiff **0.0**，`all_pass=true`。
- 负控制：shuffle 逐族 0.5053 / 0.5258 / 0.4714 / 0.4947（均在 [0.40,0.60] 带内）；random-α 0.6394 / 0.7283 / 0.7472 / 0.6967（结构出带，非泄漏）。
- B 残差：oracle mean +0.01993 / max 0.13580；estimated mean −0.00920 / max 0.06988。δ_H0 oracle mean 44.494（−5 dB 152.601 → 15 dB 1.526）、δ_H1 1.287；estimated mean 54.067（185.434 → 1.854）、δ_H1 1.816。
- C2 判定：**保留为跨族 pooled 限定 claim**（ALL pooled CI 不跨 0、低 SNR > +0.02）；**不得泛化为族内/逐格增益**；逐族 null/负（pink 显著为负）单列披露，措辞降级带 "cross-family pooled" 限定词。
- 旧 345 格阶段数字保留在 `REPORT.md` §8.7，不删；旧 `run_full_20261121_065854/` 与根目录 `NEGATIVE_ROOT_CAUSE.md` 未改动。
