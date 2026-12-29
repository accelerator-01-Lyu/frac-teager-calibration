# W2 · 五配置消融 + B(α) 诊断量定位消融（R4.18 / R1.7）

## 1. 本轮要解决的病灶

旧稿 `audit\rev\rev_g2_e4_ablation_pooled.csv`（26 行）中：

- C2/C3/C4/C5 的 AUC、EER、Pd@1%、Pd@5%、d′ 逐格复制同一组数（例：−5 dB 四行 AUC 全为 0.7468117483049886）；
- `dev_frozen_gaussian_far` 一列全部写 `not computable: dev null scores and persisted tau absent from checkpoint`。

即旧"五配置消融"实际只跑出两种可分辨配置（C1 固定 α=1、C2 自适应 raw），其余三行是复制；答复信 R4.18（`submission\response_letter.tex` L210）称五配置，正文 Table 10（`sections\sec6_experiments.tex` `tab:ablation`）只落四行。本轮在**同一帧池**上把五个配置真跑出来，并用 510 段 dev-null 把 dev-frozen Gaussian FAR 算出来。

## 2. 帧池与抽样规则（与 E4 取帧规则逐字一致）

- 说话人/话语：LibriSpeech **test-clean 全部 40 位说话人、2,620 条话语**（dev-clean 40 人标定，说话人交集为 0，`inventory.json`）。
- 噪声：14 个规范噪声类（MS-SNSD + DEMAND 映射）；话语 i 的噪声类按 E4 轮转 `orig_idx % 14`；每条话语抽取一段噪声实现，5 个 SNR 复用同一段。
- SNR 网格：−5 / 0 / 5 / 10 / 15 dB。
- 单元格：H1 = 含噪语音活动帧（clean 活跃 mask，edge 2 帧剔除，连续 ≥3 帧成段），每格 ≤18 帧；H0 = 同一噪声录音按同一 SNR 缩放后的纯噪帧，数量与 H1 相等；even-pick。
- 规模：13,100 个单元格；**471,550 帧**（H1 = H0 = 235,775）；每个 SNR 桶 94,310 帧。五配置在同一批帧上打分，`n_frames` 完全相同。
- 标定：α=0.45、B̂=11.8564878、σ̂₀=28.8590987、τ=67.1363028（β=0.01），全部来自 dev 侧 510 段纯噪 + 240 段 dev-H1；测试侧不做任何重标定。

抽样说明：未做话语级二次抽样——40 说话人 × 14 类 × 5 SNR 全部覆盖（`results.json#ablation.n_speakers / n_noise_classes`）；每格帧数上限与 E4 一致。

## 3. 五个配置的步骤对照

| 配置 | 阶数 | 偏置扣除 | 尺度化 | 阈值规则 |
| --- | --- | --- | --- | --- |
| C1 | 固定 α=1.0（经典 TEO） | 无 | 无 | 离线固定（dev-null Gaussian，μ̂₁+z₀.₉₉s₁） |
| C2 | 自适应 α=0.45 | 无（raw ψ） | 无 | 固定零阈值（未标定） |
| C3 | 自适应 α=0.45 | Z=ψ−B̂ | 无 | 固定零阈值（未标定） |
| C4 | 自适应 α=0.45 | Z=ψ−B̂ | Z/σ̂₀ | 固定零阈值（未挂 dev 冻结规则） |
| C5 | 自适应 α=0.45 | Z=ψ−B̂ | Z/σ̂₀ | dev-null Gaussian τ=z₀.₉₉σ̂₀（部署规则） |

每配置在 dev 510 段纯噪上按自身得分变换重算 Gaussian 阈值 τ，再到测试池 H0 上量 dev-frozen FAR（Wilson 95%）；AUC 用精确秩统计量，簇 bootstrap 1000 次、簇单位=说话人（每簇抽 ≤10 帧、总 cap 800，E4 规则）。

## 4. Pooled 结果（同一帧池，n=471,550）

| 配置 | AUC [95% CI] | EER | Pd@1% | Pd@5% | d′ | dev-FAR [Wilson 95%] | 未标定 native FAR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | 0.8396 [0.8175, 0.8886] | 0.2331 | 0.0209 | 0.1652 | 0.0917 | 1.17% [1.12, 1.21] | 1.17% |
| C2 | 0.8897 [0.8680, 0.9261] | 0.1810 | 0.0313 | 0.2750 | 0.2486 | 1.23% [1.19, 1.27] | 97.97% |
| C3 | 0.8897 [0.8680, 0.9261] | 0.1810 | 0.0313 | 0.2750 | 0.2486 | 1.23% [1.19, 1.27] | 8.02% |
| C4 | 0.8897 [0.8680, 0.9261] | 0.1810 | 0.0313 | 0.2750 | 0.2486 | 1.23% [1.19, 1.27] | 8.02% |
| C5 | 0.8897 [0.8680, 0.9261] | 0.1810 | 0.0313 | 0.2750 | 0.2486 | 1.23% [1.19, 1.27] | 1.23% |

配对 AUC 差（簇 bootstrap，40 说话人，1000 次）：**C5−C1 = +0.0438 [0.0291, 0.0620]**；C5−C2 / C3−C2 / C4−C3 / C5−C4 点估计与 CI 全为 0（`results.json#ablation.paired_auc_contrasts`）。

### 逐 SNR 口径（AUC / dev-FAR / native FAR，完整 8 指标见 results.csv）

| SNR | 配置 | AUC | dev-FAR | native FAR |
| --- | --- | --- | --- | --- |
| −5 | C1 | 0.7154 | 4.29% | 4.29% |
| −5 | C2 | 0.7561 | 4.72% | 97.97% |
| −5 | C3/C4/C5 | 0.7561 | 4.72% | 25.74 / 25.74 / 4.72% |
| 0 | C1 | 0.7926 | 1.27% | 1.27% |
| 0 | C2 | 0.8561 | 1.19% | 97.97% |
| 0 | C3/C4/C5 | 0.8561 | 1.19% | 10.61 / 10.61 / 1.19% |
| 5 | C1 | 0.8643 | 0.22% | 0.22% |
| 5 | C2 | 0.9321 | 0.22% | 97.97% |
| 5 | C3/C4/C5 | 0.9321 | 0.22% | 2.98 / 2.98 / 0.22% |
| 10 | C1 | 0.9218 | 0.04% | 0.04% |
| 10 | C2 | 0.9748 | 0.02% | 97.97% |
| 10 | C3/C4/C5 | 0.9748 | 0.02% | 0.65 / 0.65 / 0.02% |
| 15 | C1 | 0.9612 | 0.00% | 0.00% |
| 15 | C2 | 0.9925 | 0.00% | 97.97% |
| 15 | C3/C4/C5 | 0.9925 | 0.00% | 0.12 / 0.12 / 0.00% |

## 5. 秩等价的解析证明 + 反证数字

**解析事实。** 令 ψₐ 为自适应阶算子输出，B̂>0、s₀>0 为 dev 标量常数：

- C3 = ψₐ − B̂ 是 C2 减常数 c=B̂：对任意两帧 i,j，C3(i)>C3(j) ⟺ C2(i)>C2(j)，秩完全不变。
- C4 = C3/s₀ 是正常数缩放：C4(i)>C4(j) ⟺ C3(i)>C3(j)，秩不变。
- C5 得分与 C4 逐帧相同，差异只在挂哪条阈值规则。
- 秩不变 ⟹ AUC（Mann–Whitney 秩统计量）、EER、Pd@固定 FAR、d′ 全部不变（平移消去 d′ 分子均值差，正缩放同比例乘分子与分母，d′ 不变）。

**反证数字（本池实测，`results.json#ablation.rank_diagnostics`）：** C2–C5 全部配对 Spearman ρ=1.0000，Kendall τ≈1.0000，ΔAUC=0.0000；配对 bootstrap CI 全为 [0, 0]。

**阈值层确实分离的部分：** 未标定臂用零阈值时，raw ψ 的 dev 纯噪均值为正，C2 native FAR 97.97%；扣偏置后 C3/C4 降到 8.02%；挂 dev Gaussian 阈值的 C5 回到 1.23%（pooled）。C3 与 C4 连阈值决策也等价（Z>0 ⟺ Z/s₀>0），是本批唯一**完全等价**的一对；其余配对均可分辨（`pairwise_discriminability`：C1 对全体靠 AUC +0.0500；C2 对 C3/C4/C5 靠 native FAR 89.95 / 89.95 / 96.74 pp；C3/C4 对 C5 靠 native FAR 6.79 pp）。

**Table 10 行数决定：** 流水线审计保留五行（每步一行，便于审稿人逐因子核对）；正文主表可把 C3/C4 的秩指标列合并标注"rank-equivalent"，尺度化与阈值规则的贡献落在阈值层 FAR 列。

## 6. R1.7 · B(α) 归一化（相对统计量 Rₐ=Zₐ/B̂）定位消融

回答信原先只说"除以 B(α) 不改格内排序，保留为诊断量"，无数字。本轮在真实格上量：

- 格内帧序：13,100 格、4,243,585 个 H1–H0 帧对，**翻转 0 对（0.0000%）**；出现翻转的格 **0 个（0.0000%）**；逐格 AUC 差均值 0、最大绝对值 0。
- 跨格排序：pooled Spearman(Z, R)=1.0000，Kendall τ=1.0000。
- 池化指标：Z 与 R 的 AUC 均为 0.8897，EER 0.1810，Pd@1% 0.0313，Pd@5% 0.2750，dev-FAR 1.23% [1.19, 1.27]，Pd@dev 0.0433；配对 ΔAUC=0.0 [0,0]，ΔPd@1%=0.0 [0,0]（40 说话人簇 bootstrap 1000 次）。
- 决策等价性：R 的阈值取 τ/B̂ 时，R>τ/B̂ ⟺ Z>τ，FAR/Pd 逐位相同。

结论：除以 B(α) 在本数据集上既不改格内序也不改跨格序，是纯尺度重参数化；它保留为诊断量的依据是数值上的秩不变性，而非定性措辞。Rₐ 在小偏置处放大 PSD 估计误差、高 SNR 饱和的性质属于估计误差敏感性问题，不在本池帧序层面体现。

## 7. 与旧稿/旧 CSV 的数字对照

| 位置 | 旧值 | 本轮值 | 说明 |
| --- | --- | --- | --- |
| `rev_g2_e4_ablation_pooled.csv` L3–6（−5 dB 自适应 AUC） | 0.7468（C2/C3/C4/C5 复制） | 0.7561（C2–C5 同秩，见 §5 证明） | 帧池重建（94,310 帧/SNR，旧 98,610）；秩层一致性保留，数值小幅变化来自帧选择 |
| 同 CSV C1 −5 dB AUC | 0.7187 | 0.7154 | 同上 |
| 同 CSV dev-FAR 列 | `not computable` | 1.17% / 1.23%（pooled） | 本轮用 510 段 dev-null 真算，旧列作废 |
| `sec6_experiments.tex` L515 E4 deployed Pd@1% | 0.0544（旧 E4 池 246,525 null 帧） | 本池 C5 Pd@dev 0.0433 | 两池构造不同；本包数字只对应 W2 重建池，不回写旧 E4 结论 |
| `response_letter.tex` L210 R4.18 | "raw adaptive, z-score, bias-subtracted, full-calibrated … identical frame rank" | 秩等价成立（ρ=1.0），但阈值层 FAR 分离已在 §4 量化 | 旧句缺阈值层数字，本轮补齐 |

## 8. 闸门 G1 自判

| 判定式 | 实测 | 判定 |
| --- | --- | --- |
| 5 行 × 7 字段（AUC/EER/Pd@1%/Pd@5%/d′/dev-FAR/n_frames）非空且有 JSON key | 30 行（pooled+5SNR×5）×8 指标全非空；key 见 `results.json#ablation.rows` | PASS |
| 五配置 n_frames 相同 | pooled 471,550；逐 SNR 94,310，五配置一致 | PASS |
| 两两可分辨（\|ΔAUC\|≥0.002 或 \|ΔFAR\|≥0.2 pp）或有秩等价证明 | 9 对中 8 对可分辨；C3–C4 为正缩放+零阈值等价，解析证明 + ρ=1.0/ΔAUC=0 反证（§5） | PASS |
| dev-frozen FAR 由 510 段 dev-null 真算 | τ 来自 `dev_pool.npz` null；Wilson CI 落盘 | PASS |
| 一条命令重跑 | `manifest.json#reproduce_command` | PASS |

**G1 判定：PASS**（含一对有证明的秩等价配置，未伪造差异凑五行）。

## 9. 产物清单

- `results.json` — 机器可读权威数字（items + ablation + bias_norm）
- `results.csv` — 长表：scope × config × metric
- `ablation_metrics.json/.csv`、`bias_norm_metrics.json/.csv` — 中间分析结果
- `build_pool.py` / `analyze_ablation.py` / `analyze_bias_norm.py` / `make_deliverables.py` — 可复现脚本
- `manifest.json` — 种子、规模、标定值、脚本 sha256
- `RUN_LOG.txt` — 命令行、起止、机器、耗时
- `sidecars/` — 逐话语帧打分中间件
