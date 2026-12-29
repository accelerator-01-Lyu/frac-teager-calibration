# PATCH · W3 成本表与 CFAR 对照（正文 / SM / 答复信落点）

> 本文件只给**可直接替换**的 LaTeX 行与散文落点；未改动 `submission\source.zip`、
> `submission\*.pdf`、`SM\build_sm3.ps1`。所有数字来自 `results.json` / `results.csv` /
> `cost.json` / `offline.json`，可由 `run_w3.py` → `bench_cost.py` → `bench_offline.py`
> → `assemble.py` 一条链路重跑复现。
>
> 口径：乘/加为 N=400 帧内元素级整数计数；FFT 蝶形复乘按 (N/2)log₂N、复乘折合 4 实乘；
> 耗时 N=24,000 帧，µs 中位 / p95；内存 tracemalloc 峰值增量 kB；表存储为实测 Q15 常量表字节。

## 1. 替换 SM 表 S7（成本与检测对照，pooled）

旧表（`audit\rev\rev_r51_cost_table_detector.csv`）中 "O(N)" 量级符号与 "not
implemented" 行整体替换为下列实测行。表注须写明在线 / 离线成本分列。

```latex
\begin{table}[htbp]
\centering
\scriptsize
\setlength{\tabcolsep}{3pt}
\caption{Like-for-like baseline comparison on the frozen E4 test frame pool
(2,620 utterances, 471,550 frames; pooled 235,775 per arm). Per-frame multiplies
are instrumented element-level integer counts over the 400-sample frame; timing
is the host median / p95 over 24,000 frames, tracemalloc peak increment in kB,
and table storage is measured Q15 constant bytes. The proposed method's
one-time deployment cost (PSD moment estimate and 151-point $\alpha$ sweep) is
listed separately in Table~\ref{tab:S7-offline} and is not amortized per frame.}
\label{tab:S7}
\begin{tabular}{@{}lrrrrrrrrr@{}}
\toprule
Detector & Mults/frame & Add/frame & FFT calls & $\mu$s/frame (med) & $\mu$s/frame (p95) & Peak mem. (kB) & Table (B) & AUC & FAR@1\% [95\% CI] & Pd@1\% \\
\midrule
Energy                              &   400 &  400 & 0 &   0.81 &   0.91 &  266.24 &    0 & 0.8757 & 0.0031 [0.0028, 0.0033] & 0.0418 \\
Classical TEO, $\alpha=1$           &24,745 &  800 & 3 &  25.46 &  56.67 &1,818.82 &    0 & 0.8351 & 0.0060 [0.0057, 0.0063] & 0.0182 \\
GH matched filter, 220\,Hz          & 1,606 &  800 & 0 &   2.10 &   3.59 &   13.85 &1,608 & 0.8325 & 0.0014 [0.0013, 0.0016] & 0.1289 \\
GH matched filter, 500\,Hz          & 1,606 &  800 & 0 &   2.18 &   4.98 &   13.18 &1,608 & 0.8490 & 0.0043 [0.0040, 0.0046] & 0.1134 \\
GH matched filter, 1000\,Hz          & 1,606 &  800 & 0 &   2.01 &   5.79 &   13.18 &1,608 & 0.7741 & 0.0074 [0.0071, 0.0078] & 0.0481 \\
CA-CFAR ($L{=}8, G{=}2, R{=}12$)    &     1 &   11 & 0 &   4.52 &   6.30 &  266.89 &    0 & 0.6722 & 0.0136 [0.0132, 0.0141] & 0.0130 \\
OS-CFAR ($L{=}8, G{=}2, r{=}9$)     &     1 &   66 & 0 &   8.76 &  16.91 &  265.61 &    0 & 0.6166 & 0.0174 [0.0169, 0.0180] & 0.0135 \\
High-band energy ($>$3\,kHz)        & 7,117 &  201 & 1 &   5.10 &  14.51 &  302.74 &    0 & 0.4788 & 0.0169 [0.0164, 0.0175] & 0.0200 \\
\textbf{Proposed $d^{*}$, $\alpha{=}0.45$} &24,745 & 800 & 3 & 144.41 & 242.18 &1,821.57 &3,228 & 0.8878 & 0.0152 [0.0147, 0.0157] & 0.0255 \\
\bottomrule
\end{tabular}
\end{table}
```

> 交叉引用：Proposed / TEO 行的 24,745 是宿主浮点通路元素级实乘计数（FFT 实乘折算 +
> 两次乘子集 + 瞬时项）；E9 固定点解析口径的 Proposed 代数乘法总数为 **10,915**（SM
> `S:tab-resources`），两者口径不同、不可互换。正文若沿用 10,915 表述，须在表注同时
> 给出宿主实测 µs 与上表整数乘计数。

## 2. 离线 / 分阶段部署成本表（一次性，不摊入在线帧）

```latex
\begin{table}[htbp]
\centering
\scriptsize
\caption{One-time deployment cost of the proposed method, measured on the dev
split. The 151-point $\alpha$ grid search and the Welch PSD moment estimate run
once at deployment; the online path runs a single fixed $\alpha$.}
\label{tab:S7-offline}
\begin{tabular}{@{}lrrr@{}}
\toprule
Stage & Content & Wall time & Sweep multiplies \\
\midrule
O1 & Welch PSD + moments $M(q)$ (510 dev-null frames, 129 bands) & 17.32\,ms & --- \\
O2 & 151-point $\alpha$ grid sweep (median 38.26\,ms/pt, p95 46.93\,ms/pt) & 5.801\,s & 3,736,495 \\
Online & Per-frame $d^{*}$ path & see Table~\ref{tab:S7} & 24,745 \\
\bottomrule
\end{tabular}
\end{table}
```

## 3. 散文落点（正文 / SM）

**R5.1（成本与存储对照）**，建议替换旧答复句：
> "All baselines were re-run on the frozen E4 test frame pool under the same harness,
> with instrumented integer multiply/add/FFT counters, 24,000-frame host timing,
> tracemalloc peak memory and measured Q15 table storage (Table~\ref{tab:S7}). The
> proposed method's one-time PSD moment estimate and 151-point $\alpha$ sweep are
> reported separately as deployment cost (Table~\ref{tab:S7-offline}) and are not
> amortized over the online per-frame path."

**R4.11 / R8.1（CFAR 与统计检测对照）**，建议补入：
> "CA- and OS-CFAR were implemented as ordered temporal-window detectors (reference
> half-window 8 frames, guard 2 frames; OS rank $r{=}9$), calibrated on dev null and
> evaluated on the same test pool (Table~\ref{tab:S7}). Their pooled AUC is 0.6722 and
> 0.6166, respectively; the proposed method ranks above both across all SNR levels."

**优势边界（不得主张过宽）**，正文须如实写明：
> "The proposed method's advantage over the broadband energy detector concentrates at
> low SNR ($-5$, 0\,dB) and in pooled ranking; at $\ge 5$\,dB the energy detector
> matches or exceeds its AUC at a far lower per-frame cost (0.81\,$\mu$s, 400 multiplies,
> no lookup table). No claim of universal SNR dominance is made."

## 4. 答复信对应修改

- R5.1（`response_letter.tex` 旧 L241）：删除 "transcribed from the original papers;
  no like-for-like runtime or storage re-measurement"，改为 §3 的 R5.1 句，引用新表 S7。
- R4.11（旧 L215）、R8.1（旧 L279）：补上 §3 的 CFAR 句与表 S7 落点；旧文所引 C7 中
  本不存在的 CFAR 对照，由本包实测行取代。
- 表 S7 同步：正文新表与 SM `S:tab-resources` / `S:tab-e9` 并存，嵌入式解析计数与
  宿主实测计数分别标注。

## 5. 复现命令

```powershell
$env:OMP_NUM_THREADS="1"
& "D:\新建文件夹 (3)\python.exe" run_w3.py --out scores.npz
& "D:\新建文件夹 (3)\python.exe" bench_cost.py
& "D:\新建文件夹 (3)\python.exe" bench_offline.py
& "D:\新建文件夹 (3)\python.exe" assemble.py
```
