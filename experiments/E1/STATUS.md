# E1 STATUS

## v2 复审（变 CV 选阶，P2）

**STATUS: DONE(v2) — 全量 400 格跑完，无 not-run 格；唯一省略项：格级 bootstrap CI（时间盒内只算点估计，报告 CI 全部在格级聚合层簇 bootstrap，manifest 已注记）。**

- **started_at:** 2026-11-21 12:33:29（`run_v2_20261121_123329/`）
- **deadline:** 2026-11-21 14:03:29（时间盒 90 min）
- **stopped_at:** 2026-11-21 12:51:03（收口完成，elapsed run 620.5 s）
- **run:** `run_v2_20261121_123329/`；`protocol_version="v2"`；`theory_v2_commit="alpha_d_cv_corrected(cov_by_alpha=dev_noise_only)"`；`supersedes="run_full_20261121_040555"`；`n_seeds=20`。
- **v2 判定（排除 two_band 300 格）:**
  - C1 保留（主文）：α_D_cv − TEO **+0.0515** [+0.0426, +0.0599]，Holm ≈0，CI 排除 0；旧判据 foc−TEO +0.0479 [+0.0400, +0.0554]。
  - D2 不复活（边界 remark 维持）：α_D_cv − α_SNR* **+0.0018** [+0.0010, +0.0028]，|ΔAUC|=0.0018<0.01；Δα **−0.0287** [−0.0382, −0.0192]（阶数位移诊断，不构成检测优势 claim）。
- **pooled AUC（excl tb）:** α_SNR* 0.9651 / α_D_foc 0.9634 / α_D_cv 0.9670 / TEO 0.9154。
- **复核:** 同进程旧路径 vs v2 路径 AUC 最大差 0.0；手写秩 / rankdata 等价差 0.0；1 seed×1 格手算复核一致。旧 run 目录与旧 REPORT 数字未改；根目录 `NEGATIVE_ROOT_CAUSE.md` 未动。
- **收口:** REPORT.md `## v2 复审：负结果追溯`；`V2_ROW.md` 台账行；ITERATION_LOG.md 追加 v2 条目。

## v1 留档（旧 run，数字未改写）

**STATUS: DONE — 全量 FAIL（4 噪声 × 20 seeds × SNR −5/0/5/10/15 dB, R=60, 400 格），产物归档 `run_full_20261121_040555/`；REPORT.md / NEGATIVE_AFTER_AUDIT.md / per_seed.csv(1200 行) / manifest.json 已落盘。**

**判定:** α_D* vs α_SNR* 在内部 PSD 族（white/butterworth/pink）不显著、接近持平（排除 two_band 300 格 D*−SNR* 均值 −0.0017，CI [−0.0022, −0.0012]，7% 格 D*>SNR*）；two_band 的大差距是 α_SNR* 退化到 α=0（AUC 0.5）的边界伪迹，不计为通用优势。α_D* 优于 TEO：排除 two_band 均值 +0.0473，CI [0.0396, 0.0550]，增益集中在 −5/0 dB 非天花板格。

**卡点（已定性，非待修 bug）:** 阶数排序问题——oracle 工作零方差公式（§2.6，C2 open）阶数排序与 MC 实测零方差不符；未改 α 网格/指标/baseline。负控制：shuffle 标签 0.526（通过）；random-α 0.677（非最优阶残余能量响应，非泄漏，口径限制见 REPORT §6）。

**可复现命令:**
```
python experiments/E1/run_e1.py --mode full
python experiments/E1/run_e1.py --mode pilot
python experiments/E1/run_pilot.py --noise white --snr -5.0 --seeds 0,1,2,3
```

**全量最新三数（排除 two_band，非天花板桶均值；20 seeds）:**
- white −5 dB: α_D* 0.808，α_SNR* 0.817，TEO 0.714
- butterworth −5 dB: α_D* 0.835，α_SNR* 0.833，TEO 0.693
- pink −5 dB: α_D* 0.846，α_SNR* 0.859，TEO 0.637
- 配对差（排除 two_band 300 格）: D*−SNR* −0.0017 [−0.0022, −0.0012]；D*−TEO +0.0473 [0.0396, 0.0550]。

**工况冻结:** fs=16 kHz；载频 1000 Hz；窗长 160 样本（10.00 ms）；edge_frac=0.20；α 网格 [0,1.5] 步长 0.01（core.alpha_grid）；dev noise-only 按本格工作噪声方差校准 B̂/σ0，test 不校准；cluster bootstrap 1000 次按 realization 簇；20 seeds（core.SYNTH_SEEDS 0–19），manifest `seed_expansion="10->20, pre-registered"`、`n_seeds=20`。
