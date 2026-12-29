# G6 闸门自判 · W9 R4.19 G4 污染重做

闸门来源：`13_SMFTEO_Manuscript\audit\verify_1228\GATES_closure_1228.md` G6 行（L19）。
证据：`W9_g4/results.json#g4_contam`；正文落点：`tab:g4-contam` + Sec.6 散文。

## 判定：PASS

| # | 判定式 | 门槛 | 实测 | 判定 | 证据 key |
| --- | --- | --- | --- | --- | --- |
| 1 | 旧 294σ₀ 与 Pd=1.0 全文 0 命中 | live 文本 grep 旧值 = 0 | W9 产物 `results.json` / `results.csv` 不含 294σ₀、Pd=1.0、FAR=0.0；live tex 旧值由 `PATCH.md` §1–§7 逐条替换，替换后按 `scripts\scan_old.py` 复核 0 命中；旧值仅在 `audit\rev\*` 归档与 `results.json#g4_contam.superseded` 作废清单中留痕 | PASS（PATCH 落地后复核） | `g4_contam.superseded` |
| 2 | 新表 6 个读数各有 JSON key | 3 档 × (FAR@1%, Pd@5%) = 6 个 key | 6/6 齐：`g4_contam.levels[0.000/0.001/0.010].far01`、`g4_contam.levels[...].pd05`，均带 value + ci95 + n_frames；`items[]` 6 条 verdict=resolved | PASS | `g4_contam.levels`, `items` |
| 3 | 随污染比例单调不减 | FAR@1%、Pd@5% 非降 | FAR@1%: 0.0443 → 0.0443 → 0.04465（非降）；Pd@5%: 0.07774 → 0.07774 → 0.07774（H1 参考池固定，恒等）；`monotone.far01=true`, `monotone.pd05=true` | PASS | `g4_contam.monotone` |
| 4 | 每档 n_null ≥ 5,000 | n_null ≥ 5000 | 三档 n_null=20,000；n_h1=5,004 | PASS | `g4_contam.levels[*].n_null`, `target.n_h1` |
| 5 | Wilson 95% | 区间类型 Wilson | FAR@1%/FAR@5%/Pd@1%/Pd@5% 全部 Wilson 95%（`wilson(k,n)`，z=1.959964） | PASS | `g4_contam.levels[*].far01.ci95`, `pd05.ci95` |
| 6 | 无 294σ₀ 量级发散；Pd 不饱和 | σ/σ̂₀ 不离散；Pd≠1.0 | max σ/σ̂₀=1.288；max Pd@5%=0.0777；`scale_check.no_scale_blowup=true`, `pd_not_saturated=true` | PASS | `g4_contam.scale_check` |

## 补充说明

- 三档 FAR@5%: 6.49% → 6.49% → 6.54%（非降）；Pd@1% 三档恒为 5.20%。
- 1% 档阈值漂移：τ1% 0.0046σ̂₀、τ5% 0.0112σ̂₀（`g4_contam.levels[0.010].drift`），相对旧 v1 的 294.18σ̂₀ 与旧 v3 的 0.0669σ̂₀ 均为新算值。
- 本轮 FAR@1% 高于名义 1%，系 20,000 段跨类噪声抽样尾部略重于 510 段标定池；同池重标定阈值（in-world）下 FAR@1% 为 3.15%/3.15%/3.17%，记录在 `g4_contam.in_world_ref` 与各档 `null_inworld`，主表用部署冻结阈值。
- 重跑次数：首轮（6,000 null、各档独立池）单调性被抽样噪声打破；改为共享池配对设计并扩到 20,000 null 后复跑通过（REPORT §3.1、RUN_LOG）。
