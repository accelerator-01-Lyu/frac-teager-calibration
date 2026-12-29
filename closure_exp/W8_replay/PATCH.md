# W8 PATCH — 可粘贴英文替换句与 SM 表行（REWORK）

> 每条数字后标 `%% evidence: <results.json#key>`。只动文本，不改 tex 源文件。
> 固定口径：nominal β=1%，δ=0.05；帧协议 16 kHz / 400 / 160，edge_frac 0.20。

## A. R2.4 — replay 三档 FAR 与 DKW 自洽

### A1. DKW 口径关系式（替换 `sec7_envelope.tex:52-61` / `response_letter.tex:110` 中把 73,778 与 "0.01 半宽" 直接挂钩的句子）

At nominal FAR $\beta=1\%$ and confidence $1-\delta_{\mathrm c}=0.95$ ($\delta_{\mathrm c}=0.05$), the
two-sided DKW half-width at recorded dev sample $n$ is
$\varepsilon(n)=\sqrt{\ln(2/\delta_{\mathrm c})/(2n)}+1/n$.
Inverting the tight bound gives
$n=\lceil\ln(2/\delta_{\mathrm c})/(2\varepsilon^2)\rceil=73{,}778$ for $\varepsilon=0.005$;
the corollary $n\ge\max\{2\ln(2/\delta_{\mathrm c})/\varepsilon^2,\,2/\varepsilon\}$
gives the same ceiling $73{,}778$ for $\varepsilon=0.01$. The two expressions share the
ceiling 73,778 but refer to different radii: the tight DKW radius at $n=73{,}778$ is
$0.00501$, not $0.01$. The 73,778 figure is the design sample size on the development
sample, not a realized held-out evaluation count.
%% evidence: results.json#r24_persisted_replay.dkw

### A2. 三档读数 = 30 帧 1% 分位的分辨率地板（原"系统性漂移"定性作废，2026-12-28 重定性）

On the persisted $\alpha=0.20$ E3-D replay (340 cells, 30 null frames/cell,
$n_{\mathrm h0}=10{,}200$ per arm), the realized FAR at the 1% target is
2.82% for the transferred arm, 3.55% after noise-only recalibration, and
2.79% for the same-family arm. All three sit on the resolution floor of a 1% quantile
taken from 30 null frames: the inverse-ECDF rule returns the maximum, whose expected CDF
position is $30/31=0.9677$, so the threshold is short by 2.23 percentage points of CDF and
the floor is $1/31=3.23\%$; the interpolated rule sits between the 29th and 30th order
statistics and does not fall below it. The same-family arm transfers nothing and still
reads 2.79%, so the shortfall is not a transfer effect.
Two calibration variants resolve the tail on 54,400 held-out null frames never used for
calibration: a pooled 1% quantile over the 340 cells' calibration frames with a per-cell
median offset returns 0.83% ($\alpha=0.20$) and 0.80% ($\alpha=0.45$); a per-cell quantile
on 320 frames returns 1.30% and 1.28%. A controlled replay on the same frames reproduces
both persisted arms from an independent draw (3.5533% vs 3.5490% empirical-quantile arm;
3.0294% vs 2.8235% Gaussian-refit arm).
The recal-minus-transfer gap is mechanical: $-0.402$ and $+0.323$ pp around the 3.23% floor
sum to the observed $+0.725$ pp, and recalibration's per-cell bias/scale re-estimation gives
it 7.80x the threshold scatter of the transferred arm ($\tau_{1\%}$ s.d. 7.56 vs 0.97), which
convexity converts into extra alarms. No claim that recalibration improves FAR survives; it
holds only where the dev pool is large (E3-T 28,800, E4 246,525 frames).
Tolerance is now quoted as a cell-cluster bootstrap interval over 340 cells:
[2.38, 3.28]%, [3.03, 4.06]%, [1.84, 3.82]%, half-widths 1.40-3.10x the i.i.d. binomial width.
The DKW radius 0.01355 is a uniform CDF band under i.i.d. frames, not a pointwise tolerance,
so it is demoted to a design reference and is no longer used to certify a deviation.
%% evidence: results.json#r24_persisted_replay +
%% 15_Closure_Exp/W10_resolution/{results.json,w10c_w11.json,REPORT.md} +
%% audit/verify_1228/GATES_W10_resolution.md

### A3. 补充重放隔离声明（不得并入 E3-D 表）

A separate 20,000-frame three-arm replay was run on the shared 14-class noise inventory as an
independent supplementary check; it is reported apart from the 17-environment E3-D table.
Its setting differs from E3-D: disjoint 7/7 class halves rather than 17 DEMAND environments,
$n_{\mathrm h0}=20{,}000$, $\alpha=0.45$, and an empirical-quantile same-family rule; the
frame protocol and $\Psi_\alpha$ statistic follow the shared E3 harness.
%% evidence: results.json#supplementary_replay.setting / differences_vs_e3d

### A4. 补充重放读数与 E3-D 差异的解释（数字支撑）

The supplementary transferred arm reads 6.81% [6.46, 7.16] versus the E3-D 2.82%
[2.52, 3.16]; the Wilson intervals are disjoint. The gap is attributed to protocol, not
implementation: the disjoint 7/7 class halves impose a broader cross-pool shift than the 17
DEMAND environments, the operating order is 0.45 rather than 0.20, and the target null mixes
babble/neighbor/typing/vacuum/traffic/road/squeaky classes. The statistic and frame path are
the shared E3 implementation.
%% evidence: results.json#supplementary_replay.persisted_e3d_comparison

## B. R8.12 — 帧数账

### B1. E3-T 四层账与唯一口径（替换 `SM:250-255` / `sec6:250-252` 的 28,800）

The E3-T three arms share one held-out null pool: 1,080 cells $\times$ 30 null frames/cell =
32,400 null frames per arm, split as 10,800 diagonal, 10,800 broadband off-diagonal,
5,400 broadband-to-two-band, and 5,400 two-band-to-broadband. The earlier 28,800 figure was
the 960-cell / three-SNR ($-5$, 0, 10 dB) cut; the persisted four-bucket run is 32,400.
%% evidence: results.json#r812_frame_account.e3t_persisted / caliber_28800_vs_32400

### B2. 73,778 与臂帧数的区分（替换 `sec6:520-527` 相关句）

The 73,778 figure is the DKW corollary design requirement on the development sample, not a
realized evaluation-pool count. The realized pools are 32,400 per E3-T arm, 10,200 per E3-D
replay arm, and 246,525 pooled E4 null frames. The design count solves
$n_{\mathrm{design}}=\lceil\ln(2/\delta_{\mathrm c})/(2\varepsilon^2)\rceil$ on the dev
sample, whereas arm counts are $n_{\mathrm{arm}}=\mathrm{cells}\times$frames/cell on held-out
data; arm counts do not enter the design inversion, so $\Sigma_{\mathrm{arm}}$ is not expected
to equal 73,778. The deployed E3 dev pool holds 30 null frames per grid (E4: 120 segments),
far below the design requirement, so the reported FAR values are empirical observations with
Wilson intervals, not satisfied coverage guarantees.
%% evidence: results.json#r812_frame_account.design_bound

### B3. SM 协议表要补的行

四层 Pd 表（每臂，n_h0 与 Pd@1%/5%，取自 persisted 聚合）：

```latex
\begin{tabular}{lcccc}
\toprule
Layer & $n_{\mathrm{h0}}$ & Pd@1\% & Pd@5\% & note \\
\midrule
Diagonal & 10{,}800 & 0.855--0.857 & 0.891--0.892 & train=test \\
Broadband off-diag & 10{,}800 & 0.873--0.877 & 0.910--0.912 & broadband pairs \\
Two-band target & 5{,}400 & 0.784--0.812 & 0.831--0.847 & broadband$\to$two-band \\
Two-band source & 5{,}400 & 0.330--0.876 & 0.375--0.912 & two-band$\to$broadband \\
\bottomrule
\end{tabular}
```
%% evidence: results.json#r812_frame_account.e3t_persisted.layers

DKW 设计量 vs 已实现池（δc=0.05，β=1%）：

```latex
\begin{tabular}{lcc}
\toprule
Pool & Null frames & 95\% DKW radius \\
\midrule
DKW design requirement (corollary, ε=0.01) & 73{,}778 & 0.00501 \\
E3-T per arm (persisted, 4 SNR buckets) & 32{,}400 & 0.00758 \\
E3-T per arm (3-SNR cut, legacy) & 28{,}800 & 0.00804 \\
E3-D replay per arm ($\alpha=0.20$) & 10{,}200 & 0.01355 \\
E4 pooled & 246{,}525 & 0.00274 \\
\bottomrule
\end{tabular}
```
%% evidence: results.json#r812_frame_account + r24_persisted_replay.dkw.radius_at_n*

### B4. 需就地修正的旧值

- `SM/sm_sc_protocol.tex:250-255`：$n_{\mathrm{null}}=28{,}800$ 改为 32,400（四层口径见 B1）。
- `sec6_experiments.tex:503-513` Pd 表：补 `two_band_source` 行（two_band→broadband，5,400/臂）；旧表三行分项和 27,000 缺的 5,400 即此层。
