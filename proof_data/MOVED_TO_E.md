# MOVED_TO_E — 数据根目录已迁移到 E 盘

_迁移日期：2026-11-21 · 本目录（D 盘）仅留代码/结果；音频数据统一在 E 盘。_

## E 盘数据根
`E:\SCI_Datasets\SMFTEO\`

| 原 D 路径 | 现 E 路径 | 内容 |
|---|---|---|
| `data\MS-SNSD\`（pilot 10 wav） | `E:\SCI_Datasets\SMFTEO\MS-SNSD_pilot\` | pilot 子集，10 wav / 6.77 MiB / 16 kHz，仅 pilot |
| `data\DEMAND\`（2 环境） | `E:\SCI_Datasets\SMFTEO\DEMAND\` | OHALLWAY、NPARK 各 16 通道 wav + zip + 文档/脚本 + DATA_CARD.md |
| `data\_downloads\dev-clean.tar.gz`（gzip OK） | `E:\SCI_Datasets\SMFTEO\LibriSpeech\dev-clean.tar.gz` | LibriSpeech dev-clean，337,926,286 B |

## 已落地（E 盘，2026-11-21 复核）
- `E:\SCI_Datasets\SMFTEO\MS-SNSD_full\MS-SNSD-master\` — 完整 MS-SNSD 已解压校验（24,374 wav；卡片 `DATA_CARD.md`）
- `E:\SCI_Datasets\SMFTEO\LibriSpeech\` — 两包 gzip OK 并已解压（5,323 flac / 80 spk / 10.7913 h；dev 2,703 + test 2,620）
- `E:\SCI_Datasets\SMFTEO\DEMAND\` — 17/17 环境已解压校验（272 wav）
- `E:\SCI_Datasets\SMFTEO\wSPIRE\` — pending-license（空占位）
- `E:\SCI_Datasets\SMFTEO\AISHELL6-Whisper\` — pending-license / gated（空占位）

## 已删除的 D 盘坏分片/空目录
- `data\_downloads\MS-SNSD_master.zip`：codeload 半截，BadZipFile（待重下到 E）
- `data\_downloads\test-clean.tar.gz`：0 B
- `data\LibriVAD_small\`：脚本/坏对齐分片（可复现性副本在 `scratch\librivad_*`）
- `data\wSPIRE\`、`data\AISHELL6-Whisper\`：0 字节占位目录（状态见根 `DATA_ACQUISITION_LOG.md`）
- `data\MS-SNSD_full\`：空目录

## 预算硬约束
- E 盘数据集总量 ≤ 18 GB；任一时刻 E 剩余 ≥ 5 GB；单数据集 > 8 GB 先上报。
