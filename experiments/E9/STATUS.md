# E9 STATUS — 定点 / 嵌入式实现验证

_更新时间：2026-11-21 13:15（本地）_

## 状态
- 模式：效率 / 实现线（同 E7，不受 E0 帧级门禁降级约束；检测 AUC 沿用 exploratory 口径）。
- 阶段：**done (full)**。合成 100/100 格（4 噪声 × 5 SNR × 5 seeds）；真实 204/204 句（17 环境 × 3 SNR × 4 句，39 说话人）；资源测量（RTF / 内存 / 乘法数 / ROM / RAM / ARM 估算）完成；无 `not-run` 格。
- 预注册裁决：**PASS**（见 `run_20261121_130744/verdict.json`）。

## 关键结果（primary: fixed Q15 vs float64 黄金）
- 合成池化：float AUC 1.0000 / EER 0.0000；Q15 AUC 1.0000 / EER 0.0000；ΔAUC +0.0000；格级掉点 max 0.0000。
- 真实池化（204 句 / 39 spk / 0.2451 h）：float AUC 0.6998 [0.6566, 0.7538]，EER 0.3676；Q15 AUC 0.7008 [0.6573, 0.7548]，EER 0.3676；**ΔAUC +0.0011，配对 95% CI [−0.0001, +0.0029]**。
- 位宽敏感性：Q13 Δ+0.0013、Q11 Δ+0.0010、Q9 Δ+0.0066（Q9 CI 上界 0.0119，边界）。
- RTF（批量，x86 实测）：float 0.01380 mean；fixed Q15 0.02081 mean（<0.10 线）。
- 峰值内存（tracemalloc，主机仿真足迹）：float 28.760 MB；fixed Q15 49.916 MB（≤256 MB 线）；目标 RAM 解析估算 10.374 KB（Q15）。
- 可训练参数：0；溢出帧率（saturate，合成 + 策略子集）：0.0000，无 NaN/Inf。
- 校准：αD=0.07，B̂=5.301e-6，σ̂₀=1.409e-7，τ=2.317e-7，out_scale=0.08687，prod_bound=2.4687。

## 审计
- 批量 float vs core.psi_alpha：max rel diff 2.19e-16（pass）。
- 独立手算秩 AUC：hand 1.0 vs metrics 1.0，diff 0.0（pass）。
- shuffle 负控制：AUC 0.53125（n=24，pass）。
- 说话人交集 dev-clean/test-clean：[]（运行时校验）。
- 定点与 float 同一 α / τ / dev 校准；定点未在 test 重调参。

## 边界自检
- 只写 `experiments/E9/`；只读 `E:\SCI_Datasets\SMFTEO\`；未碰 `13_SMFTEO_Manuscript\`；未改 `common\smfteo_core.py`。
- 未删旧 run / 旧 DATA_CARD；未写 E9 无关指标。
- ARM cycles 为估算区间，非硬件实测；FFT 由 NumPy 仿真。

## 产物
- run 目录：`run_20261121_130744/`（results.csv/json、per_seed.csv、real_utterances.csv、manifest.json、summary.json、verdict.json、smoke.json、3 张图）。
- 根目录：`fixed_point.py`、`run_e9.py`、`REPORT.md`、`ITERATION_LOG.md`。
