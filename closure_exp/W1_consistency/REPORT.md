# W1 数字口径重算与三方对齐 — 报告（2026-12-28）

工作包：`D:\SCI_Agent_Workspace\15_Closure_Exp\W1_consistency\`
解释器：`D:\新建文件夹 (3)\python.exe`（numpy 2.2.6 / scipy 1.15.3 / pandas 2.3.3）
复算脚本：`recompute.py`（一条命令重跑全部块：`python recompute.py`）
机器可读产物：`results.json`（19 条记录，含权威值/出处/复算命令/判定）、`results.csv`（同内容扁平化）
替换清单：`FIX_LIST.csv`；可粘贴句子与表行：`PATCH.md`；运行握手：`RUN_LOG.txt`

只读区未改动：`13_SMFTEO_Manuscript\**`、`12_SMFTEO_Proof\**`；未触碰 `submission\source.zip`、`submission\*.pdf`、`SM\build_sm3.ps1`。

---

## 0. 闸门自判（对应 GATES_closure_1228.md）

| 闸门 | 范围 | 判定 | 实测摘要 | 重跑次数 |
| --- | --- | --- | --- | --- |
| G4 | Q9/Q11/Q15（含 Q13）三方差 | **REWORK（1 行）** | 点估计重算与持久化产物 \|Δ\|≤1e-4 全通过；三方字符串比对发现正文表 Q11 95% 区间下限仍为归档值 -0.0003，应为 -0.0002（FIX_LIST #1） | 1 |
| G5 | E3-T legacy FAR/Pd | **PASS** | 八个数字（11.36/17.08；0.818/0.868；0.94/4.27；0.725/0.786）逐个有 JSON 落点；FAR 差 ≤0.01 pp、Pd 差 ≤0.001 | 1 |
| G9 | R4.9 拟合常数 | **REWORK（补正文落点）** | 复算 7.50/0.76/0.095 = K/Cσ，与 CSV 差 ≤0.5%（7.5029/0.7603/0.09458，偏差 0.04%/0.04%/0.44%）；同时给出 K/Cα=0.7165/0.4976/0.0473；当前正文无 K 数值落点，PATCH §3.1 补句 | 1 |

判定口径：权威值一律取冻结证据树中的持久化产物；本次重跑作为独立验证抽样。点估计允许偏差 1e-4；CI 端点为百分位 bootstrap 重抽样噪声，与持久化产物最大端点差 0.000302（Q9），在闸门允许的抽样波动内。

---

## 1. 逐条结论

### (a) E9 四档定点宽度置信区间（G4）

**权威值**（`12_SMFTEO_Proof/experiments/E9/e9_paired_ci.json`，204 句 / 39 说话人 / 17 环境，簇=说话人，2000 次，seed 20261122，百分位 bootstrap）：

| 宽度 | ΔAUC 点估计 | 95% 区间 | 90% 区间 |
| --- | --- | --- | --- |
| Q15 | +0.001057 | [-0.000240, 0.002946] | [-0.000052, 0.002521] |
| Q13 | +0.001322 | [0.000145, 0.003350] | [0.000269, 0.002935] |
| Q11 | +0.001045 | [-0.000222, 0.002984] | [-0.000011, 0.002577] |
| Q9  | +0.006584 | [0.002217, 0.012339] | [0.002753, 0.011435] |

重跑验证（`results.json#E9_*` 的 `my_rerun`）：点估计差 Q15 0 / Q13 1.2e-5 / Q11 0 / Q9 1.2e-5，全部 ≤1e-4；CI 端点最大差 0.000302。

三方现状：
- 正文表 `sections/sec6_experiments.tex:1366-1369`：Q15/Q13/Q9 已对齐；**Q11 下限 -0.0003 为归档 `archived_report_ci95`，应改 -0.0002**（FIX_LIST #1）。
- 正文散文 L1334（Q15 90%）、L1343（Q9 95%/90%）：已对齐，区间类型标注一致。
- SM `SM/sm_sc_protocol.tex:532-535`：四档 95%/90% 已对齐（Q13 90% 上界 0.0029、Q11 90% 下界 -0.0000 与四舍五入一致）。
- 摘要 `abstract.tex:30`：Q15 90% [-0.0001,0.0025] 已对齐。
- 答复信 R4.17 L208：Q15 90% 已对齐；其余宽度答复信未复述 CI。

**冲突点名**：`sections/sec6_experiments.tex:1368`，旧片段 `$[-0.0003,0.0030]$` → 新 `$[-0.0002,0.0030]$`。

### (b) E3-T legacy FAR 与 Pd（G5）

**权威值**（`12_SMFTEO_Proof/experiments/E3/e3_far_persisted.csv`；`audit/rev/rev_e3t_recal_summary.json` #rows/pooled，n_h0=28,800）：

| 臂 | FAR@1% | FAR@5% | Pd@1% | Pd@5% |
| --- | --- | --- | --- | --- |
| 迁移（legacy，未重标定） | 11.3646% [11.00,11.74] | 17.0833% [16.65,17.52] | 0.81847 | 0.86806 |
| 估计检验集（同家族） | 1.0417% [0.93,1.17] | 5.2917% [5.04,5.56] | — | — |
| 逐族重标定 | 0.9375% | 4.2708% | 0.72504 | 0.78576 |

落盘现状：正文表 L393/L456、散文 L254/L264/L472、Sec.7 L100-109、答复信 L110 均与上表一致；八个闸门数字逐个可回溯到 JSON key。同家族 1.04%/5.29% 与重标定 0.94%/4.27% 是两条独立持久化记录，禁止合并到同一读数。

### (c) tab:fixed 归档区间定位

即 (a) 中唯一残留归档行：`sections/sec6_experiments.tex:1368`（Q11）。归档值来源 `archived_report_ci95=[-0.0003,0.0030]`；重算值 `[-0.000222,0.002984]`。替换行见 PATCH §1.1。

### (d) R4.9 拟合常数 K（G9）

**权威值**（`audit/rev/rev_p6_amfm_fit.csv`；`audit/rev/rev_p6_summary.json` #bound_check）：

| α | K | Cσ=sin²(πα/2) | K/Cσ | Cα=max{1,(2α)²/2} | K/Cα |
| --- | --- | --- | --- | --- | --- |
| 0.2 | 0.716461 | 0.095492 | 7.5029 | 1.0 | 0.7165 |
| 0.6 | 0.497627 | 0.654508 | 0.7603 | 1.0 | 0.4976 |
| 1.0 | 0.094583 | 1.000000 | 0.09458 | 2.0 | 0.04729 |

复算核对：7.5029→7.50（0.04%）、0.7603→0.76（0.04%）、0.09458→0.095（0.44%），均 ≤0.5%。**注意口径**：答复信/正文引用的 7.50/0.76/0.095 是 K/Cσ（锚点归一化比值），不是 K/Cα；界约束成立的判据是 K<Cα，即 K/Cα=0.7165/0.4976/0.0473，两者不可互换。当前正文（`sec5_theory.tex:45-52`）只写了界的存在性，未给 K 数值落点；PATCH §3.1 补带定义式与两组比值的句子。

### (e) R1.2 α=0 端点退化边界读数

持久化选择记录 `audit/revD/alpha_vs_carrier_selections.csv`（187 选择 × 3 载波）**无**端点钳位：最小选中阶 0.13（bootstrap）/0.15（base），`results.json#R12_clamped` 的 `n_clamped=0`。

- α=0 端点：乘子为恒等算子 Ψα(x)≡0，AUC 构造性为 0.5，只用于标定网格下界；**不计入部署阶对比、不计入任何性能基线**，结论落到最近的可容许内部阶。
- 上界 α=1.50：属于被拒绝的经验参考选择器（单调爬到上边界），单列标注为钳位边界点，不是选中工作阶。
- 被钳位单元格清单：在本批持久化记录中为空；唯一可核验的边界读数位置为载波扫描图（Sec.6.5 / Fig.7）与答复信 R1.2。处理方式与补句见 PATCH §4。

### (f) 其余 D 组硬冲突

1. **约束选择器 fires（R1.1）**：`audit/revD/far_constrained_selector_summary.json#selections.0.01`，α*=0.48，dev-FAR=0.0058823，n_dev_null=510 → **3 fires / 510 = 0.5882%**。正文 L194 已写 3 fires；“11 fires”与 0.59% 互斥，11/510=2.16% 无落点。
2. **0.5948 尾差口径（R2.5）**：持久化 dev null p99=0.64034、test null 池化 p99=0.44112（`audit/rev4/rev4_gh_null_quantiles.csv`）；0.5948=0.64034−0.0455（15 dB 桶 test-null p99）。0.64034−0.44112=0.19922。正文 L826-827 已把 15 dB 桶 0.0455 与池化 0.4411 分开陈述；**15 dB 桶 p99=0.0455 未在审计树内落为分 SNR 行**（见缺口 §2）。
3. **mode-(b) 分布统计（R1.1）**：`audit/revD/alpha_vs_carrier.csv#1000`。base 臂：中位 0.45、IQR 0.40–0.51、范围 0.29–0.65、std 0.091、0.45±0.05 内 47.1%、0.35±0.05 内 11.8%；bootstrap 臂：mode 0.42、中位 0.45、IQR 0.395–0.51、范围 0.24–0.78、std 0.099、44.9%/17.6%。正文 Sec.6.1 读 base 臂已对齐；答复信 L78 读 bootstrap 臂，std 0.096→0.099、45.5%→44.9%、mode 0.45→0.42（FIX_LIST #4）。
4. **Fig.5 图注（R4.16 旁）**：正文 L337-338 已为“0.010% at 10 dB and 0.002% at 15 dB”，与 `audit/closure_proof_round2_F15open.md` #22 一致；旧版“0.002% at 10 and 15”已不存在，PASS。
5. **四通道可部署 Pd（R2.5）**：`audit/revD/dev_vs_oracle_caliber.csv`（pooled，dev_calibrated vs oracle_test_null）：
   - energy：dev 0.0257/0.2177，oracle 0.0414/0.2624；
   - SPP：dev 0.0115/0.0954，oracle 0.0142/0.1128；
   - high band：dev 0.0104/0.0381，oracle 0.0099/0.0387；
   - voiced：dev 0.0502/0.1575，oracle 0.0494/0.1565；
   - low band：dev 0.0000/0.0001，oracle 0.0000/0.0001（接近随机，应单列写明）。
6. **五等分条件 AUC（R3.3）**：`audit/revD/energy_quintile_auc.csv#pooled`。energy 0.4961–0.5015、SPP 0.4979–0.5179、high band 0.5003–0.5188 与正文一致；**low band 0.4820–0.5026，正文下限 0.496 不成立**（FIX_LIST #2）。高 SNR 空 null 五等分为 NaN，标为不可解释，不读作层内判别。
7. **ρ=0.76（R2.5）**：持久化回放集 Spearman=0.86629（628,580 帧，`org_gh_metrics.json#pooled.spearman_gh_vs_energy`）；标注前端分裂上的 0.76 在本审计树内无 JSON/CSV 落点（FIX_LIST #3/#5/#6）。
8. **分组方差（R2.6）**：`audit/rev/rev_g4_group_variance_summary.json#detector=energy`，speaker H1/H0 组间/组内=0.08942/0.01126，utterance H1/H0=0.33337/0.03377；正文 L672-673 的 0.089/0.011、0.333/0.0338 对齐，PASS。
9. **能量基线两套并存（R2.5）**：compare-table Energy 池化 0.8738，分 SNR 0.7253/0.8464/0.9583/0.9930/0.9997；org-metrics 回放能量池化 0.8739，分 SNR 0.7141/0.8521/0.9500/0.9889/0.9982。正文 L807-808 把 org 套池化 0.8739 与 compare 套分 SNR 配在一起（口径混搭）；FIX_LIST #9 把池化改回 0.8738 并标注两套口径，禁止混进同一表。

---

## 2. 缺口项（缺数据 + 可核验替代件）

| 编号 | 缺口读数 | 现状 | 替代件 / 闸门 |
| --- | --- | --- | --- |
| GAP-1 | 标注前端分裂上的 SPP–能量 Spearman 0.76 | 审计树内只有回放集 0.86629；标注分裂逐帧分数未持久化 | 替代：回放集 0.8663（`org_gh_metrics.json#pooled.spearman_gh_vs_energy`）。若需标注分裂值，须从 `audit/rev4/gh_staging/gh_scores.csv`（100,474,994 B，sha256 30c81c43…）按标注分裂重算，本包未做该重切 |
| GAP-2 | 15 dB 桶 test-null p99=0.0455 | 无分 SNR 持久化分位数行；仅有池化 test null p99=0.44112 | 替代：池化 test null p99 0.44112（`rev4_gh_null_quantiles.csv#test_null`）。0.0455 仅可在正文/图注标注为 15 dB 桶读数，不能与池化 p99 并列作同口径尾差 |
| GAP-3 | E4 阈值 σ̂₀=0.0661、τ0.01=0.1537、τ0.05=0.1087（正文 L305-306） | 未在本包重开 E4 `records_checkpoint.csv` 复核；与 `shared/calibration.json` 的 B_hat/σ0/τ 网格（α=0.45：B_hat=11.8565、σ̂₀=28.8591、τ(β=0.01)=67.1363）口径不同（归一化 Z vs 原始尺度） | 替代件：`shared/calibration.json` 逐 α 网格；阈值三数须回 E4 记录点表核对后定稿，本包不按旧值结案 |
| GAP-4 | 短窗均值 AUC 0.818/0.915/0.969（Sec.7 L156，10/…） | 审计树内未定位对应短窗记录 | 替代：正文 E4 分桶 AUC 基线表（Table baseline）；短窗三数需回 E4 短窗分支记录补落点 |
| GAP-5 | “5/12” 类计数（D 报告 N14） | 未在审计树定位源记录 | 替代：E4 2620 格 / 40 说话人分组计数（`rev_g4_group_variance_summary.json` #n_groups）；该计数需原始选择日志补证 |
| GAP-6 | R1.2 被钳位单元格明细 | 持久化选择记录无端点钳位；α=0/α=1.5 边界读数为定性描述 | 替代：`alpha_vs_carrier_selections.csv` 的 min/max（base 0.29–0.65，boot 0.24–0.78）；单元格清单表暂为空，随 E4 载波扫描记录补充 |

---

## 3. 已核验对齐项（无需改动，留痕）

- E3-T 八数字（G5）；Fig.5 图注 10 dB 0.010% / 15 dB 0.002%；选择器 3/510=0.588%；分组方差 0.089/0.011、0.333/0.0338；四通道 Pd（除 low band 需单列）；五等分 energy/SPP/high-band 区间；E9 Q15/Q13/Q9 区间与摘要 Q15 90%；SM 四档双区间。

## 4. 复现命令

```powershell
cd D:\SCI_Agent_Workspace\15_Closure_Exp\W1_consistency
& 'D:\新建文件夹 (3)\python.exe' recompute.py
```

输出：`results.json`、`results.csv`。单块重跑对应 `recompute.py` 内 `--block` 标签（e9 / e3t / fit / selector / gh / modeb / frontend / quintile / variance / clamp）。
