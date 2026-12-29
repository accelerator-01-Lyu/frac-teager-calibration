# E6 V2_ROW — 根因台账回填行（供 NEGATIVE_ROOT_CAUSE.md 回填；本代理不改根目录文件）

> 纪律：根目录 `NEGATIVE_ROOT_CAUSE.md` 不在本代理写入范围（并发写冲突规避）；
> 本行台账文本在此落盘，由 Organizer 统一回填。v1 原判定与原数字原样保留。

## 台账行（markdown 表行）

| 实验 | 原判定与原数字 | 根因（机制层） | 证据（run 目录 + 文件 + 数字） | 理论升级 | 重跑计划（run_v2 命名） | 正文处置 | 最终判定 |
|---|---|---|---|---|---|---|---|
| **E6** 阶选择对比 v1 `experiments/E6/run_partial_20261121_065904/` | v1 **full-partial 124/400**（white 20 seeds 100 格、butterworth 5 seeds 24 格、pink 0、two_band 0）；D* 胜 **82**；D*−kurtosis **+0.072** [0.051,0.091]；D*−SNR* **−0.002** [−0.006,0.002]；shuffle 0.393（单实现）；FRFT-kurtosis 后端 unavailable | ① 覆盖不足为时间盒限制（partial，非负结果）；已跑格内 D* 与 SNR* 持平，机制同 E1：变 CV 未进选阶目标。② v1 FRFT 后端未捆绑，对照缺位。③ pink/two_band 与剩余 seeds 缺位使 pooled 不稳；shuffle 单实现方差未估全。v2 补齐网格并实现 DFrFT 后端复核 | `E6/run_v2_20261121_122639/`：`results.csv`（400 格）、`paired_diffs.csv`、`stats.json`、`summary.json`、`frft_self_check.json`、`orders.csv`；旧 `run_partial_20261121_065904/` 原样保留 | **P2**（选阶变 CV 修正）；**P1**（方差输入）；v2 提交 `n_eff(null_variance)=n/a; dfrft_kurtosis=self-checked` | `experiments/E6/run_v2_20261121_122639/`；4 噪声 ×20 seeds ×5 SNR 网格；numpy DFrFT（DFT 特征分解）FRFT 域峰度选阶；旧 partial 保留 | **C4**：D* 优于 kurtosis 进主文，按 v2 实际覆盖标注；D3 无关 | **PASS (v2)**；D* 居首 4/4；D*−kur CI clean=True |

## 同一行纯文本（回填粘贴用）

- **实验**: E6 阶选择对比，v1 `experiments/E6/run_partial_20261121_065904/`；v2 `experiments/E6/run_v2_20261121_122639/`。
- **原判定**: v1 full-partial 124/400；D* 82 胜；D*−kurtosis +0.072 [0.051,0.091]；D*−SNR* −0.002 [−0.006,0.002]；FRFT unavailable。
- **根因（机制层）**: ①覆盖不足为时间盒限制（记 partial，非负结果）；已跑格 D* 与 SNR* 持平，变 CV 未进选阶目标；②v1 FRFT 后端缺失；③缺噪声/seeds 使 pooled 不稳，shuffle 单实现。
- **改动类型**: 样本补齐（协议 §2.1，400 格网格）+ 新后端（§2.2 numpy DFrFT-kurtosis，α=0/1/2 自检过）；种子/划分/α 网格/帧/FFT/指标/bootstrap 1000/kurtosis baseline/阈值全部冻结；common 未改。
- **v2 数字**: done 400/400，not_run 0；胜出 {'SNRstar': 90, 'Dstar': 306, 'fixed_0.5': 4}；D*−kurtosis Δ=0.0861 pooled CI [0.0639,0.1056]（天花板 201，可分辨 199）；D*−SNR* Δ=0.1122 [0.1063,0.1181]；FRFT 自检 α=0 err=1.80e-14、α=1 err=4.72e-14、α=2 err=4.84e-14。
- **判定变化**: v1 partial（覆盖不足）→ v2 `PASS`；D* 居首 4/4。
- **是否进主 claim**: C4 — D* 优于 kurtosis 进主文，标 v2 覆盖；D3 无关。
- **旧结果位置**: `experiments/E6/run_partial_20261121_065904/`（REPORT.md §1–§11、cells_done.csv 124、paired_diffs.csv、stats.json）；旧数字未被改写。v2 产物：`experiments/E6/run_v2_20261121_122639/`。
