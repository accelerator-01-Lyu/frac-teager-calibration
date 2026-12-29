# W11 — 固件算法修复：400 点混合基 16×25 定点检测器（2026-12-29）

让 cross-compiled 固件计算与论文检测器**相同的统计量**：
`common/smfteo_core.psi_alpha(fr, 0.20, dt=1/16000, edge_frac=0.20)` ——
无窗 400 点循环 DFT、(iω)^α/(iω)^2α 400-bin 乘法器、内部样本 80:320 均值。

## 1. 旧固件的缺陷（阶段 A 查证，数值实验裁决）

- **逆 FFT twiddle 取反 bug（主因）**：`tw=(-tw)&255` 在 256 项半波表上翻转 COS，
  逆变换不是前向的伴随（δ→F→F⁻¹ round-trip 完全失败）。旧 ψ 的 x·d2a 项实际变号，
  固件近似算 mean(Da²+x·D2a)。旧 REPORT §5 的"1:128 项权重"归因**废弃**（错）。
- 次要：Hann 窗（参考无窗）、512 补零网格（参考 400 点）、Q15 逐级 headroom 截断、
  >>15 后 <<exp 的截断放大。
- 全池代价实测（628,580 帧）：Hann+512 平衡形态单独 AUC=0.4865；逆 twiddle 缺陷拉到
  0.8239（float64 忠实转写）；Q15 量化再 −0.0012 → 0.8227（vs float 0.8937）。

## 2. 新算法（v9，scripts/q15replica_v7.py ≡ c_impl/ftq_detector.c 逐位一致）

- **混合基 16×25**：n=n2·16+n1（自然序）、k=k1·25+k2（自然 bin 序）。
  前向 = 16×25 点 radix-5（跨步 16）→ 级间 W400^{−n1·k2} → 25×16 点 radix-4
  （跨步 25 散射）；逆变换 = 共轭镜像（未缩放 ×400）。
- **宽域 int32**：前向/逆变换全程 int32（64 位乘积 smull），无逐级 headroom、无饱和；
  前向仅末端一次归一化到 2^30 谱尺度（(v·83886+512)>>10）。
- **乘法器表**：m/2^exp 峰归一 Q15 尾数（α=0.2: exp 4；2α=0.4: exp 6），
  frac 合并移位 `prod >> (30−exp)` 恢复量级 → da = 32768·D^αx（两路径同尺度，天然 1:1）。
- **ψ**：int64 累加 Σ(da²−x·d2a)，score = round(ψ_float·2048)
  （s1=(acc+2^18)>>19；score=(s1±7)/15；K=2 输入 headroom 的 1/16 折入尺度）。
- 输出：Q15 ψ 槽 + B_hat/τ 槽（部署常量按 ψ·2048 尺度推导）。

## 3. 验证链（全部 executed）

| 环节 | 结果 |
|---|---|
| V0 float64 结构黄金 vs core.psi_alpha（240 帧） | max|Δ|=4.2e-15 ✓（门限 1e-6） |
| V1 Q15 镜像 vs float64 转写 | corr=1.0、0 LSB（转写忠实） |
| V1 Q15 镜像 vs float（噪声筛查线 1e-3） | Δψ std/ψ std = 1.05e-3(124)/1.11e-3(240)，corr 0.9999998 |
| host C（MinGW 4.7.0）vs 镜像 240 冻结帧 | **240/240 bit-exact** |
| Unicorn ELF vs 镜像 1000 帧 | 见 RESULTS.md |
| 饱和审计 628,580 帧 | **0 溢出、0 输出饱和**（\|\ψ\|max=27,217，余量 1.20×） |
| 全池 AUC 628,580 | **ΔAUC = −6.0e-5**（目标 ≤0.001；旧固件 −0.071） |

## 4. 目录

- `scripts/`：gen_tables_v7.py（表生成）、v0_golden_float.py（结构黄金）、
  q15replica_v7.py（Q15 镜像+float64 转写）、v1_q15_validate.py（GO/NO-GO）、
  b2_*.py（B2 测量链）
- `tables_draft/`：400-bin 表 + meta（exp、顺序、sha256）
- `c_impl/`：ftq_detector.c / ftq_tables.c / ftq_fixed.h / fw.ld /
  audit_det.c / audit_main.c（自含副本；B2 落地到 W6 firmware/ 前不动 W6）
- `validation/`、`work/`：全部实测证据（JSON/CSV/ELF/足迹）

## 5. 关键尺度（B2 落地 W6 时保持）

- 输出 score = round(ψ_float·2048)（ψ_float 为 K=2 池上 core.psi_alpha 的帧统计）。
- B_hat/τ 校准槽按同一 ×2048 尺度：B_q15 = round(B_float·2048)。
- 表按自然 bin 序（k1·25+k2 ≡ 自然序），FTQ_W400 索引 i = n1+16·k2，
  前向乘 T[i]、逆向乘 conj(T[i])。
