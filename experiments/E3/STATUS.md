# E3 — 跨噪声迁移 + PSD 敏感性 STATUS

- 实验：E3 cross-noise transfer + PSD sensitivity（EXPERIMENT_DESIGN.md §4 E3，契约 §9 E3）
- 状态：**full v2 完成，verdict=PASS_WITH_BOUNDARY，REPORT.md 已落盘**
- 最近 run：`run_full_20261121_052853/`（20 seeds 0–19，4562 行，elapsed 4403.74 s，exit 0）
- 判定：BB→BB within-cell 迁移差 mean +0.0001，min −0.0156，>0.03 占比 0（达标）；BB→two_band min −0.0378（6/180，−5dB，边界）；two_band 源崩塌 0.595/0.606（边界钳制 α=0.01，适用边界，非 bug）；oracle-est 对角差 −0.0004±0.0028；shuffle 0.5856 门禁通过；pairwise AUC maxdiff 0.0；真实 DEMAND 17 环境 0.774–0.996
- 2026-11-21 06:55 复核：20 seeds 全覆盖、16 迁移对、CI 3240/3240 填充、7 图齐全、manifest n_seeds=20 / seed_expansion 已记、n_small=0

## pilot v2 关键读数（seeds 0–4，−5/0/10 dB）
- 跨迁移 AUC 降幅（transferred vs 同测试噪声对角）：mean +0.0059，median +0.0002，max −0.0225，降幅 >0.03 占比 0；−5 dB mean +0.0116。
- oracle vs estimated 对角 AUC 差：mean +0.0005，SD 0.0012（20 对）。
- 迁移崩塌个案：two_band→butterworth transferred 0.521/0.536/0.722（oracle 0.946/1.0/1.0）；根因 two_band α_D*=0.01 边界钳制（审计 audit-1）。
- PSD 误差扫描 0→40%：AUC 基本持平（rank 统计量对 B 平移不敏感；敏感通道为 B 残差/经验 FAR）。
- 短窗：10ms < 25ms < 50ms 单调退化；非平稳 piecewise/am_mod AUC 0.954–0.961，漂移 9.3%。
- 真实噪声：DEMAND 14 环境（≥8），追加合成白噪训练→真实测试臂。

## 成功线（契约 §9 E3 / 任务书）
- 平稳噪声跨迁移 AUC 降幅可量化，配 95% cluster-bootstrap CI；平稳跨迁移降幅 ≤ 0.03 为达标线。
- oracle PSD vs 估计 PSD 差值可量化 + CI；PSD 误差–AUC 曲线出图。
- 止损/边界：短窗 / 非平稳下检测退化为随机（AUC≈0.5）→ 如实标注适用边界，不写成"跨噪声不可行"。

## 协议冻结（与 E1/E2 硬门禁工况一致）
- fs=16 kHz；载频 1000 Hz；A_s=1.0；edge_frac=0.20；α 网格 [0,1.5] 步长 0.01（core.alpha_grid）。
- 主窗 25 ms；短窗臂 {10, 25, 50} ms；dev noise-only 估计 B̂/σ0，test 绝不校准。
- 20 seeds（0–19，pre-registered，10->20 扩样）；cluster bootstrap 1000 次按 realization 重采样。
- 四噪声：white / butterworth / pink / two_band（参数同 E1 冻结工况）。

## 三臂分解（每格 train A → test B）
- `oracle_test`：B 用测试噪声 B 的解析 oracle PSD；σ0 来自 B dev noise-only（上界）。
- `estimated_test`：B 由 B dev noise-only Welch PSD 估计；σ0 来自 B dev（隔离 PSD 估计误差）。
- `transferred`：B/σ0 全部来自训练噪声 A dev noise-only（跨噪声迁移本体）。

## 边界
- 只写 `experiments/E3/`；只 import `common`；不动 `13_SMFTEO_Manuscript`、`common/*` 与契约。
- 真实噪声：DEMAND 环境数 < 8 前只出合成线正式结论，真实线标 `partial (n_noise_env=<实测>)`。
