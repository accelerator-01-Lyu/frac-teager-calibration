EXPLORATORY (E0 gate FAIL; not confirmatory)
status: blocked

# E5 REPORT — whisper-vs-normal cue detection（whisper cue detection）

- 生成时间：2026-11-21 07:04 (UTC+8)；环境：Python 3.13.18 on win32；run 归档：`run_20261121_0656/`
- 实验定位：`EXPERIMENT_DESIGN.md` §4 E5；契约 §7（wTIMIT + normal TIMIT，speaker-independent）、§9 E5 成功线（balanced accuracy 与 AUC 超经典 TEO 且 CI 不跨 0）。
- **E0 门禁降级**：E0 全量 20-seed 帧级官方门禁 FAIL 0/8（见 `E0_GATE_VERDICT.md`），E5 已被降级为 **exploratory，非确认性证据**；本报告即使后续跑数也不得作为 DT3 帧级增益的确认证据。本轮在数据可得性阶段即 blocked，未产出任何检测数字。

## 1. Blocker（精确到原因）

- **总状态：`blocked: all-parallel-corpora-gated`** —— 本会话内 P0–P4 五档平行 whisper/normal 语料无一可合法匿名获取；本地 `E:\SCI_Datasets\SMFTEO\` 无任何 whisper/neutral 平行音频（0 个关键字命中文件）。
- 分档 blocker：
  - P0 wSPIRE：`pending-license`（门户表单门禁；无匿名直链；未代提交身份信息）。
  - P1 CHAINS：`blocked: LDC-license`（LDC2008S09 付费/协议；UCD 原始 CC 站点不可达）。
  - P2 AISHELL6-Whisper：`pending-license`（HF `gated: auto`，test.tar.gz 403；HF 直连 000；ModelScope 404）。
  - P3 Whi-Spe：`not-present`（Zenodo 000；GitHub 无公开音频仓库；本地 0 文件；仅 `n_small` 外部验证候选）。
  - P4 wTIMIT：`blocked: wTIMIT-license`（LDC2010S02，800 USD，无授权；未发起下载、未找非授权镜像）。
- 未跑正式实验的理由：契约 §7 锁定平行真实语料；不得用合成信号或 MS-SNSD/LibriSpeech/DEMAND（语音存在/噪声域数据）冒充 whisper-vs-normal 平行对；无 ≥30 speakers 的 speaker-independent 划分基础。

## 2. P0–P4 尝试记录（URL / HTTP / 字节 / 结论）

探针原始响应落盘 `run_20261121_0656/probe/`；下表字节数为响应体实测。

| 档位 | 语料 | URL | HTTP | 字节 | 结论 |
|---|---|---|---:|---:|---|
| P0 | wSPIRE 语料页 | `https://spire.ee.iisc.ac.in/src/wspire.php` | 200 | 56,028 | 公开介绍页；88 spk / 5 设备 / neutral+whisper 平行；页内 9 个 legacy Drive 链接 + 门户链接，无匿名音频直链 |
| P0 | wSPIRE 门户 SPA | `https://spiredatasets.ee.iisc.ac.in/wspirecorpus` | 200 | 649 | React 外壳；数据走后端 API |
| P0 | wSPIRE JS bundle | `https://spiredatasets.ee.iisc.ac.in/static/js/main.f9662d98.js` | 200 | 1,094,595 | 端点 `/api/datasets/wspire`、`/api/wspire/stats`、`/api/wspire/wspire_form`、`/api/email/wspire`；表单 name/email/institute/country/purpose + 许可勾选，审批后邮件发链接 |
| P0 | `/api/datasets/wspire`（无 Origin） | `https://spiredatasets.ee.iisc.ac.in/api/datasets/wspire` | 403 | 49 | `Forbidden: Missing origin information` |
| P0 | `/api/wspire/stats`、`/api/wspire/wspire_form`、`/api/email/wspire`（无 Origin） | 同上域 | 403 | 49 each | 匿名跨域被拒 |
| P0 | `/api/datasets/wspire`（Origin+Referer） | 同上 | 200 | 128 | 仅元数据：`IISc_wSPIRE.tar.gz`，size "4.7" GB，duration_sec 38 h；无文件 URL / 预签名字段 |
| P0 | `/api/wspire/stats`（Origin） | 同上 | 200 | 16,430 | 申请人聚合统计，无下载地址 |
| P0 | `/api/wspire/wspire_form`（Origin） | 同上 | 200 | 64,324 | 申请记录流（含他人 PII，不转录）；`download_link` 仅为归档名 |
| P0 | legacy Google Drive ×9 | `drive.google.com/file/d/...`（页内） | 未下载 | 0 | 既往记录超时不可达；按替代矩阵 §4 排除 |
| P1 | CHAINS LDC 目录 | `https://catalog.ldc.upenn.edu/LDC2008S09` | 200 | 23,159 | 36 English spk，normal+whisper 配对；50.0 USD；LDC Non-Member Agreement；付费门禁 |
| P1 | CHAINS UCD 原站 | `http://chains.ucd.ie`、`https://chains.ucd.ie`、`http://www.chains.ucd.ie` | 000 | 0 | 连接失败（exit 6）；原始 CC 渠道当前不可直取 |
| P2 | AISHELL6 官网 | `https://zutm.github.io/AISHELL6-Whisper/` | 200 | 30,796 | 普通话 167 spk，30 h whisper + 30 h normal，CC BY-NC-SA 4.0；指向 HF `SMIIP-lab/AISHELL6-Whisper` |
| P2 | HF API 直连 | `https://huggingface.co/api/datasets/SMIIP-lab/AISHELL6-Whisper` | 000 | 0 | 直连不可达（超时） |
| P2 | HF 页面直连 | `https://huggingface.co/datasets/SMIIP-lab/AISHELL6-Whisper` | 000 | 0 | 同上 |
| P2 | hf-mirror API | `https://hf-mirror.com/api/datasets/SMIIP-lab/AISHELL6-Whisper` | 200 | 2,304 | `gated:"auto"`；167 spk / ~60 h；siblings train/valid/test.tar.gz + metadata.tar.gz；extra_gated 机构邮箱申请 |
| P2 | mirror README.md | `…/resolve/main/README.md` | 206 | 2,001 | 元数据可读（非音频） |
| P2 | mirror info.csv | `…/resolve/main/AISHELL6-Whisper_info.csv` | 403 | 182 | 受限，不在授权列表 |
| P2 | mirror test.tar.gz（Range 0–2000） | `…/resolve/main/test.tar.gz` | 403 | 182 | "restricted and you are not in the authorized list"；test 子集不可匿名获取 |
| P2 | ModelScope 检索 | `https://www.modelscope.cn/api/v1/dolphin/models?Query=AISHELL6-Whisper` | 404 | 18 | 无镜像 |
| P3 | Whi-Spe Zenodo | `https://zenodo.org/api/records?q=Whi-Spe` | 000 | 0 | Zenodo 不可达 |
| P3 | Whi-Spe GitHub 检索 | `https://api.github.com/search/repositories?q=whisper+speech+corpus+whispe` | 200 | 39,867 | 7 条结果均为 ASR/Whisper-model 仓库，无 Whi-Spe 音频公开仓库 |
| P3 | 本地库存 | `E:\SCI_Datasets\SMFTEO\` | — | 0 files | 无 Whi-Spe 文件 |
| P4 | wTIMIT LDC 目录 | `https://catalog.ldc.upenn.edu/LDC2010S02` | 200 | 29,054 | WTIMIT 1.0，800.0 USD，LDC Non-Member Agreement；电话带宽 TIMIT 衍生 |
| P4 | wTIMIT 下载 | — | 未发起 | 0 | 无 LDC 授权；不碰、不找非授权镜像 |

## 3. 替代矩阵（候选平行语料 × 对 claim 的影响）

| 候选 | 语言 | speakers | 时长（耳语/平行口径） | 设备/采集 | 获取方式 | 状态 | 对 E5 claim 的影响 |
|---|---|---:|---|---|---|---|---|
| wTIMIT（LDC2010S02；NUS 48-spk 平行版为另一发行） | English | LDC 版电话带宽 TIMIT 衍生；NUS 版 48 spk（US 28 + SG 20） | NUS 版英文 whisper 约 26 h，normal+whisper 平行 | 电话/近场 | LDC 授权购买；无授权不碰 | `blocked: wTIMIT-license` | 目标英语平行耳语基线；无授权前 E5 不得写任何英语 wTIMIT 结论 |
| wSPIRE | Indian English | 88 | 英文 whisper 约 18 h；neutral+whisper 平行；门户元数据 duration_sec=38 h（全集口径） | 5 设备：Zoom H6 XYH-6、Philips SHP1900/97、iPhone 7、Nokia 5.1、Motorola moto e5 plus；44.1 kHz 录制降 16 kHz | 门户表单申请，审批后邮件发链接；无匿名直链 | `pending-license` | 若仅 wSPIRE 落地，英语结论仅对 **Indian English、5 设备子集**成立，不外推通用英语或 wTIMIT 人群 |
| CHAINS（LDC2008S09） | English / Eastern Hiberno-English | 36 | 耳语 <3 h（另有约 6 h 总量口径）；normal+whisper 配对 | 近场 | LDC 门禁/付费 50 USD；UCD 原站不可达 | `blocked: LDC-license` | 爱尔兰英语口音、规模小；授权前不可用 |
| AISHELL6-Whisper | 普通话（Mandarin） | 167（121 带 RGBD，46 纯音频） | 30 h whisper + 30 h parallel normal；~60 h 总 | 近场电容麦 Neumann U87，48 kHz 单声道，121 人带视频 | HF auto-gate 机构邮箱申请；CC BY-NC-SA 4.0；ModelScope 无镜像 | `pending-license` | 中文语料；即便落地，正文只能写 **Chinese whisper detection**，不能外推英语，不能代填 wTIMIT 结论 |
| Whi-Spe | Serbian | 10（5M/5F） | 约 2 h；50 词 ×10 遍 ×2 模式 = 5000 normal + 5000 whisper | 近场 | 作者申请制；公开渠道未检索到音频 | `not-present`（`n_small`） | 小样本、塞尔维亚语；仅 E8 外部 zero-shot 候选，**不作 E5 主数据**；10 spk 不满足 ≥30 spk 主实验门槛 |
| 本地既有数据（MS-SNSD / LibriSpeech / DEMAND） | English | 58 / 80 / 17 env | 语音存在与噪声域数据 | 远场/电话/环境噪声 | 已落地 | 不可替代 | 非 whisper/normal 平行对；不得冒充耳语检测语料 |

## 4. 未执行的实验协议（供授权落地后复用，本轮未运行）

- 划分：speaker-independent，按说话人互斥划分，划分文件固定落盘；≥30 speakers 才算主实验，10 speakers 仅 `n_small` 外部验证。
- 特征：帧级 $Z_\alpha$（25 ms 窗 / 10 ms 帧移 / 16 kHz）聚合到 utterance（均值主，中位数对照）；α 只在 dev 选，阈值 dev-only noise-only 校准；test 不校准。
- 基线：classical TEO（α=1）、TEPLPCC/TELFCC/TEMFCC+SVM（sklearn）、HF energy、spectral flux；CNN 无 torch 标 `unavailable`。
- 指标：AUC、balanced accuracy、EER、P_D@FAR 1%/5%、d′；10 固定 seeds × speaker folds；per_seed.csv；cluster bootstrap 1000 次按 utterance/speaker 重采样。
- 成功线：balanced accuracy 与 AUC 超 TEO 且 CI 不跨 0；不达标走七步审计 → `NEGATIVE_AFTER_AUDIT.md` 或 blocked。

## 5. Claim 边界（写作纪律）

- **E5 未产出正式 whisper 检测数字，不得在正文声称 whisper 检测能力。**
- 无授权前，E5 保持 `blocked`；不得用 AISHELL6 中文结果代替英语结论，不得用 MS-SNSD/LibriSpeech/DEMAND 的语音存在结果代填耳语检测。
- 若后续仅 wSPIRE 落地：结论收窄至 Indian English / 5 设备子集；若仅 AISHELL6 落地：仅 Chinese whisper detection；跨语料/跨语言表述须按 `DATASET_SUBSTITUTION.md` §3 收窄。

## 6. 产物清单

- `../STATUS.md`：一行 blocked 状态。
- `../ITERATION_LOG.md`：逐档尝试记录（URL/HTTP/字节/结论）。
- `run_20261121_0656/probe/`：各 URL 原始响应（HTML/JSON/JS/403 体）。
- `run_20261121_0656/manifest.json`：归档元数据、探针清单、合规自检。
- `run_20261121_0656/results.json`：blocked 状态记录；指标字段为 null。
- 未生成 `results.csv` / `per_seed.csv`：无数据，按任务书"有数据才写"不落地；未生成 ROC/混淆矩阵图。

CONTRACT-COMPLIANCE: N/A (blocked) — 共享 core（`experiments/common/smfteo_core.py`、`baselines.py`、`metrics.py`）本轮未被调用：无合法平行语料、未跑任何检测器/基线/指标，故 same_split / same_threshold_rule / same_alpha_grid / same_metric_implementation 均无适用对象；未修改 `common/`、契约与 `13_SMFTEO_Manuscript`；未代提交任何许可表单身份信息，未使用非授权渠道获取 wTIMIT/CHAINS；无伪造数字、无合成平行耳语冒充真实语料。
