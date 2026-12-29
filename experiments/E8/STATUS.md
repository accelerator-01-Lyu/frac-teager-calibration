# E8 STATUS — cross-corpus zero-shot fallback P2 (noise-domain shift)

_更新时间：2026-11-21 07:45_

## 状态
- 模式：EXPLORATORY（E0 gate FAIL；非确认性，见 E0_GATE_VERDICT.md §3）
- 路径：P2 **noise-domain shift（噪声域迁移，非 whisper 跨语料）**（MS-SNSD noise_train + Libri dev-clean 校准 → DEMAND 17 环境 + Libri test-clean 测试）。
- 阶段：**done (full, n_env=17/17, n_seeds=10)**；SNR {-5,0,5,10,15} dB，900 主结果格，AUC 全部有限、无 NaN。

## 全量结果（primary Z@αD，αD=0.140）
- source AUC 0.8066（SD 0.1399，seed-block 95% CI [0.7784, 0.8392]，50 格）。
- target AUC 0.8972（SD 0.1089，CI [0.8834, 0.9104]，850 格）。
- ΔAUC（target − source，池化）+0.0906，CI [+0.0554, +0.1217]。
- 环境均值区间 0.7914（PRESTO）~ 0.9958（OOFFICE）。
- 负控制：shuffle 0.535、random-α 0.440（单次重复）；pilot 500 次置换零分布见 ITERATION_LOG.md。

## Pilot 结果（OHALLWAY, seeds 0–2, SNR {0,10}）
- source AUC 0.804 ±0.116；target AUC 0.942 ±0.027；ΔAUC +0.138（CI [+0.056, +0.205]）。

## 边界自检
- 只写 `experiments/E8/`；只读 MS-SNSD / DEMAND / LibriSpeech 三个 E 盘根目录。
- 未改动 `13_SMFTEO_Manuscript`、common、契约；仅 import `common`。
- 目标域不参与任何校准：α / B̂ / σ̂0 / τ 全部来自源域 calib noise-only 段。

## 关键参数
- 10 seeds（0–9，固定）；speaker-independent（dev-clean / test-clean 说话人零重叠，已校验）。
- SNR：pilot {0, 10} dB；full {-5, 0, 5, 10, 15} dB。
- 帧：25 ms 窗 / 10 ms 移 / 16 kHz；段长 0.5 s；α 网格 [0,1.5] 步长 0.01。

## 产物（E8 根目录）
- `REPORT.md`、`results.csv`、`per_seed.csv`、`manifest.json`、`summary.json`、`delta_auc.csv`、`fig_source_vs_target_auc.png`、`fig_delta_auc_heatmap.png`；run 明细保留于 `run_20261121_070728/`。
