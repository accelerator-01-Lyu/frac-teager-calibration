# E7 STATUS — 效率 / 零参数（CPU RTF × 参数量 × 内存峰值）

**STATUS: 完成（pilot PASS；全量合成 + 真实语音 + VAD 对照均已落盘，verifier 校验通过）**

- 实验：E7 efficiency / zero-parameter（DESIGN §4 E7、§5；契约 §6 效率口径、§8 参考基线）
- 边界：只写 `experiments/E7/`；`common/`、契约、`13_SMFTEO_Manuscript` 只读。
- 推理路径：`common.smfteo_core`（frame_signal / frac_deriv / psi_alpha / bias_B /
  moment_one_sided_cyclic / threshold_calib）+ `common.baselines`（VAD 探针）。

## 成功线核对（pilot v3，`run_pilot_20261121_053441/`）

| 指标 | 成功线 | 实测 | 判定 |
|---|---|---|---|
| CPU RTF（batched 主路径） | ≤ 0.1 | mean 0.0164 / median 0.0162 / max 0.0184 | PASS |
| 可训练参数量 | = 0 | 0 | PASS |
| 内存峰值 3 次重复 CV | < 10% | CV 0.0000（三 α） | PASS |
| 批量路径 vs core.psi_alpha 等价性 | 相对误差 < 1e-10 | max rel 4.41e-16 | PASS |

审计参照 `per_frame`（core.psi_alpha 逐帧循环，E4/E6 生产路径原样）：
RTF mean 0.109 / max 0.129（本机贴 0.1 线波动，如实报告，未掩盖）。

## 全量合成（`run_full_20261121_053552/`，60 s × 4 噪声 × 3 α × 3 重复）

- batched：RTF mean 0.0153 / median 0.0154 / p95 0.0163 / max 0.0170；params=0；内存峰值均值 192 MB（tracemalloc，60 s 音频）。
- 阶段占比（batched）：FFT 85.0%，Psi 算术 12.3%，分帧 2.7%，聚合/B/阈值 ≈ 0。
- per_frame 参照：RTF mean 0.102–0.116，p95 ≤ 0.121，max 0.124。

## 真实语音（`run_real_20261121_060156/`）

| 语料 | n_utt | n_spk | 时长(h) | split | batched RTF mean / p95 / max | per_frame mean / max |
|---|---|---|---|---|---|---|
| MS-SNSD clean_test | 60 | unknown（文件名无说话人 ID） | 0.2034 | clean_test (official test) | 0.0160 / 0.0187 / 0.0240 | 0.1052 / 0.1406 |
| LibriSpeech | 20 | 19 | 0.0401 | dev-clean + test-clean | 0.0157 / 0.0200 / 0.0220 | 0.1047 / 0.1668 |

- I/O 读盘单列（`io_wall_s`），未计入 RTF；校准离线完成，不计入推理 RTF。

## 参考 VAD 对照（依赖缺失，标 unavailable: dependency，未编数字）

- WebRTC VAD：`unavailable: dependency` — `webrtcvad` 未安装，CPython 3.13 无预编译 wheel，sdist 编译失败（已试装）。
- Silero VAD：`unavailable: dependency` — `torch` 未安装，hub 模型无本地缓存。

## 产物

- `run_pilot_20261121_053441/`：pilot_results.csv、pilot_verdict.json
- `run_full_20261121_053552/`：results.csv/json、per_seed.csv、manifest.json、
  fig_rtf_dist.png、fig_stage_stack.png、full_summary.json
- `run_real_20261121_060156/`：real_results.csv、real_summary.json
- `../REPORT.md`、`../ITERATION_LOG.md`、`../STATUS.md`；末行 `CONTRACT-COMPLIANCE:`。
