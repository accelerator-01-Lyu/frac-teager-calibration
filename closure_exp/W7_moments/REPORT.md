# W7 · R4.7 四阶矩样本集 n=10,000 重算报告

## 1. 正文 12 个读数（逐字提取，含小数位与归类）

正文落点：`sections/sec6_experiments.tex` R4.7 / P7 行（L1086–1107）；AUC 另见 `sec5_theory.tex:L144`、`sec7_envelope.tex:L197–202`。
三族（Gaussian / Laplace / compound-Gaussian）在**平坦同功率谱（单位方差白噪声）**上生成；体内共 12 个被本包复核的读数，分四类：

### 1.1 Pearson 四阶标准化矩 μ4/σ4（3 个，正文 4 位小数）
| # | 族 | 正文旧值 | 正文落点 |
|---|---|---|---|
| 1 | Gaussian | `2.9953` [2.9933, 2.9977]（κ4/σ4=−0.0047） | sec6 L1089；sec7 L200 |
| 2 | Laplace | `5.9539` [5.9398, 5.9679]（κ4/σ4=2.9539） | sec6 L1093；sec7 L201 |
| 3 | compound-Gaussian | `12.5630` [12.5286, 12.5913]（κ4/σ4=9.563） | sec6 L1097；sec7 L202 |

### 1.2 闭环矩定律偏差残差（3 个，正文 2 位小数，百分数）
| # | 族 | 正文旧值 | 正文落点 |
|---|---|---|---|
| 4 | Gaussian | `−0.32%` | sec6 L1105–1107 |
| 5 | Laplace | `−0.33%` | sec6 L1105–1107 |
| 6 | compound-Gaussian | `+0.59%` | sec6 L1105–1107 |

### 1.3 秩 AUC（Mann–Whitney，3 个，正文 4 位小数；主样本集 n=2,000 口径）
| # | 族 | 正文旧值 | 正文落点 |
|---|---|---|---|
| 7 | Gaussian | `0.8077` | sec6 L1089；sec5 L144；sec7 L197 |
| 8 | Laplace | `0.7270` | sec6 L1093；sec5 L144；sec7 L198 |
| 9 | compound-Gaussian | `0.8163` | sec6 L1097；sec5 L144；sec7 L199 |

### 1.4 n=10,000 补充样本集 FAR@1%（3 个，正文 2 位小数，百分数）
> 其余三个读数即 n=10,000 补充集的 FAR@1%（正文 L1102–1103）：
| # | 族 | 正文旧值 | 正文落点 |
|---|---|---|---|
| 10 | Gaussian | `1.28%` [1.08, 1.52] | sec6 L1102 |
| 11 | Laplace | `0.89%` [0.72, 1.09] | sec6 L1102 |
| 12 | compound-Gaussian | `0.80%` [0.64, 0.99] | sec6 L1102 |

## 2. 复现协议

- 解释器 `D:\新建文件夹 (3)\python.exe`（Python 3.10.11，numpy 2.2.6，scipy 1.15.3）；共享协议层 `smfteo_shared`（部署操作点 α=0.45，B_hat=11.8565，σ̂₀=28.8591，τ=67.1363）。
- 记录级口径沿用被复核的旧审计锚点：FS=512 Hz，N=2048，端部截边 0.10；P7 行正文顺序 α=0.6（另记 α=0.45 部署序辅助 AUC，不入 12 读数）。
- 三族发生器、固定种子：打分流 20261120，矩批量流 20261121；测试音 f0=20 Hz、幅度 1。
- 样本集：主臂 n_dev=n_test=2,000（正文 AUC 口径，原样复放）；大臂 n_dev=n_test=10,000（闭环整组）；矩批量 10,000 记录；偏差残差在大臂 dev+test 空集合并池 20,000 记录上估计。
- 阈值：各族自有 dev 经验 99%/95% 分位（与正文 P7 行一致）；偏差定律 B(α)=2sin²(πα/2)·M(α)，白噪声单边离散矩，B_ana=4190.1195（α=0.6）。

## 3. 12 读数新旧对照（|Δ|≤0.0005 闸门）

| # | key | 新值 | 旧值 | |Δ| | 判定 | 证据 |
|---|---|---|---|---|---|---|
| 1 | r47.moment.gaussian | 2.9953 | 2.9953 | 0.000019 | PASS | work/recap_gaussian.json |
| 2 | r47.moment.laplace | 5.9539 | 5.9539 | 0.000005 | PASS | work/recap_laplace.json |
| 3 | r47.moment.compound_gauss | 12.5630 | 12.5630 | 0.000005 | PASS | work/recap_compound_gauss.json |
| 4 | r47.bias.gaussian | +0.04% | −0.32% | 0.003572 | REWORK | work/recap_gaussian.json |
| 5 | r47.bias.laplace | −0.10% | −0.33% | 0.002329 | REWORK | work/recap_laplace.json |
| 6 | r47.bias.compound_gauss | −0.06% | +0.59% | 0.006502 | REWORK | work/recap_compound_gauss.json |
| 7 | r47.auc.gaussian | 0.8075 | 0.8077 | 0.000157 | PASS | work/recap_gaussian.json |
| 8 | r47.auc.laplace | 0.7267 | 0.7270 | 0.000274 | PASS | work/recap_laplace.json |
| 9 | r47.auc.compound_gauss | 0.8158 | 0.8163 | 0.000478 | PASS | work/recap_compound_gauss.json |
| 10 | r47.far01_big.gaussian | +1.25% | 1.28% | 0.000300 | PASS | work/recap_gaussian.json |
| 11 | r47.far01_big.laplace | +0.89% | 0.89% | 0.000000 | PASS | work/recap_laplace.json |
| 12 | r47.far01_big.compound_gauss | +0.82% | 0.80% | 0.000200 | PASS | work/recap_compound_gauss.json |

合计：9/12 在闸门内，3/12 超出。

## 4. 三个偏差残差读数的定性

- **性质判定**：非正文数字笔误，属**旧小样本 Monte Carlo 口径与闭环 n=10,000 口径之差**。旧残差来自 n_repeat=200 的早期审计（`rev_r71_ng_bias_variance_summary.json` α=0.6：G −0.248%、L −0.270%、C +0.585%）；正文 −0.32/−0.33/+0.59% 为该 200 次抽样的又一次落点。
- **闭环复算**：二阶矩定律 B(α) 只依赖同功率谱，与四阶矩无关；20,000 记录合并池上三族残差为 +0.04% / −0.10% / −0.06%，均在 ±0.10% 内，命题方向（跨族二阶矩定律成立、偏差可忽略）与正文一致，只是旧点估计被小样本波动放大。
- **不能改闸门回到 n=200 去凑旧值**；按闭环协议以 n=10,000/20,000 复算值为准，`PATCH.md` 给出替换句与替换表行。
- 主臂其余旧行（FAR@5%、Pd@1%、Pd@5%）为 n=2,000 抽样，明细见 `results.json#aux_main_set_rows`，不在本包 12 读数内；大臂对应值同录备查。

## 5. 闸门自检

- G2：12/12 读数均有 JSON key（`results.json#r47.readings[0..11]`）；矩/AUC/大臂 FAR@1% 九项 |Δ|≤0.0005；三项偏差残差超差，根源为旧小样本口径，PATCH 已给替换值。
- 样本量：矩批量 10,000；大臂 dev/test 各 10,000；偏差合并池 20,000；无 2,000 凑数进入闭环读数（主臂 2,000 仅为复放正文 AUC 口径，已单独标注）。
