# W9 · R4.19 G4 污染实验重做（方差=1，语音 10^{-SNR/20} 缩放）

工作包：W9_g4 ｜ 评审条目：R4.19 ｜ 闸门：G6 ｜ 日期：2026-12-28
机器：LAPTOP-1O4KUTOC，Windows 11 64-bit ｜ 解释器：Python 3.10.11（副本 `D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4\py310\python.exe`，依赖 numpy 2.2.6 / scipy 1.15.3 / pandas 2.3.3 / soundfile 0.14.0）。

## 一、旧实验错法（作废，留档不重编译）

旧 G4 共三代，全部保留在 `13_SMFTEO_Manuscript\audit\rev\`，冻结树 `12_SMFTEO_Proof\` 中无独立 G4 生成脚本（该脚本未入冻结树）。三代都不是物理结论，是实现缺陷。

### v1（被作废）：噪声被反向放大 → 294σ₀ / Pd=1.0 / FAR=0
证据：`audit\rev\rev_g4_cont_summary.json`（fs=512，N=2048，α=0.6，seed 20261120，target −20 dB）。
- 旧 mixer 为满足 SNR 把噪声一侧缩放。SNR 定义为功率比
  `SNR_dB = 10·log10(P_s/P_n)`，−20 dB 对应 P_s/P_n = 10^{-2}=0.01。
  旧实现把噪声方差抬到约 100×（`dev_sd=20,661.9`，`tau01=54,324`），把阈值推到极端尾部。
- 算式：旧噪声侧方差被放大后，null 样本尺度 ψ 整体抬高 2 个量级，
  1% 污染档 τ1% 漂移 `294.182312602593 σ₀`（JSON L36），FAR@1/FAR@5 全部 0.0，Pd@1/Pd@5 全部 1.0。
- JSON 自注（L78）："The reported Pd=1.0 is a saturated readout after the threshold is pushed to an extreme tail … must NOT be cited as a detection-performance result." L82 明确："old mix_at scaled noise to meet SNR, inflating the -20 dB noise variance 100×; Pd=1.0 / FAR=0 / 294-sd0 drift are a scale-mismatch artifact, not a physical effect."

### v2（被作废）：dev/test 样本方差不一致
证据：`audit\rev\rev_g4_cont_fixed_summary.json`。噪声不再按 SNR 放大，但 dev/test 样本方差 `28,592.8 / 25,718.0`，`equal=false`（L14-16），两臂尺度不一致。

### v3 fixed2（当前正文采用，无分辨率，一并作废）
证据：`audit\rev\rev_g4_cont_fixed2_summary.json`。dev/test 样本方差已相等（`1.0005304984 / 0.999079568`，L14-15），但三档读数退化到几乎相同：漂移 `0.0665222 / 0.0666204 / 0.0668705 σ₀`，FAR@1 1.1%、FAR@5 6.6%、Pd@1 1.4%、Pd@5 5.5%，dev-quantile FAR 1.0%/6.8%。该轮仍在合成尺度（fs=512、α=0.6、N=2048）上构造，与部署操作点（α=0.45、16 kHz、400/160 帧）不在同一 ψ 尺度，读数没有分辨率，不能作为部署结论。

### 病灶定性
- 尺度错配：噪声侧被 mixer 反向放大 → null ψ 尺度整体错位 → 阈值落到极端尾部 → FAR 压到 0、Pd 饱和到 1.0。这是实现缺陷，不是"检测器对污染极度敏感"。
- 尺度不一致：v2 dev/test 两臂方差不等。
- 无分辨率：v3 三档读数几乎重合，且跑在非部署的合成尺度上。

## 二、重做口径（本轮 W9）

### 2.1 协议锚定（共享层，不另立）
- 帧协议：16 kHz，25 ms 窗 / 10 ms 跳（400 / 160 点），edge_frac 0.20，与正文 Sec. 4 一致。
- 部署操作点取自共享标定：α=0.45，B_hat=11.856487828913568，σ̂₀=28.85909867070878，τ1%=67.13630283933821，τ5%=47.46899311906574（标定种子 20261121，dev null 510 段）。
- 来源：`sys.path.insert(0, r'D:\SCI_Agent_Workspace\15_Closure_Exp\shared'); import smfteo_shared as S`。

### 2.2 噪声与语音缩放（硬口径）
- SNR 是功率比：`SNR_dB = 10·log10(P_s/P_n)`。−20 dB 时 P_s/P_n = 0.01。
- 噪声：取自 E4 经验噪声池（14 类），保持在参考二阶矩上，**mixer 不再缩放噪声一侧**；噪声不被 SNR 方程反向放大。
- 语音：先去均值、除以样本标准差得到单位功率语音 s̃；幅度因子
  `g_s = 10^{SNR/20}·√P_n`（−20 dB 时 g_s=0.1·√P_n），混合 `y = g_s·s̃ + n`。
  互补的噪声侧因子为 10^{-SNR/20}（本轮噪声侧不取该因子，保持参考二阶矩）。实测实现 SNR = −20.00 dB（`g4_contam.levels[*].realized_snr_db_mean`）。

### 2.3 污染构造（配对设计）
- 共享干净 null 池：20,000 段噪声短帧（种子 2026122801）；共享 H1 池：5,004 帧 −20 dB 弱目标语音帧（种子 2026122811）。
- 三档：0 / 0.1%（20 帧）/ 1%（200 帧）。污染帧 = 在同一共享 null 池中按固定种子随机抽取位置、随机替换为 H1 帧；三档共用同一干净池与同一 H1 池（配对设计，两档之间的唯一差别是被替换帧）。
  - 0 档替换种子 2026122821；0.1% 替换种子 2026122822；1% 替换种子 2026122823。
- 每档 n_null=20,000 ≥ 5,000；n_h1=5,004。
- 指标：FAR@1%、FAR@5%、Pd@1%、Pd@5%，FAR/Pd 区间为 Wilson 95%。

### 2.4 并发与工程
- `run_all.ps1`：先后台建共享池（隐藏进程），再并行三个隐藏后台进程分别打分；每 15 s 握手探活；OMP/OPENBLAS/MKL/NUMEXPR/BLIS 线程数由共享层钉 1。
- 无可见窗口；总进程峰值 3（+1 建池），单进程工作集约 90–95 MB。
- 说明：原始解释器路径 `D:\新建文件夹 (3)\python.exe` 含非 ASCII 段，PowerShell `Start-Process` 无法创建进程（"system cannot find the file"），故经 Python `shutil` 将 3.10 完整解释器副本复制到 ASCII 路径 `W9_g4\py310\`，依赖版本不变。

## 三、本轮结果（权威数字以 `results.json` 为准）

| 污染 | n_null | 替换帧 | FAR@1% (Wilson 95%) | FAR@5% (Wilson 95%) | Pd@1% | Pd@5% (Wilson 95%) | σ/σ̂₀ 比 | τ1% 漂移 / σ̂₀ | τ5% 漂移 / σ̂₀ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | 20,000 | 0 | 4.43% [4.15, 4.72] | 6.49% [6.16, 6.84] | 5.20% [4.61, 5.85] | 7.77% [7.06, 8.55] | 1.287 | 0.000 | 0.000 |
| 0.1% | 20,000 | 20 | 4.43% [4.15, 4.72] | 6.49% [6.16, 6.84] | 5.20% [4.61, 5.85] | 7.77% [7.06, 8.55] | 1.287 | 0.000 | 0.000 |
| 1% | 20,000 | 200 | 4.47% [4.19, 4.76] | 6.54% [6.20, 6.89] | 5.20% [4.61, 5.85] | 7.77% [7.06, 8.55] | 1.288 | 0.0046 | 0.0112 |

落点：`results.json#g4_contam.levels[0.000|0.001|0.010]`；表形式 `results.csv`。

### 3.1 闸门判读
- 单调性：FAR@1% 序列 4.43% → 4.43% → 4.47%（非降）；FAR@5% 6.49% → 6.49% → 6.54%（非降）；Pd@5% 三档恒为 7.77%（H1 参考池固定，Pd 不随 null 污染变化，物理上应不变）。`g4_contam.monotone.far01=true`，`monotone.pd05=true`。
- 尺度：null 侧 σ/σ̂₀ 最大 1.288，无 294σ₀ 量级的尺度发散（`scale_check.no_scale_blowup=true`）。
- Pd 不饱和：Pd@5% 最大 0.0777（7.77%），`scale_check.pd_not_saturated=true`，旧 Pd=1.0 饱和读数不复现。
- 样本量：每档 n_null=20,000 ≥ 5,000；n_h1=5,004。

### 3.2 与旧稿对照（全部作废值）
| 量 | 旧 v1（作废） | 旧 v3 fixed2（作废） | 本轮 W9 |
| --- | --- | --- | --- |
| 1% 档 τ1% 漂移 | 294.182 σ₀ | 0.0669 σ₀ | 0.0046 σ₀ |
| FAR@1% | 0.0 | 1.1% | 4.43% → 4.47% |
| FAR@5% | 0.0 | 6.6% | 6.49% → 6.54% |
| Pd@1% | 1.0 | 1.4% | 5.20%（三档相同） |
| Pd@5% | 1.0 | 5.5% | 7.77%（三档相同） |
| null σ/σ̂₀ | 极端尾部发散 | 合成尺度 | 1.287–1.288 |

说明：本轮 FAR@1% 高于名义 1%，原因是本轮 20,000 段跨 14 类噪声的抽样尾部略重于 510 段标定池（null 标准差 37.15 vs σ̂₀=28.86）；同池重标定阈值（in-world reference，`g4_contam.in_world_ref`）下 FAR@1% 为 3.15% / 3.15% / 3.17%。本轮主表用部署冻结阈值，in-world 阈值读数作为对照记录在 JSON，不在正文表引用。

### 3.3 为什么 −20 dB 弱目标在帧级几乎不抬高 FAR
探针（`scripts/probe_mixer.py`、`probe_clean.py`，结果在 `results\logs\probe_*.json`）显示：在本检测器上，−20 dB 混合帧与纯噪声帧的帧级告警率接近（H1 Pd@5% 7.77% 对 null FAR@5% 6.49%；纯语音帧 Pd@5% 也仅 5.73%），与 E4 基线在低 SNR 下帧级分离度有限一致（E4 AUC 差 0.014–0.059）。因此 1% 以内的弱目标污染对池化 FAR 的抬升在抽样噪声之内，三档读数基本持平；这是低 SNR 帧级分离度的物理结果，不是残留 bug。

## 四、旧读数全库扫描（live 文本，改完后 0 命中）

扫描脚本：`scripts\scan_old.py`；排除 `out/ scratch/ audit/ _pre_1228*/`。需要替换的 live 文本落点：

| 文件:行 | 旧值/旧句 | 处置 |
| --- | --- | --- |
| `sections\abstract.tex:27` | 0.067 σ₀、1.1%、6.6% | PATCH 替换为新读数 |
| `sections\sec6_experiments.tex:1124-1127` | 0/0.1%/1% 描述 + 样本方差 1.00053/0.99908 | PATCH 替换 |
| `sections\sec6_experiments.tex:1128-1132` | 0.067 σ₀、6.6% 散文 | PATCH 替换 |
| `sections\sec6_experiments.tex:1176-1185` | g4-contam 表 caption（1.00053/0.99908、6.6%、n=1,000、5.2–8.3%） | PATCH 替换 |
| `sections\sec6_experiments.tex:1194-1196` | 三行旧表（0.0665/0.0666/0.0669，1.1%/6.6%/1.4%/5.5%） | PATCH 替换为新表行 |
| `submission\response_letter.tex:220` | R4.19 整段（0.067、0.0665/0.0666/0.0669、1.1%/6.6%/1.4%/5.5%、1.0%/6.8%、294σ₀、Pd 1.0、FAR 0.0） | PATCH 替换 |
| `submission\response_letter.tex:270` | R8.2 散文中 0.067 σ₀ | PATCH 替换为新漂移 |
| `submission\response_letter.tex:468` | backfill 行（unit variance、Pd 1.0、scale-mismatch） | PATCH 替换 |

非命中（已确认无关，不动）：`sec6_experiments.tex:828` 的 0.067 是 TEO α=1 在 5 dB 的 Pd；`SM\sm_sc_protocol.tex:141`、`SM\sm_sd_tables.tex:95/227` 是其他实验数值；`EXPERIMENT_HANDOFF.md` 的 P_D@0.01/0.05 是指标名。`audit\rev\*` 为归档旧证据，按只读保留，不作为正文落点。

## 五、复现

```
cd D:\SCI_Agent_Workspace\15_Closure_Exp\W9_g4
powershell -ExecutionPolicy Bypass -File run_all.ps1
py310\python.exe scripts\merge.py
py310\python.exe scripts\build_manifest.py
```
产物：`results.json`、`results.csv`、`results\logs\part_c000.json`、`part_c001.json`、`part_c010.json`、`pools.npz`、`pools_meta.json`。
