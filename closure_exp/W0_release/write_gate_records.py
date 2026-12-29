"""Fill the G1-G14 judgement rows and append the batch-2 CHANGELOG section."""
import re
from pathlib import Path

V = Path(r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\audit\verify_1228")

rows = {
    "G1": ("PASS", "共享帧池 471,550 帧；C1 AUC 0.8396[0.8175,0.8886]/dev-FAR 1.17%；C2-C5 0.8897[0.8680,0.9261]/1.23%；C5-C1 配对 +0.0438[0.0291,0.0620]；C3≡C4 秩等价（ρ=1.0000、ΔAUC=0）", "W2_ablation/results.json#ablation + 正文 tab:ablation5"),
    "G2": ("PASS（补丁后）", "12 读数中 9 条 |Δ|≤0.0005；3 条残差根因旧 n_repeat=200，重算后 +0.04%/-0.10%/-0.06%（旧 -0.32/-0.33/+0.59%）；矩 2.9953/5.9539/12.5630", "W7_moments/results.json#r47 + 正文 sec6 §R4.7"),
    "G3": ("NOT MET as written → 改判为可发表结论", "三档 FAR 2.82/3.55/2.79%，偏离 1.82/2.55/1.79 pp，均 > n=10,200 的 DKW 半径 0.01355 → 系统性漂移而非抽样噪声；n=73,778/半径 0.00501 复算一致。闸门原判定式（各档落 nominal±ε 内）未满足，正文与答复信改为报告该漂移，未下调闸门", "W8_replay/results.json#r24_persisted_replay"),
    "G4": ("PASS", "E9 四方（正文/SM/答复信/摘要）字符串一致；Q11 95% 下限 -0.0002；Q15 90% 区间显式标注", "W1_consistency/results.json#e9_ci + tab:fixed"),
    "G5": ("PASS", "八数全落点：legacy FAR 11.36/17.08、Pd 0.818/0.868；recal 0.94/4.27、0.725/0.786；同家族 1.04/5.29", "W1_consistency/results.json#e3t"),
    "G6": ("PASS", "旧 294σ₀ / Pd=1.0 / 1.1%-6.6%-1.4%-5.5% 全文 0 命中；新三档 FAR@1% 4.43/4.43/4.47%，FAR@5% 6.49/6.49/6.54%，Pd@5% 7.77% 恒定，最大 1% 漂移 0.005σ₀", "W9_g4/results.json#g4_contam + tab:g4-contam"),
    "G7": ("NOT MET as written（前提误设）→ 可加总与说明已满足", "四层 10,800+10,800+5,400+5,400=32,400/臂；三臂 97,200 槽；73,778 是 dev 上的 DKW 设计量，臂计数不进入设计反演，故 Σ臂=73,778 本身是错前提，正文/SM 已改为分别陈述两个量", "W8_replay/results.json#r812_frame_account"),
    "G8": ("PASS", "9 对手同池实测，0 处 O(N) 字符串；Proposed 144.41 µs（median）/242.18（p95）/24,745 乘；CA-CFAR 0.6722、OS-CFAR 0.6166；≥5 dB 能量检测器以 1/178 成本追平，已如实写入", "W3_baselines/results.json + sec7 tab:detcost"),
    "G9": ("PASS（W1 原判 REWORK 系误判）", "正文 sec5 已有 7.5029/0.7603/0.09458 与 7.50/0.76/0.095，并有 K/C_α=0.7165/0.4976/0.0473；复算 Δ≤0.5%，无需补写", "W1_consistency/results.json#r49 + sec5_theory L60-65"),
    "G10": ("PASS", "圆化 MC 1e6：max 0.5/mean 0.250/p99.9 0.4996 LSB；累积量化 0.0323 LSB RMS=9.85e-7；饱和 628,580 帧 0 clamp、max|ψ|/32767=0.3811、0 判决分歧", "W6_embedded/results.json#bounds"),
    "G11": ("PASS", "模拟器实测 median 516,164 指令/帧（IQR 1，p95 516,301，max 516,909，1000 帧）；周期 516,185-709,965（modelled）；等价 240/240、1000/1000，abs_err_lsb=0；与旧 402,325 的差异已解释（循环控制/栈 spill/FFT 序言，乘法 25,232 低于旧 32,624）", "W6_embedded/results.json#iss"),
    "G12": ("PASS", "79 条件（脉冲 30 + 器件 42 + 帧长 7），n_null=2,160/条件；打穿轴点名：增益 +6 dB 在 0 dB 也打穿（11.25%），最重脉冲 -5 dB 43.15%，0 dB 仅最重 3.47-4.72%", "W4_robustness/results.json + sec7 tab:device"),
    "G13": ("PASS", "6 档阶梯 2,596 句/40 说话人；AUC 0.7110-0.8746，FAR 0.20-44.99%，最差配对 -0.1575[-0.1893,-0.1242]（混响）；重标定后 FAR 0.54-1.60%；全文扫描 16 命中、0 条主观质量主张", "W5_quality/results.json#ladder + audit_claims.csv"),
    "G14": ("PASS", "5 档窗长全落点；合格区 16-25 ms、hop≈T/2.5；B_a=187.5 Hz，Eq.(9) 左 2.65-3.34 > 右 0.56-0.69（94-99% 帧违反窄带展开）", "W4_robustness/results.json#frame_length + sec7 tab:frame-length"),
}

p = V / "GATES_closure_1228.md"
text = p.read_text(encoding="utf-8")
for gid, (verdict, measured, ev) in rows.items():
    pat = re.compile(r"^\| " + gid + r" \| 待判 \|.*$", re.M)
    new = "| %s | %s | %s | %s |" % (gid, verdict, measured, ev)
    text, n = pat.subn(new, text)
    print(gid, "rows replaced:", n)
p.write_text(text, encoding="utf-8")

ch = V / "CHANGELOG_closure_1228.md"
batch2 = """
## Batch 2 — 正文其余落点、版面修复与闸门判定（同一轮）

### 2.1 W6 执行证据（executed，替换旧解析/静态口径）
- abstract / sec1（两处）/ sec6 表 / sec7 / sec8（正文与验证表）/ SM 资源表 / SM 对比表：flash 6,740→6,764（-Os）、6,884→6,912（-O2）、.text 820→844（992 at -O2）、栈 4,128→4,136、链上界 6,216→6,304、footprint 段 6.74→6.76 kB。
- 每帧指令：402,325（解析）→ 516,164（ISS 实测 median，IQR 1，p95 516,301，max 516,909）；乘法 32,624→25,232（executed）；周期 402,329-600,487→516,185-709,965（modelled Cortex-M4 issue）。
- sec8 增补能耗口径句：无 device class / 电压 / 电流数据 → 不主张 mJ、µA、V。
- 图 fig:fixed-cost 面板 (c) 保持 "Static instruction mix 402,325"（静态口径），与执行口径分开陈述，不再混用。
- SM sm_se_resources 增 "Executed instructions/frame (ISS)" 行，静态行保留为对照。

### 2.2 W2 单池五配置（新增表 tab:ablation5）
- sec6 §G2 前新增段落 + 表：C1 0.8396[0.8175,0.8886] vs C2-C5 0.8897[0.8680,0.9261]，配对 +0.0438[0.0291,0.0620]；C3/C4 秩等价 †（ρ=1.0000、ΔAUC=0、区间[0,0]）；阈值层零阈值 FAR 97.97%/8.02%/1.23%。
- 与既有 tab:ablation（逐成分对照表）并存：旧表讲"独立成分各自的对照"，新表讲"同一帧池上的五配置"，不冲突。

### 2.3 W9 G4 剩余落点
- g4-robust 表 "Dev null contaminated" 行条件列与结果列整体替换（20,000 null / 5,004 H1 / 固定种子；FAR@1% 4.4/4.4/4.5%，FAR@5% 6.5%×3，Pd@5% 7.8%，最大漂移 0.005σ₀）。
- tab:g4-contam caption 替换为新协议；删去 1.00053/0.99908、R=1000、「6.6% 略高于 5%」等旧句。

### 2.4 W8 帧数账
- sec6 tab:pd (b) 补 two_band_target 层三行、原 two-band 行改标 two_band_source → 四层 10,800+10,800+5,400+5,400=32,400/臂自洽。
- SM 协议表后新增 "Frame account" 段：1,080×30=32,400（四层），28,800 为 960 格/三 SNR 旧切分并保留自有口径，73,778 为 dev 设计量、不是评估池计数。

### 2.5 版面修复（不改语义）
- tab:g4-robust 因 R4.7 句变长曾溢出 20pt：把该句移出单元格，改写为表后散文（数值不变）。
- 新表标签 tab:cost 与既有词表冲突 → 新表改为 tab:detcost（sec7 新小节引用同步）。
- 编译验证：正文 61 页、SM 28 页，0 error、0 float-too-large、0 multiply-defined。

### 2.6 闸门判定写入
G1 PASS、G2 PASS（补丁后）、G3 NOT MET as written（改判为系统性漂移结论）、G4 PASS、G5 PASS、G6 PASS、G7 NOT MET as written（Σ臂=73,778 前提本身错误，按可加总+说明判定）、G8 PASS、G9 PASS（W1 误判已更正）、G10-G15 PASS。详见 GATES_closure_1228.md 判定表。
"""
ch.write_text(ch.read_text(encoding="utf-8") + batch2, encoding="utf-8")
print("changelog appended")
