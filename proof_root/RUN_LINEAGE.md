# RUN_LINEAGE — 版本谱系（run_v1 / run_v2）

_原则：旧 run 目录名保持不变，避免 REPORT/ITERATION_LOG 中的路径引用失效；以本表给出 v1/v2 谱系。_

| 实验 | v1（旧，保留） | v2（重跑） | 关系 |
|---|---|---|---|
| E0 | `run_20261121_035618` | `run_v2_*`（N_eff 修正后重跑） | v2 补充判据，不替代 v1 记录 |
| E1 | `run_full_20261121_040555` | `run_v2_*`（变 CV 修正 α_D*） | v2 并列，v1 保留 |
| E2 | `run_full_20261121_065854`（partial） | `run_v2_*`（butterworth/pink/two_band 补齐） | v2 覆盖更全，v1 保留 |
| E4 | `run_full_20261121_065830`（exploratory） | `run_v2_*`（speaker-independent benchmark） | v2 若达标则升级，v1 保留 |
| E6 | `run_partial_20261121_065904`（124/400） | `run_v2_*`（400 格 + FRFT 后端） | v2 补覆盖，v1 保留 |
| E3/E5/E7/E8 | 各自唯一 run | 无（E3 可增 MUSAN 噪声补充跑） | 原样保留 |

说明：若确需物理改名，必须先批量更新全部 REPORT/日志中的引用并做一次全树 grep 校验；当前不做物理改名。