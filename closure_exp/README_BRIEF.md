# 补实验总纲（2026-12-28 收口轮）

本文件只讲**协议、口径、产出契约**。任务细节在各自的派单里。

## 0. 背景一句话

`D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript` 是已返修到第 N 稿的稿件（SMFTEO / 分数阶 Teager 检测器）。
上一轮答复信用「删声明、收窄贡献、加限定、推 future work」处理了 21 条「部分解决」+ 1 条「未解决」意见。
本轮的唯一目标：**把这些条目用真正跑出来的实验数据结案**。任何"不需要做""属于范围之外"的措辞不是结果。

## 1. 只读区（绝对不要写、不要改、不要重编译）

- `D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\**` —— 整稿只读。你可以读 tex/aux/json，**不改**。
- `D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\submission\source.zip`、`submission\*.pdf`、`SM\build_sm3.ps1` —— 另一路 organizer 正在封包，禁止触碰。
- `D:\SCI_Agent_Workspace\12_SMFTEO_Proof\**` —— 冻结的旧证据树，只读。
- 需要改稿的文字一律写进自己的 `PATCH.md`（给 organizer 背诵用的精确替换句），不要动 tex。

## 2. 你的写入区

只写 `D:\SCI_Agent_Workspace\15_Closure_Exp\<你的包名>\`。四个文件是硬要求：

1. `results.json` —— 机器可读权威数字（见 §5）。
2. `results.csv` —— 人类可读的逐条件表（每行一个条件）。
3. `REPORT.md` —— 中文说明：做了什么、怎么做的、每个结论对应的证据文件与行号、与旧稿数字的差异。
4. `PATCH.md` —— 可直接粘贴进 `response_letter.tex` / `sections\*.tex` / `SM\*.tex` 的英文句子（每句后面标 `%% evidence: <results.json#key>`），以及对应的表行（LaTeX 行）。
5. `RUN_LOG.txt` —— 完整命令行 + 起止时间 + 机器 + 随机种子 + 运行耗时。

## 3. 环境

- 解释器：`D:\新建文件夹 (3)\python.exe`（Python 3.10，numpy 2.2.6 / scipy 1.15.3 / pandas 2.3.3 / soundfile 0.14.0 / matplotlib 3.10.9）。其它 python 都不是这套依赖。
- 机器：20 逻辑核 / 16 GB。每个进程把 `OMP_NUM_THREADS` 等钉成 1（共享模块已设），并行用多进程而不是多线程。
- 数据：`E:\SCI_Datasets\SMFTEO\{LibriSpeech,MS-SNSD_full,DEMAND,MUSAN_noise,AISHELL6-Whisper,wSPIRE}`。

## 4. 共享协议层（必须用，不许自己另立一套）

```python
import sys; sys.path.insert(0, r'D:\SCI_Agent_Workspace\15_Closure_Exp\shared')
import smfteo_shared as S
inv = S.load_inventory()          # LibriSpeech dev-clean 40spk / test-clean 40spk, 14 噪声类
op  = S.op_point()                # 部署操作点 α=0.45, B_hat, sigma0, tau(β=0.01)
z0  = S.z_scores(h0_frames)       # ψ_α - B_hat（部署统计量）
z1  = S.z_scores(h1_frames)
print(S.far_pd(z0, z1, op['tau']))# FAR/Wilson CI/Pd
```

- 帧协议：16 kHz，25 ms 窗 / 10 ms 跳（400/160 点），edge_frac 0.20 —— 与正文 Sec. 4 一致。
- 部署操作点：α = 0.45，τ = z_{0.99}·σ̂₀(α)，**只用 dev 噪声池标定**（510 个 dev-null 段，seed 20261121）。`shared/calibration.json` 已生成，禁止用测试侧数据重新标定。
- 单元格构造：`S.build_cell_frames(utt, noise_row, snr_db, seed=...)` 与 E4 harness 的取帧规则逐字一致（active 帧 ≤18、H0 同数量、even-pick）。
- 指标：FAR 用 Wilson 95%；AUC 用 `S.auc`；配对比较的簇单位是 **说话人**（utterance id），bootstrap ≥1000 次并固定种子。
- 只有改动采集/退化链时才允许换帧；换帧必须在 `REPORT.md` 注明并给新旧同条件对照。

## 5. results.json 契约（organizer 靠它做 reduce）

```json
{
  "work_package": "W3",
  "generated_utc": "2026-12-28T..Z",
  "protocol": {"fs":16000,"win":400,"hop":160,"alpha":0.45,"beta":0.01,
               "tau":67.136,"n_dev_null":510,"seed":20261121},
  "items": [
    {"review_id":"R4.11",
     "reviewer_ask":"<一句话复述原意见>",
     "what_was_done":"<实验名>",
     "metric":"FAR@1% (pooled, 5 SNR)",
     "value":0.0123, "ci95":[0.0111,0.0137], "n_frames":493050,
     "comparison":{"ours":0.0111,"delta":0.0012,"paired_ci95":[-0.001,0.003]},
     "evidence_file":"results.csv:row=cfar_ca/os_cfar",
     "verdict":"resolved"}
  ],
  "artifacts":["fig_xxx.png","...."],
  "not_done":[{"what":"...","why":"...","substitute":"..."}]
}
```

`verdict` 只允许 `resolved` / `partially_resolved` / `blocked`。`blocked` 必须给替代件。

## 6. 硬规矩

1. **数字只能来自本次计算**，不许沿用旧稿、不许手抄、不许"预计"。每张表都要能从脚本重跑出来。
2. 不许写"这不是本稿范围""无需评价""留待后续工作"。做不到就换个能做的实验顶上，并在 `not_done` 里写清楚替代件是什么。
3. 报告里凡是"我们认为""显然"的地方，换成数字或删掉。
4. 同一数字在正文/表/图注/答复信里出现时，只能有一个值；发现旧值冲突要在 `REPORT.md` 里点名 `file:line`。
5. 跑完自检：`results.json` 能被 `json.load` 解析；`results.csv` 行数 = 条件数；`PATCH.md` 里每个数字都能在 `results.json` 找到同名 key。
