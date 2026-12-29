# G2 闸门自判 · W7 R4.7 四阶矩一致性

## 闸门规则（G2，未改动）
整组 12 个读数（AUC、FAR@1%、矩/残差等 × 三族）正文与 JSON 一致到小数位：|Δ|≤0.0005（4 位口径）；样本量必须 n=10,000 整组；12/12 全部有 JSON key 且全部 |Δ|≤0.0005 判 PASS。

## 逐项结果

| # | key | 指标 | 门槛 | 实测 | 判定 | 证据路径 | 正文落点 |
|---|---|---|---|---|---|---|---|
| 1 | r47.moment.gaussian | μ4/σ4 | |Δ|≤0.0005 | 2.9953 vs 2.9953，Δ=0.000019 | PASS | W7_moments/work/recap_gaussian.json | sec6:L1089, sec7:L200 |
| 2 | r47.moment.laplace | μ4/σ4 | |Δ|≤0.0005 | 5.9539 vs 5.9539，Δ=0.000005 | PASS | W7_moments/work/recap_laplace.json | sec6:L1093, sec7:L201 |
| 3 | r47.moment.compound_gauss | μ4/σ4 | |Δ|≤0.0005 | 12.5630 vs 12.5630，Δ=0.000005 | PASS | W7_moments/work/recap_compound_gauss.json | sec6:L1097, sec7:L202 |
| 4 | r47.bias.gaussian | 偏差残差 | |Δ|≤0.0005 | +0.04% vs −0.32%，Δ=0.003572 | REWORK | W7_moments/work/recap_gaussian.json | sec6:L1105–1107 |
| 5 | r47.bias.laplace | 偏差残差 | |Δ|≤0.0005 | −0.10% vs −0.33%，Δ=0.002329 | REWORK | W7_moments/work/recap_laplace.json | sec6:L1105–1107 |
| 6 | r47.bias.compound_gauss | 偏差残差 | |Δ|≤0.0005 | −0.06% vs +0.59%，Δ=0.006502 | REWORK | W7_moments/work/recap_compound_gauss.json | sec6:L1105–1107 |
| 7 | r47.auc.gaussian | 秩 AUC | |Δ|≤0.0005 | 0.8075 vs 0.8077，Δ=0.000157 | PASS | W7_moments/work/recap_gaussian.json | sec6:L1089, sec5:L144, sec7:L197 |
| 8 | r47.auc.laplace | 秩 AUC | |Δ|≤0.0005 | 0.7267 vs 0.7270，Δ=0.000274 | PASS | W7_moments/work/recap_laplace.json | sec6:L1093, sec5:L144, sec7:L198 |
| 9 | r47.auc.compound_gauss | 秩 AUC | |Δ|≤0.0005 | 0.8158 vs 0.8163，Δ=0.000478 | PASS | W7_moments/work/recap_compound_gauss.json | sec6:L1097, sec5:L144, sec7:L199 |
| 10 | r47.far01_big.gaussian | FAR@1% (n=10k) | |Δ|≤0.0005 | 1.25% vs 1.28%，Δ=0.000300 | PASS | W7_moments/work/recap_gaussian.json | sec6:L1102 |
| 11 | r47.far01_big.laplace | FAR@1% (n=10k) | |Δ|≤0.0005 | 0.89% vs 0.89%，Δ=0.000000 | PASS | W7_moments/work/recap_laplace.json | sec6:L1102 |
| 12 | r47.far01_big.compound_gauss | FAR@1% (n=10k) | |Δ|≤0.0005 | 0.82% vs 0.80%，Δ=0.000200 | PASS | W7_moments/work/recap_compound_gauss.json | sec6:L1102 |

## 汇总
- JSON key 齐全：12/12（`results.json#r47.readings[0..11]`）。
- 闸门内：9/12；超差：3/12（编号 4/5/6，偏差残差）。
- 样本量：矩批量 10,000；大臂 dev/test 各 10,000；偏差合并池 20,000；AUC 为主臂 n=2,000 口径（正文自身口径，已在 REPORT §1.3 标注）。

## 超差定性
三项偏差残差超差根因为旧 n_repeat=200 的 Monte Carlo 抽样落点（`rev_r71_ng_bias_variance_summary.json` α=0.6），非检测器/公式实现错误；闭环 n=10,000/20,000 复算残差 ±0.10% 内，二阶矩定律跨族成立的结论不变。按闭环协议不得退回 n=200 凑旧值；替换数值见 `PATCH.md`。

## 自判结论
**REWORK**（3 项偏差残差待正文按 PATCH.md 替换后复核；其余 9 项 PASS）。
