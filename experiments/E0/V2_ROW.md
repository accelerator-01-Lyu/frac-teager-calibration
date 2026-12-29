# E0 V2_ROW — 根因台账回填行（供 NEGATIVE_ROOT_CAUSE.md 回填；本代理不改根目录文件）

> 纪律：根目录 `NEGATIVE_ROOT_CAUSE.md` 不在本代理写入范围（并发写冲突规避）；
> 本行台账文本在此落盘，由 Organizer 统一回填。v1 原判定与原数字原样保留。

## 台账行（markdown 表行）

| 实验 | 原判定与原数字 | 根因（机制层） | 证据（run 目录 + 文件 + 数字） | 理论升级 | 重跑计划（run_v2 命名） | 正文处置 | 最终判定 |
|---|---|---|---|---|---|---|---|
| **E0** 帧级门禁 `experiments/E0/run_20261121_035618/` | 帧级门禁 **FAIL 0/8**；帧级 α_pred−α_emp 差 **0.05–0.39**；增益 ≥0.02 仅 **2/8**；瞬时纯音 3/4 ≤0.05（white 0.020 / butter 0.030 / pink 0.030；two_band 0.010 但 varRel **0.117** 未过）；varRel white 0.052 / butter 0.086 / pink 0.027 过、two_band 0.117 不过；实测 N_eff（white，N≈1024）α=0.10 ≈**173**，α=1.00 ≈**25.5**；shuffle 0.5002；MWU 差 0.00；160/160 seed 落 AUC 天花板 | ① 帧聚合/重叠依赖未进入方差工作式：§2.6 是瞬时二次型零方差，未含帧间相关与有限帧 N_eff 膨胀；高 α 相关长度变长 → N_eff 下降、κ_var 上升 → 帧级方差形状上移、挠度/AUC 峰值相对瞬时理论左移。② 0 dB 实现落 AUC≈1.0 天花板，阶间差被压缩到不可测。③ AM-FM 时变载频超出恒定载频 FOC（Prop. 1/2）适用域。④ two_band 窄带矩在短 FFT bin 上标定偏差（11.7%）。⑤ 七步审计未发现基线泄漏/口径错误/seed 异常，排除实现 bug 作为主因 | `E0/run_20261121_035618/REPORT.md` §2/§4/§5；`NEGATIVE_AFTER_AUDIT.md` §1–§7；`results.csv`（25368 行）；`per_seed.csv`（160 行） | **P1**（N_eff/κ_var 帧聚合修正，主）；**P2**（变 CV 检测最优阶）；**P3** 部分（天花板/秩口径） | `experiments/E0/run_v2_20261121_120221/`；`n_eff(α, N_inner=614, win=400, hop=160, psd_fn)` → `null_variance(α, N_eff, B, cv_inst)` → `alpha_d_cv_corrected(deflection)`；旧 run 原样保留 | **D1：删 claim；附录一行**（帧级检测增益成立/门禁通过不进正文）；C7 瞬时/解析口径进正文，限瞬时纯音 | **negative-after-audit (v2)：新判据仍 0/8 FAIL**，D1 维持删除 |

## 同一行纯文本（回填粘贴用）

- **实验**: E0 帧级门禁，v1 `experiments/E0/run_20261121_035618/`；v2 `experiments/E0/run_v2_20261121_120221/`。
- **原判定**: 帧级门禁 FAIL 0/8（旧判据：err ≤0.05、gain ≥0.02、varRel ≤10%）。
- **原数字**: 帧级 α_pred−α_emp 差 0.05–0.39；峰值增益仅 2/8 格 ≥0.02；瞬时纯音 3/4 ≤0.05（white 0.020 / butter 0.030 / pink 0.030；two_band 0.010 但 varRel 0.117 未过）；varRel white 0.052 / butter 0.086 / pink 0.027 过、two_band 0.117 不过；实测 N_eff white α=0.10 ≈173、α=1.00 ≈25.5；shuffle 0.5002；MWU 独立复算差 0.00。
- **根因（机制层）**: ①帧聚合/重叠依赖未进方差工作式，高 α N_eff 下降、κ_var 上升，帧级峰值左移；②0 dB AUC≈1.0 天花板压缩阶间增益；③AM-FM 时变载频超出恒定载频 FOC；④two_band 窄带矩 bin 标定偏差；⑤审计排除代码/数据/种子/baseline/指标/功效作为负结果来源。
- **改动类型**: 理论升级（RERUN_PROTOCOL_v2 §2.3 第三类），P1 N_eff/κ_var + P2 变 CV 选阶 + P3 修正 H0 方差；种子/划分/网格/帧/FFT/指标/baseline/阈值全部冻结；经验 AUC/D/gain 曲线冻结自旧 run，test-null 帧均值方差同种子补跑。
- **v2 数字**: 旧判据复算 0/8（与 v1 一致）；新判据 **0/8**。err_v2：white tone 0.080、white amfm 0.040、butter tone 0.040、butter amfm 0.010、pink tone 0.150、pink amfm 0.320、two_band tone 0.030、two_band amfm 0.410。varRel_v2：white 0.658、butter 30.490（中位 0.701）、pink 0.713、two_band 0.750。gain 0.0001–0.0208，仅 butter tone 点估 0.0208（CI [0.0178, 0.0238] 跨 0.02）。经验 N_eff：white 189.2/24.8、butter 198.0/229.8、pink 53.8/22.7、two_band 30.8/16.5；工作式 N_eff 511/83 量级，方向对、尺度偏大约 3 倍。独立 MWU 差 0.00e+00；shuffle 0.5002。
- **判定变化**: v1 FAIL 0/8 → v2 新判据仍 FAIL 0/8（negative-after-audit v2）；err 定位 4/8 改善至 ≤0.05，但方差标定 0/8、增益 1/8 跨线，整体不过。
- **是否进主 claim**: 否。D1 帧级 claim 维持删除，仅附录一行；C7 瞬时/解析口径保留正文（限瞬时纯音）；E4/E5/E8 维持 exploratory/blocked 降级。
- **旧结果位置**: `experiments/E0/run_20261121_035618/`（REPORT.md §2–§8、NEGATIVE_AFTER_AUDIT.md、per_seed.csv、results.csv/json、manifest.json）；旧数字未被改写。v2 产物：`experiments/E0/run_v2_20261121_120221/`（results.csv/json、per_seed_v2.csv、manifest.json）。
