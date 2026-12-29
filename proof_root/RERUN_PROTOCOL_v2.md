# RERUN_PROTOCOL_v2 — 复审重跑统一协议

_生效：2026-11-21 08:00 · 适用于 E0/E1/E2/E4/E6 的 v2 重跑 · 由 Organizer 统一冻结，各代理不得自行改写_

## 1. 不可动的东西
- 旧 run 目录一律保留原位，不覆盖、不移动、不删除；旧 `REPORT.md` 中的数字不改写。
- α 网格仍为 [0, 1.5] 步长 0.01（151 点）；帧 25/10 ms；FFT 512/1024；fs 16 kHz；合成 seeds 0–19；真实 RNG 20261121；bootstrap 1000 按 utterance/speaker cluster；Holm 校正。
- 不允许：删负格、按 seed 挑选、换指标、弱化 baseline、在 test 上调 α/阈值、用 p95 删数据。

## 2. 允许改的东西（仅三类）
1. **修 bug**（必须给出复现命令 + 修前/修后数字 + 影响面）。
2. **补样本 / 补格**（缺的 seeds、噪声、语句补齐，口径不变）。
3. **理论升级**（仅限 `theory_v2.py` 提供的修正项，且必须在 REPORT 中标注“旧判据 / 新判据”并列）。

## 3. 归档命名
- 新 run 一律 `run_v2_YYYYMMDD_HHMM/`，位于对应实验目录下；`manifest.json` 必含 `protocol_version="v2"`、`theory_v2_commit`（所用函数名与参数）、`supersedes`（被补充的旧 run 目录名）、`n_seeds`、`seed_expansion`。
- 根目录的镜像产物（`per_seed.csv` 等）只在 v2 收口后复制，且 `REPORT.md` 顶部注明“本 REPORT 已并入 v2 结果，旧 run 仍可复现”。

## 4. REPORT 结构（v2 增量，追加在原结构之后，不替换）
必须新增一节 `## v2 复审：负结果追溯`，逐条写：
| 原结论（旧 run） | 原数字 | 根因（机制层） | 本次改动类型（bug/补样本/理论升级） | v2 数字（新 run） | 判定变化 | 是否进入主 claim |
并明确一句：`旧负结果保留位置：<文件/章节>`。

## 5. 判定口径
- 同一成功线沿用原契约；若理论升级改变判据，必须写“旧判据结果 = X（FAIL/PASS），新判据结果 = Y”，两套数字都进 REPORT 与 `NEGATIVE_ROOT_CAUSE.md`，不得只留新的。
- 统计显著性仍以 95% CI + Holm 为准；点估计落 CI 外即视为实现错误需复查。
- 覆盖不足导致的不确定，一律写 `partial` 并列 not-run 清单，不估填。

## 6. 时间盒与诚实
- 每个代理给出自己的墙钟预算并在 STATUS.md 记 `started_at / deadline / stopped_at`；到点先落 checkpoint 再收口。
- 任何“无法完成”的部分写 `not-run (reason)`，不得用少样本结果冒充全量。
- 收口必须包含：`REPORT.md` 末行 `CONTRACT-COMPLIANCE:`、`STATUS.md`（done / done(partial) / blocked）、`ITERATION_LOG.md` 追加条目、独立复算一列（至少 1 个 seed × 1 格的 AUC 手算复核）。

## 7. 红线
- 不碰 `D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript\`；不引用旧 Track A/B/KL 数字。
- 不新增数据集替换既有数据；MUSAN 只作增补（E3/E4），需在 manifest 标注噪声来源。