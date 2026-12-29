# E7 REPORT — 效率 / 零参数（CPU RTF × 参数量 × 内存峰值）

- 生成时间：2026-11-21 06:18；环境：3.13.18 on win32；运行目录：`run_full_20261121_053552/`

## 1. 范围与口径

- 仅效率测量（DESIGN §4 E7、§5）；不做深度模型竞赛。
- 推理路径调用 `common.smfteo_core`（frame_signal / frac_deriv / psi_alpha / bias_B / moment_one_sided_cyclic / threshold_calib）与 `common.baselines`；未另写简化算子。
- 锁定价：fs=16 kHz，窗 25 ms / 帧移 10 ms，edge_frac=0.20，α∈{0.5,1.0,1.5}；帧长 400 样本，帧内循环 DFT（STFT 谱视图才零填充到 512/1024）。
- **RTF** = 推理 wall time / 音频时长；文件 I/O 与 dev 离线校准单列，不计入推理 RTF。计时 pass 不开 tracemalloc（追踪使小 FFT 分配在本机慢约 3×）；内存峰值在独立 pass 测。
- 两条路径并列报告：`batched`（乘子每 α 缓存一次 + 2-D FFT，部署主路径）；`per_frame`（core.psi_alpha 逐帧循环，E4/E6 生产路径审计参照）。批量路径与 core.psi_alpha 逐帧均值相对误差 4.41e-16（<1e-10）。

## 2. Pilot 结论（10 s 合成 × 3 α × 3 重复）

- 等价性：max rel diff = 4.410e-16，pass=True。
- batched RTF：mean 0.016365，median 0.016179，max 0.018401（线 ≤0.1，PASS）。
- per_frame 参照 RTF：mean 0.108566，max 0.128633。
- 可训练参数量：0（PASS）。
- 内存峰值 CV：{'0.5': 0.0, '1.0': 0.0, '1.5': 0.0}（线 <0.10，PASS）。
- **总判定：PASS**。

## 3. 全量合成效率表（60 s × 4 噪声 × 3 α × 3 重复）

| path      |   alpha |   n |   RTF mean |   RTF median |   RTF p95 |   RTF max |   params |   mem peak MB |
|:----------|--------:|----:|-----------:|-------------:|----------:|----------:|---------:|--------------:|
| batched   |     0.5 |  12 |    0.01532 |      0.01535 |   0.01635 |   0.01698 |        0 |           192 |
| batched   |     1   |  12 |    0.01535 |      0.01546 |   0.01614 |   0.01621 |        0 |           192 |
| batched   |     1.5 |  12 |    0.01525 |      0.01533 |   0.01631 |   0.01674 |        0 |           192 |
| per_frame |     0.5 |  12 |    0.10243 |      0.10171 |   0.11204 |   0.11963 |        0 |           192 |
| per_frame |     1   |  12 |    0.1017  |      0.1005  |   0.1084  |   0.1093  |        0 |           192 |
| per_frame |     1.5 |  12 |    0.11562 |      0.11636 |   0.12052 |   0.12391 |        0 |           192 |

- 整体 batched RTF：mean 0.015306，median 0.015368，p95 0.016344。
- 阶段耗时占比（batched）：{'framing_s': 0.027, 'fft_s': 0.85, 'psi_s': 0.1228, 'aggregate_s': 0.0002, 'bias_B_s': 0.0, 'threshold_s': 0.0}。
- 可训练参数量（trainable params）：两条路径均为 0（解析算子，无拟合权重/模型对象；帧长/帧移/α/β 为冻结协议常量，不是待估参数）。

## 4. 真实语音 RTF

| corpus      | path      |   n_utt | n_spk   |   dur_h | split                      |   RTF mean |   RTF median |   RTF p95 |   RTF max |   params |
|:------------|:----------|--------:|:--------|--------:|:---------------------------|-----------:|-------------:|----------:|----------:|---------:|
| MS-SNSD     | batched   |      60 | unknown |  0.2034 | clean_test (official test) |   0.015979 |     0.015714 |  0.018663 |  0.024043 |        0 |
| MS-SNSD     | per_frame |      60 | unknown |  0.2034 | clean_test (official test) |   0.105151 |     0.104306 |  0.122345 |  0.140644 |        0 |
| LibriSpeech | batched   |      20 | 19      |  0.0401 | dev-clean + test-clean     |   0.015674 |     0.015204 |  0.019967 |  0.022046 |        0 |
| LibriSpeech | per_frame |      20 | 19      |  0.0401 | dev-clean + test-clean     |   0.104731 |     0.103593 |  0.11925  |  0.166751 |        0 |

- MS-SNSD 文件名不含说话人 ID，n_speakers 记 unknown；LibriSpeech 说话人取路径一级目录。
- I/O 读盘耗时单列（见 real_results.csv `io_wall_s`），未计入 RTF。

## 5. 参考 VAD 对照（仅参考；依赖缺失标 unavailable，不编数字）

| method | status | trainable params | RTF | 缺失依赖 / 说明 |
|---|---|---|---|---|
| WebRTC VAD | unavailable: dependency | None | None | python package `webrtcvad` not installed; no prebuilt wheel for CPython 3.13 on this host (sdist build requires a C toolchain; install attempted and failed). |
| Silero VAD | unavailable: dependency | None | None | `torch` not installed; Silero model loads only via torch.hub and no cached model bundle is present. |

## 6. Fix 循环审计记录

- pilot v1：RTF max 0.3275（FAIL）；fft 阶段占 ~89%。
- 排查：① tracemalloc 追踪使分配慢 ~3× → 计时/内存 pass 分离；② 每帧重建 DFT 乘子 → 每 α 缓存一次；③ 逐帧 Python 循环 → 2-D FFT 批量；④ 暖机剔除 FFT planner / 频率爬升冷启动；⑤ I/O 与校准确认未计入 RTF。
- FFT 长度：帧内循环 DFT = 400 样本，未超 1024 上限。
- 未改动 `common/`、契约与手稿；未删负格、未换种子。

## 7. 产物清单

- `run_pilot_*/`：pilot_results.csv、pilot_verdict.json
- `run_full_*/`：results.csv/json、per_seed.csv、manifest.json、fig_rtf_dist.png、fig_stage_stack.png、full_summary.json
- `run_real_*/`：real_results.csv、real_summary.json
- `../STATUS.md`、`../ITERATION_LOG.md`、`../REPORT.md`。

## 8. 局限

- RTF 为本机单核 NumPy/pocketfft 测量，跨机器不可直接比较；per_frame 参照路径在本机贴 0.1 线波动（mean 0.10–0.12）。
- 内存峰值为 tracemalloc 追踪口径；PSAPI 峰值工作集见 CSV `peak_ws_since_start_bytes`（进程生命周期口径，非单跑峰值）。
- WebRTC/Silero 依赖缺失，其参数量/RTF 未填估计值。

CONTRACT-COMPLIANCE: shared_core_used=True（frame_signal/frac_deriv/psi_alpha/bias_B/moment_one_sided_cyclic/threshold_calib 全部 import experiments/common，harness 仅做循环向量化与计时装配；批量路径复用 core._freq_angular/_multiplier，等价性相对误差 <1e-10）；same_split=True（dev noise-only 离线校准 B̂/τ，test/真实语音不校准）；same_threshold_rule=True（Gaussian τ=z_{1-β}σ̂₀，β=0.05）；same_alpha_grid=True（固定阶 0.5/1.0/1.5 取自 core.FIXED_ALPHAS，未在 test 细扫）；same_metric_implementation=True（E7 仅效率测量，检测指标口径沿用 common.metrics，未另立实现）。