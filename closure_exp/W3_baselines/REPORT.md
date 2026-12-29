# W3 · 对手检测器实跑与同类成本实测 — REPORT

**工作包**：W3_baselines（R5.1 成本表；支撑 R4.11 / R8.1 的 CFAR 实跑）
**生成时间**：2026-12-28（UTC+8）
**帧池**：E4 test-clean 全部 2,620 个 utterance 单元；5 档 SNR（−5 / 0 / 5 / 10 / 15 dB）；
总帧 **471,550**，pooled 每臂 **235,775** 帧（H1 / H0 等长）。
**协议层**：`D:\SCI_Agent_Workspace\15_Closure_Exp\shared\smfteo_shared.py`（冻结 op point：
α=0.45，B̂=11.8564878，σ̂₀=28.8590987，τ=67.1363028）。
**解释器**：`D:\新建文件夹 (3)\python.exe`（CPython 3.10.11，NumPy 2.2.6）；每进程
`OMP_NUM_THREADS=1`；计时与打分同进程、同套输入。

---

## 1. 跑了哪些检测器（同一 harness、同一批帧）

| 代号 | 检测器 | 定义 / 参数 |
| --- | --- | --- |
| `energy` | 短时能量 | 帧内 mean(x²)，无归一化 |
| `teo_a1` | Classical TEO（α=1） | 复现 `common.baselines` 的 ψ_α，α=1；两次分数阶导数 |
| `glrt_220/500/1000` | GH / 白化前匹配滤波器 | 张成 span{cos, sin}，载波 220 / 500 / 1000 Hz；**白噪声参考**（未做 PSD 白化，见 §5） |
| `ca_cfar` | CA-CFAR | 时间顺序滑窗；参考半窗 L=8 帧，保护单元 G=2 帧，参考集 R=2(L−G)=12；判决量 e_i / μ_i（参考窗均值） |
| `os_cfar` | OS-CFAR | 同一窗结构；阶数 r=⌈0.75·12⌉=9；判决量 e_i / q_r（参考窗第 r 阶统计量） |
| `hf` | 高频能量比 | >3 kHz 频段能量 / 全带能量（rFFT） |
| `dstar` | 本文部署检测器 d*（α=0.45） | ψ_0.45 − B̂；阈值用冻结 op τ，作同表对照 |

**CFAR 必须按时间顺序算**：CFAR 判决量在完整的有序混合流 / 噪声流上计算（不打乱帧序），
取到与其它检测器相同的 H1/H0 索引后再打分。边界帧参考窗按可用单元裁剪。

## 2. 阈值标定（dev-only，不碰测试池）

- 对手检测器（energy / teo / glrt / ca / os / hf）：在 dev 空池 510 帧上取原始分数的
  **99% 经验分位数**作为阈值（对应 dev-null 名义 FAR≤1%）；CFAR 阈值在 dev 有序噪声段流上
  按同一规则标定。
- `dstar`：沿用冻结的 Gaussian op 阈值 τ=67.1363028（不重新标定）。
- 测试池上报告的 FAR 为该阈值下的**实测** FAR（Wilson 95% CI），不是名义值。

## 3. 指标口径

- **AUC**：ROC 面积，`S.auc`。
- **FAR@1%**：标定阈值下实测虚警率，Wilson 95% CI（`S.wilson`）。
- **Pd@1%**：ROC 口径，FAR≤1% 工作点处的检出率（`metrics.pd_at_far`，与正文 Table 11
  `pd_far01` 同一口径）；另在 `results.csv` 保留 `pd_at_tau`（标定阈值下检出率）。
- **d′**：`metrics.dprime`。
- 逐 SNR 与 pooled 分列；样本量随表给出。

## 4. 成本实测口径（整数，无 O(N) 符号）

- **乘法 / 加法 / FFT 计数**：按本包实现的实际数据通路逐元素计数（N=400 点/帧）。
  一次 FFT 的蝶形复乘按 (N/2)·log₂N 计；一次复乘折合 4 个实乘（2 实乘 + 2 虚乘），与 E9
  `fixed_point` 约定一致。FFT 点数 = FFT 调用次数 × N。计数明细见 `results.csv` 的
  `mults / adds / fft_calls / fft_points` 列与 `cost.json#detectors.*.arithmetic`。
- **单帧耗时**：N=**24,000** 帧（≥20,000 门槛），批次 32 帧；报告中位数 / p95 / 均值，
  单位 µs；同进程同套输入。
- **峰值内存**：`tracemalloc` 跟踪峰值相对基线的增量（kB）；psutil RSS 在本机不可用
  （`rss_bytes=null`），故以 tracemalloc 为准。
- **查表 / 常量表字节**：按实际构造的 Q15 常量表实测（int16 mantissa ×2 B + 块指数 + 标量）。
- **离线（staged）成本**：151 点 α 网格搜索与 Welch PSD 矩估计是**一次性部署成本**，
  单独列在 `offline.json`，**不摊入**在线单帧成本。

### 4.1 在线成本总表（pooled，宿主实测）

| 检测器 | 乘/帧 | 加/帧 | FFT 调用 | FFT 点数 | µs/帧 中位 | µs/帧 p95 | 峰值内存 kB | 表存储 B | AUC | FAR@1% (95% CI) | Pd@1% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Energy | 400 | 400 | 0 | 0 | 0.81 | 0.91 | 266.24 | 0 | 0.8757 | 0.0031 [0.0028, 0.0033] | 0.0418 |
| Classical TEO α=1 | 24,745 | 800 | 3 | 1,200 | 25.46 | 56.67 | 1,818.82 | 0 | 0.8351 | 0.0060 [0.0057, 0.0063] | 0.0182 |
| GH MF 220 Hz | 1,606 | 800 | 0 | 0 | 2.10 | 3.59 | 13.85 | 1,608 | 0.8325 | 0.0014 [0.0013, 0.0016] | 0.1289 |
| GH MF 500 Hz | 1,606 | 800 | 0 | 0 | 2.18 | 4.98 | 13.18 | 1,608 | 0.8490 | 0.0043 [0.0040, 0.0046] | 0.1134 |
| GH MF 1000 Hz | 1,606 | 800 | 0 | 0 | 2.01 | 5.79 | 13.18 | 1,608 | 0.7741 | 0.0074 [0.0071, 0.0078] | 0.0481 |
| CA-CFAR | 1 | 11 | 0 | 0 | 4.52 | 6.30 | 266.89 | 0 | 0.6722 | 0.0136 [0.0132, 0.0141] | 0.0130 |
| OS-CFAR | 1 | 66 | 0 | 0 | 8.76 | 16.91 | 265.61 | 0 | 0.6166 | 0.0174 [0.0169, 0.0180] | 0.0135 |
| High-band >3 kHz | 7,117 | 201 | 1 | 400 | 5.10 | 14.51 | 302.74 | 0 | 0.4788 | 0.0169 [0.0164, 0.0175] | 0.0200 |
| **Proposed d* α=0.45** | 24,745 | 800 | 3 | 1,200 | 144.41 | 242.18 | 1,821.57 | 3,228 | 0.8878 | 0.0152 [0.0147, 0.0157] | 0.0255 |

> 说明：`dstar` / `teo_a1` 的 24,745 为本包宿主浮点通路元素级实乘计数（FFT 实乘折算 +
> 两次乘子集 + 瞬时项）；正文 E9 固定点解析口径的代数乘法总数为 **10,915**（已在
> `results.json#cost_table[*].manuscript_algebraic_mults` 保留交叉引用，见 SM
> `S:tab-resources`）。两套口径不可互换。单帧耗时在共享机器上存在运行间波动，上表为
> 最后一次 24,000 帧基准读数，原始分布见 `cost.json`。

### 4.2 离线 / 分阶段部署成本（一次性，不进在线单帧）

| 阶段 | 内容 | 实测 |
| --- | --- | --- |
| O1 | Welch PSD + 矩 M(q)（dev 空池 510 帧，129 频段） | 17.32 ms |
| O2 | 151 点 α 网格搜索（每点过 dev 空池 + H1 池） | 5.801 s；中位 38.26 ms/点，p95 46.93 ms/点；扫程总乘 3,736,495 |
| 在线 | 单帧 d* 通路 | 见 §4.1 表 |

## 5. 必须回答的审稿点

### 5.1 CFAR 到底跑没跑？—— **跑了，有实测数字**
CA-CFAR 与 OS-CFAR 都在时间顺序流上实现、dev-null 标定后在同一测试帧池上打分；
pooled AUC 分别 0.6722 / 0.6166，FAR@1% 1.36% / 1.74%，成本见 §4.1。旧审计表
`rev_r51_cost_table_detector.csv` 里 CFAR 行写的 "not implemented in the harness;
analytical complexity only" 在本包已被替换为实测行。

### 5.2 同协议实测下，相对对手的优势是否仍成立？—— **部分成立，不粉饰**

- **对 TEO / GH 匹配滤波 / 两类 CFAR / 高频能量**：d* 在 pooled AUC 上领先
  （0.8878 vs 0.8351 / 0.8490 / 0.6722 / 0.6166 / 0.4788），且逐 SNR 无反转劣势。
- **对宽带短时能量**：优势**不成立**于高 SNR 段。
  - pooled AUC：d* 0.8878 略高于 energy 0.8757；
  - −5 dB：d* 0.7567 > energy 0.7168；0 dB：0.8526 ≈ 0.8513；
  - 5 / 10 / 15 dB：energy（0.9484 / 0.9882 / 0.9981）均高于 d*（0.9271 / 0.9713 / 0.9911）。
- **条件结论**：d* 的相对优势集中在 **低 SNR（−5 / 0 dB）与 pooled 排序**；在
  ≥5 dB 的高 SNR 段，宽带能量检测器以更低成本（0.81 µs/帧、400 乘、0 表存储）达到
  持平或更好的 AUC。本包不在正文主张 d* 对能量检测器在所有 SNR 段占优。
- **d′ 提示**：本 harness 下 energy 的 pooled d′=0.451 高于 d* 的 0.271；说明在该
  帧池上 d* 的主要收益是排序/AUC 与低 SNR 段，而非峰间分离度。

### 5.3 数学上无法在帧级 harness 内定义的对手
- **白化 GH / 广义似然比（PSD 白化版）**：需要噪声 PSD 在线估计；本包 GH 行采用
  **白噪声参考**的最接近可跑替代（span{cos,sin} 匹配滤波），未做 PSD 白化。若审稿人
  要求白化版，需在线 Welch 估计，成本另计——本包不把白化版的分数记到 GH 名下。
- 其余对手均可在帧级 harness 内定义并已实跑。

## 6. 与旧稿的对应 / 已修复病灶

- 旧 `rev_r51_cost_table_detector.csv`：Energy / TEO / GLRT 的 `per_frame_mults` 为
  "O(N)" 量级符号；CFAR 行为 "not implemented"。本包全部替换为整数实测 + 实测时序/内存。
- 答复信 R5.1 旧表述 "transcribed from the original papers; no like-for-like runtime or
  storage re-measurement" 已由本包同类实测取代；R4.11 / R8.1 引用的 CFAR 对照在本包落地。
- 正文改动只写进 `PATCH.md`，未触碰 `submission\source.zip`、`submission\*.pdf`、
  `SM\build_sm3.ps1`。

## 7. 局限与未尽事项

- 计时在宿主浮点 NumPy 通路测得，不是嵌入式硬件周期；嵌入式 cycle 边界仍以 E9 / SM
  `S:tab-instmodel` 为准。
- tracemalloc 峰值含 Python 解释器与批次缓冲增量，跨检测器相对比较有效，绝对值不宜
  当作设备 RAM 占用。
- GH 三载波为敏感性扫描；正文主表可选 500 Hz（pooled AUC 最高）作为 GH 代表行。
- psutil RSS 在本机不可用，未采集 RSS 绝对值。

## 8. 产物清单

`results.json`（成本表 + 逐 SNR 指标 + 离线 staged 成本 + R5.1/R4.11/R8.1 条目）、
`results.csv`（检测器 × SNR 全明细）、`cost.json`、`offline.json`、`scores.npz`（原始分数）、
`w3_core.py` / `run_w3.py` / `compute_metrics.py` / `bench_cost.py` /
`bench_offline.py` / `assemble.py`、`manifest.json`、`PATCH.md`、`RUN_LOG.txt`。
