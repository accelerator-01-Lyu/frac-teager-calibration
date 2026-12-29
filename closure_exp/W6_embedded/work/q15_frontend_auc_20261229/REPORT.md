# Q15 (16-bit fixed-point) vs float64 on the full E4 speech benchmark — 复现报告

日期: 2026-12-29  ·  运行目录: `15_Closure_Exp\W6_embedded\work\q15_frontend_auc_20261229\`
解释器: `D:\新建文件夹 (3)\python.exe` (Python 3.10.11; numpy 2.2.6 / pandas 2.3.3 / scipy 1.15.3)
线程: OMP/OPENBLAS/MKL 均钉 1。内存峰值 < 1 GB（分块读写 628,580×400 int16 帧）。

## 1. 任务

把 shipped Q15 固件路径（`W6_embedded\src\q15replica.py`，α=0.20 部署阶，K=2 输入 headroom）
跑到完整 E4 前端帧池（2,620 句 test-clean × 5 SNR × 14 噪声类），与 float64 参考
（`common\smfteo_core.psi_alpha(fr, 0.20, dt=1/16000, edge_frac=0.20)`）对比
pooled 与 per-SNR AUC，并验证 float64 能复现论文在册数字。

## 2. 锚点与池口径（查证结论）

- **论文 pooled 0.8937 = 493,050 帧在册池的 frame-pooled AUC**（tab:far(b)，α=0.20 部署行）。
  直接由 `E4\run_v2_20261121_123205\records_checkpoint.csv` 的 `score_d_star` 复算：
  **0.89371997**（Δ = 2.0e-5，命中 ±0.0002 门限）。
- **per-SNR 锚点（E4_FULL_RESULT.md，493,050 checkpoint）全部精确复现**：
  −5/0/5/10/15 dB = 0.74681175 / 0.86860186 / 0.95005264 / 0.98565685 / 0.99606595
  （与在册值逐位一致，命中 ±0.002 门限）。
- **471,550 前端池** = W2 消融的独立一趟（cap 18，α=0.45，自含噪声实现；其 pooled 锚点为
  C1=0.8396 / C5=0.8897），不是 0.8937 的口径；其原始帧不在 W6 chunks 里。
- **628,580 回放池** = regen_frames.py 按 cap 24 重建的全覆盖池（26,200 个
  (utt,snr,cat,label) 单元 0 缺 0 多）。在册 493,050 池多数单元按 cap 18 记录
  （在册 H1 直方图 18:11295 / 24:1790 / 14:5 / 17:5 / 20:5；回放 24:13080 / 23:5 / …）——
  在册池的原始帧无法从 chunks 逐帧重建（RNG 消费随 cap 分叉），故 chunks 上的
  "registered_proxy"（每单元取前 k 帧）只是近似口径。
- **float 路径实现验证（独立重算，非套用论文分数）**：
  - 3,610 个"回放==在册"等数单元（86,430 帧）上，本运行重算的 float ψ（解量化帧 q/8192）
    与在册 `score_d_star` 回归：**slope = 1.00124, corr = 0.999986, MAE≈5.4e-5**
    （score_d_star = ψ − B_hat 为常数平移；slope≈1 且 corr≈1 即逐帧复现论文打分函数，
    残差仅为 K=2 输入量化噪声）。`05_final_checks.json`
  - 回放池上 float pooled = 0.89371989（对 0.8937 差 **+2.0e-5**）；per-SNR 与在册行最大差
    0.0024（−5 dB，回放池 speech-richer 的口径差异），其余 ≤0.0017。
  - 批量打分与 core.psi_alpha 逐帧一致性：max |diff| = 5.6e-17（`scores_float.json`）。

## 3. 主结果（628,580 回放池；唯一两个路径都可在同一帧上打分的完整口径）

| 口径 | float64 AUC | Q15 AUC | ΔAUC (Q15−float) |
|---|---|---|---|
| pooled | 0.89371989 | 0.82270914 | **−0.071011** |
| −5 dB | 0.74440977 | 0.70216250 | −0.042247 |
| 0 dB  | 0.87020931 | 0.79717876 | −0.073031 |
| 5 dB  | 0.95045877 | 0.86454370 | −0.085915 |
| 10 dB | 0.98603712 | 0.90064471 | −0.085392 |
| 15 dB | 0.99629734 | 0.91225602 | −0.084041 |

一致性（其他口径，同帧两路打分）：registered_proxy(493,050) Δpooled = −0.072207；
frontend_proxy(471,550, cap 18) Δpooled = −0.072393 —— 三个口径的 Q15−float 落差一致
（≈ −0.071…−0.072），结论对口径选择稳健。

## 4. Q15 分数来源与验证

- Q15 分数直接复用 `work\sat_perframe.csv` 的 `psi` 列（audit_host.exe——插桩 C 件，
  与 shipped 主机 C 逐位等价有在册证据 `audit_det_equivalence.json` 240/240）。
- **对齐修复**：audit 读 chunks 的顺序是文件名字典序（1,10,11,…,19,2,20,…,29,3,30,31,32,4,…,9），
  而非数字序；`02d_align_q15.py` 按字典序重排得到 `scores_q15.npy`（与 meta/file 序对齐）。
  另注：regen_frames 的 chunk/meta 记账在 flush 边界有一处 off-by-one（物理 chunk 1 含
  20,001 帧、chunk 32 含 8,579 帧），读帧统一按"文件序拼接"（总字节数 502,864,000 =
  628,580×800 校验通过），meta 行序即文件序。
- **镜像验证**：`q15replica.Detector()`（shipped 固件的 Python 逐行镜像）在 124 个抽样行
  （含全部 chunk 边界与随机行）与重排后的 sat psi **124/124 逐位一致**（`02d_align.json`）。

## 5. 落差归因（float64 黄金转写，`04c_golden.py`）

shipped 固件与论文 float 参考有三处算法差异：**Hann 窗**（float 参考无窗）、**512-FFT**
（float 参考 400-FFT）、以及**逐级 headroom（前向 FFT 每级 ÷2，净 1/512）+ 块指数
（MA×2⁴ / M2A×2⁶）的项权重失衡**：前向 headroom 只作用在 da 上而 ψ 第二项的 x 不经过
FFT，故 shipped ψ 的两项相对权重为 (2⁴/512)² : (2⁶/512) = **1 : 128**（论文 ψ 为 1:1）。
用 float64 精确转写固件算术（无 Q15 截断/饱和；`scores_golden.npy`）：
与镜像 corr = **0.999922**（全池），60 帧抽样 corr = 0.9995、MAE = 1.1 LSB —— 转写忠实。

| 分数 | pooled AUC | 说明 |
|---|---|---|
| float（论文 ψ，无窗 400-FFT，1:1） | 0.893720 | 锚点 |
| golden（固件算法，float64，无量化噪声） | 0.823895 | 算法差异代价 −0.0698 |
| q15（shipped） | 0.822709 | 再减 −0.0012 为纯 Q15 量化噪声 |

**结论：−0.071 的落差 ≈ 固件算法差异（窗 + 512-FFT + 1:128 项权重，−0.070），
Q15 定点算术本身几乎透明（−0.0012，corr 0.99992）。** 中间量：无窗→有窗+512（1:1 权重）
即把 AUC 打到 0.487（窗口抹掉帧级边缘瞬态），1:128 权重再把它拉回 0.824——
三个设计要素都显著，最终净效果是 −0.070。

## 6. 诚实结论（能否写进摘要？）

**不能写 "+0.0011 级定点保真"式摘要句。** E9 的 ΔAUC +0.0011 是 204 句 DEMAND 子集 +
`fixed_point.py` 宽通道仿真（无窗、宽累积）的结果；shipped 固件（ftq_detector.c 口径）在
完整 2,620 句 E4 基准上的真实读数：pooled 0.8227 vs float 0.8937，**ΔAUC = −0.071**
（per-SNR −0.042…−0.086）。若写摘要，如实句应为：

> "on the full 2,620-utterance E4 benchmark the shipped 16-bit path scores pooled
> AUC 0.823 versus 0.894 in floating point (Δ = −0.071); the gap is the firmware's
> windowed 512-FFT headroom weighting, not the 16-bit quantization (which costs
> ≈ 0.001 AUC against its own float transcription)."

## 7. 运行命令与耗时

```
00_inspect.py           池关系+锚点复算                        ~1 min
01_float_score.py       628,580 帧 float64 ψ(0.20) 分块打分    25.7 s
02/02b/02c/02d          镜像验证 + sat_perframe 字典序对齐      ~5 min（验证 124/124）
03_auc.py               pooled/per-SNR AUC × 3 口径 × 2 路径   18.8 s
04c_golden.py           float64 固件黄金转写（全池）           583 s
05_final_checks.py      等数单元回归验证                        ~1 min
```
命令：`$env:OMP_NUM_THREADS='1'; …; & 'D:\新建文件夹 (3)\python.exe' <script>`

## 8. 产物

- `scores_float.npy`（628,580 float64 ψ；sha256 2aa8f3ec…）
- `scores_q15.npy`（628,580 shipped Q15 ψ，int；sha256 f932cc52…）
- `scores_golden.npy`（float64 固件转写）
- `scores_float_q15_part{1..5}of5.csv`（row, utt_id, snr_db, noise_cat, label,
  score_float, score_q15, pool_replay, pool_registered_proxy, pool_frontend_proxy, cell_rank）
- `auc_summary.json`、`04c_golden.json`、`05_final_checks.json`、本 REPORT
