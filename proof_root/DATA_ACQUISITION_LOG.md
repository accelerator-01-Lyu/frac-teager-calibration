# DATA_ACQUISITION_LOG — SM-FTEO 数据获取与盘点

_记录人：数据获取子代理 · 快照日期 2026-11-21（Asia/Shanghai）_
_边界：仅写入 `data\` 与本日志、`DATASET_SUBSTITUTION.md`；未触碰 `13_SMFTEO_Manuscript`；未改 `experiments/common/*`、`EXPERIMENT_CONTRACT.md`。本代理不跑检测实验、不产出 AUC/EER。_

## 0. 环境与网络实测

- OS：Windows NT；Shell：PowerShell 5.1；Python 3.13（soundfile/scipy/numpy 可用；requests、huggingface_hub 未预装）；**git 二进制缺失**；curl.exe 8.9.1。
- 数据根已迁 E 盘；硬约束：E 数据集合计 ≤18 GB，任一时刻 E 剩余 ≥5 GB，单数据集 >8 GB 先上报；超预算先删失败临时文件，不删已验收数据。2026-11-21 实测 E 数据集 8.87 GB / 剩余 58.13 GiB。
- 网络白名单式可达：api.github.com / github.com / codeload.github.com / hf-mirror.com / ghproxy.net / openslr.org / spiredatasets.ee.iisc.ac.in / catalog.ldc.upenn.edu 可达；huggingface.co 直连、raw.githubusercontent.com、drive.google.com 超时；**zenodo.org 被本地路由器 DNS 污染为 0.0.0.0**（curl exit 6），需 `curl --resolve zenodo.org:443:<公共DNS解析IP>` 绕过。
- 下载器：`curl.exe -L --retry 5 --retry-delay 3 --connect-timeout 20 --max-time <T> -o <out> <url>`；codeload 归档不支持 Range 断点续传（返回 200，无 Accept-Ranges），中断后须整包重下。

## 1. 总览表（实测为准；未落地的数字不编造）

| 数据集 | 状态 | n_utterances | n_speakers | n_noise_types | duration_hours | split | 路径 |
|---|---|---|---|---|---|---|---|
| MS-SNSD（pilot 子集） | `pilot-only` | 10 | 1（p234）+ clnsp0/1（未标注） | 2（AirConditioner、Babble） | 0.061 h（3.69 min） | clean_train 3 / clean_test 2 / noise_train 3 / noise_test 2 | `E:\SCI_Datasets\SMFTEO\MS-SNSD_pilot\` |
| MS-SNSD_full | `landed-integrity-ok` · **E4 ready（数据侧）** | 24,175 唯一 clean utterance（train 23,075 + test 1,100；stem 去重 0 重复、交集 0）；noise 179 wav；磁盘 24,374 wav | clean_train 58；clean_test 未标注 | 论文规范 14 类均有对应；细粒度前缀 train 25 / test 9 | clean 22.6708 h；四 split 26.6201 h | clean_train / clean_test / noise_train / noise_test | `E:\SCI_Datasets\SMFTEO\MS-SNSD_full\MS-SNSD-master\` |
| DEMAND | `landed-integrity-ok`（17/17，size+MD5+testzip 通过） | 272 通道 wav（17 环境 ×16） | n/a | 17 环境 | 唯一环境 1.4167 h；通道求和 22.6670 h | 无官方 split（噪声） | `E:\SCI_Datasets\SMFTEO\DEMAND\` |
| LibriVAD-small | `blocked: generated-split-unavailable / disk-budget` | 0（无预置成品音频） | — | 脚本枚举 9 噪声分组 | 0 | 仓库不提供成品 split | 脚本副本 `scratch\librivad_*` |
| LibriSpeech dev-clean+test-clean | `landed-integrity-ok`（已解压 flac） | 5,323 flac（dev 2,703 + test 2,620） | 80（dev 40 + test 40，交集 0） | — | 10.7913 h（dev 5.3878 + test 5.4035） | dev-clean / test-clean | `E:\SCI_Datasets\SMFTEO\LibriSpeech\LibriSpeech\` |
| wSPIRE | `pending-license`（审批后 `/api/email/wspire` 邮件发链接；API 仅返回制品名，无匿名直链） | 0 | 0 | — | 0 | — | `E:\SCI_Datasets\SMFTEO\wSPIRE\`（空占位） |
| AISHELL6-Whisper | `pending-license`（HF 直连 000；hf-mirror 403 gated；ModelScope 无镜像；官网 429） | 0 | 0 | — | 0 | test 子集未取 | `E:\SCI_Datasets\SMFTEO\AISHELL6-Whisper\`（空占位） |
| CHAINS | `blocked: LDC-license`（LDC2008S09，门禁/付费） | 0 | 0 | — | 0 | — | 未获取 |
| Whi-Spe | `not-present`（本地 0 文件；塞尔维亚语，10 spk，约 2 h） | 0 | 0 | — | 0 | — | 未获取 |
| wTIMIT | `blocked: wTIMIT-license`（LDC2010S02；无授权不碰，不绕过） | — | — | — | — | — | 未获取 |

## 2. 逐数据集记录

### 2.1 MS-SNSD（Microsoft Scalable Noisy Speech Dataset）— E4 第二语料 / 外部验证
- **来源**：GitHub `https://github.com/microsoft/MS-SNSD`（branch master）；归档 `https://codeload.github.com/microsoft/MS-SNSD/zip/refs/heads/master`。
- **抓取命令**（主机无 git，矩阵 P1 的 `git clone --depth 1` 不可用，降级为 codeload 仓库快照归档；文件内容与 clone 等价）：
  `curl.exe -L --retry 5 --retry-delay 3 --connect-timeout 20 --max-time 5400 -o data\_downloads\MS-SNSD_master.zip https://codeload.github.com/microsoft/MS-SNSD/zip/refs/heads/master`
- **落地实测**（解压到 `E:\SCI_Datasets\SMFTEO\MS-SNSD_full\MS-SNSD-master\`，soundfile header 扫描 `scratch\msnsnd_full_inv.json`）：
  - clean_train：23,075 wav / 68,511.210 s / 19.0309 h / 58 speakers（p234…p376）；
  - clean_test：1,100 wav / 13,103.592 s / 3.6399 h（说话人身份文件名不可辨）；
  - noise_train：128 wav / 11,845.863 s / 3.2905 h / 25 类；noise_test：51 wav / 2,371.854 s / 0.6588 h / 9 类；
  - 四 split 合计 24,354 wav / 95,832.519 s / 26.6201 h；另 20 个工具文件在 hitapps/Test_Triplets/Training_Files；磁盘 wav 总计 24,374。
- **采样率**：全部 split wav 实测 16000 Hz、单声道、0 读取错误。
- **噪声类型**：归一化后 noise_train 25 类、noise_test 9 类（清单见 `MS-SNSD_full\DATA_CARD.md`）；拼写变体 AirportAnnouncement→AirportAnnouncements、CafeTeria→Cafe、Washing→WasherDryer、Neighbor→NeighborSpeaking。
- **归档校验**：`MS-SNSD_master.zip` 2,445,984,453 B / 24,410 条目 / 24,374 wav；SHA-256 `361C40EBA8787B396AD442F9E350B058AE90D47074F3DA4242887413D806DDD1`；`testzip()` None；解压校验通过后归档已从 D 盘删除。
- **License**：代码 MIT；clean 语音 PTDB-TUG（ODbL）/ Edinburgh 56-speaker；噪声 Freesound CC0 / DEMAND CC BY-SA 3.0；整体 AS IS。
- **Citation**：Reddy, Beyrami, Pool, Cutler, Srinivasan, Gehrke, "A scalable noisy speech dataset and online subjective test framework," Proc. Interspeech 2019, pp.1816–1820。
- **进展**：`landed-integrity-ok`；E4 数据侧门槛（clean ≥2000 / speakers ≥20 / noise ≥8 / 校验通过）已满足。保留事项：clean_test 说话人互斥性须在划分阶段复核。

### 2.2 DEMAND — E3 真实噪声（17/17 环境，校验通过）
- **来源**：Zenodo record 1227121；API `https://zenodo.org/api/records/1227121`（经 `--resolve` 绕 DNS 污染）。17 个 16k 场景 zip。
- **命令**：`curl.exe -L --resolve zenodo.org:443:137.138.121.78 -o <scene>_16k.zip https://zenodo.org/records/1227121/files/<scene>_16k.zip?download=1`；编排脚本 `scratch\dl_demand_full.py`，日志 `scratch\demand_full_dl.log`；复核脚本 `scratch\verify_demand.py`，清单 `scratch\demand_verified.json`。
- **落地实测**：17 环境 ×16 通道 = **272 wav**，16000 Hz 单声道，每通道 300.004 s；逐包 size 与 Zenodo 一致、MD5 匹配、`testzip()` None，解压后每环境 16 wav、0 读取错误。17 场景：DKITCHEN, DLIVING, DWASHING, NFIELD, NPARK, NRIVER, OHALLWAY, OMEETING, OOFFICE, PCAFETER, PRESTO, PSTATION, SPSQUARE, STRAFFIC, TBUS, TCAR, TMETRO。逐场景字节/MD5 见 `E:\SCI_Datasets\SMFTEO\DEMAND\DATA_CARD.md`。
- **目录布局**：两种内层结构并存——嵌套 `<scene>_16k\<scene>\ch*.wav`（NPARK/OHALLWAY）与扁平 `<scene>\ch*.wav`（其余 15 场景）。
- **时长口径**：唯一环境 17 × 300.004 s = 1.4167 h；16 通道求和 272 × 300.004 s = 22.6670 h（通道求和，非独立录音时长）。
- **0 字节根因**：DNS 污染（exit 6），非重定向/UA/404。
- **限制**：本记录 16k 集为 17 环境（论文 "18 environments" 含未纳入本 16k 重采样集的场景）；环境数满足 E3 ≥8。详见卡片。

### 2.3 LibriVAD（HF `LibriVAD/LibriVAD`）— E4 P0，**成品 split 不可得**
- **结论**：仓库**不预置**生成好的 small/medium/large 音频；只含生成脚本 + 噪声包 + 强制对齐 + 评测模型。README 明示：`setup.py` 先下 LibriSpeech（train-clean-100/dev-clean/test-clean），初始 setup 约 **61 GB**；`create_LibriVAD.py small/medium/large` 成品分别约 **15 GB / 150 GB / 1.5 TB**。本机 D 盘约 27 GB，无法完成 setup 与生成。
- **已落地（可复现性资产，非成品数据）**：README、create_LibriVAD.py、setup.py、validate.py、requirements.txt、reset.sh、Scripts/ 10 个脚本 → `data\LibriVAD_small\`。
- **未下载的仓库制品**（匿名可达，记大小备用）：`Files/Noises.zip` 3,315,377,901 B（3.09 GiB）；`Files/Forced_alignments.zip` 74,056,772 B（70.6 MiB，曾落 46.1 MB 截断件，已删除）；评测模型 Best_models.zip 199.2 MB / final_models.zip 193.0 MB（checkpoint，非数据）。
- **合成参数（脚本口径）**：SNR 默认 -5/0/5/10/15/20 dB；9 类分组噪声 Babble/SSN/Domestic/Nature/Office/Public/Street/Transport/City；split train/val/test；帧级 VAD 标签由 create_labels.py + match_labels.py + 强制对齐生成。
- **License**：cc-by-nc-sa-4.0；language en。
- **Citation**：I. Stylianou, A.K. Sarkar, N. Dawalatabad, J. Glass, Z.-H. Tan, "LibriVAD: A scalable open dataset with deep learning benchmarks for Robust Voice Activity Detection," Computer Speech & Language vol.102, 2027（S0885230826001063）。
- **状态**：`blocked: generated-split-unavailable / disk-budget`。验收标准“≥5 GB + 帧级标签 + split/SNR/SSR 元数据”无法在本仓库匿名成品中满足；按降级矩阵转 P1 MS-SNSD、P2 构造 benchmark。

### 2.4 LibriSpeech dev-clean / test-clean — E4 P2 构造 benchmark 依赖
- **来源**：OpenSLR 12，`https://www.openslr.org/resources/12/dev-clean.tar.gz`（337,926,286 B）、`test-clean.tar.gz`（同源）。
- **命令**：`curl.exe -L -C - --retry 5 --retry-delay 3 -o <split>.tar.gz <url>`（OpenSLR 12 支持 206 Partial Content，可断点续传；脚本 `scratch\dl_librispeech_resume.ps1`，日志 `scratch\librispeech_dl.log`）。
- **落地实测**：`dev-clean.tar.gz` 337,926,286 B / 2,943 条目 / 2,703 flac / 40 spk / 5.3878 h；`test-clean.tar.gz` 346,663,984 B / 2,840 条目 / 2,620 flac / 40 spk / 5.4035 h；两包 gzip OK，**已解压**到 `E:\SCI_Datasets\SMFTEO\LibriSpeech\LibriSpeech\`；header 扫描 0 错误，dev/test 说话人交集 0，合计 5,323 flac / 80 spk / 10.7913 h。清单 `scratch\librispeech_inv.json`。
- **状态**：`landed-integrity-ok`。用于 P2 构造：与 DEMAND 噪声按 0/5/10/15 dB 混合，按语音段/静音/噪声打帧级标签；产出 `CONSTRUCTED_VAD_BENCHMARK.md`，明确标注“非 MS-SNSD 原始标签”。

### 2.5 wSPIRE — E5 P0，`pending-license`
- **门户**：`https://spire.ee.iisc.ac.in/src/wspire.php`；后端 `https://spiredatasets.ee.iisc.ac.in`（API 须带 Origin/Referer 头，否则 403 Missing origin information）。
- **实测**：`/api/wspire/stats`、`/api/datasets/wspire`、`/api/wspire/wspire_form` 带正确 Origin/Referer 返回 200；制品 `IISc_wSPIRE.tar.gz`，size 字段 "4.7"（GB）；**无匿名下载直链**。
- **许可流程**：须在表单提交 name / email / institute / country / purpose(Academic/Industry/…) / dataset_type=wspire，审批后邮件发送下载链接。本代理未代提交表单、未绕过授权。
- **事实（公开资料）**：88 speakers，5 设备（Zoom H6 XYH-6、Philips SHP1900/97、iPhone 7、Nokia 5.1、Motorola moto e5 plus），neutral+whisper 平行，44.1 kHz 录制后降采样 16 kHz，隔音室 IISc Bangalore，Indian English；英文 whisper 约 18 h。
- **注意**：HF `SpireLab/Whisper` 是印度语言 ASR 模型 checkpoint 仓库，**不是** wSPIRE 音频；legacy 9 个 Google Drive 链接不可达。
- **状态**：`pending-license`；E5 按矩阵转 P1 CHAINS（亦门禁）→ P2 AISHELL6（亦门禁）。

### 2.6 AISHELL6-Whisper — E5 P2 / E8，`pending-license`
- **HF dataset**：`SMIIP-lab/AISHELL6-Whisper`，gated；匿名 HEAD `test.tar.gz` → **403 Forbidden**（Content-Length 182）。
- **ModelScope**：检索 `AISHELL6` → TotalCount 0，无镜像。
- **官网**：`https://zutm.github.io/AISHELL6-Whisper/`；baseline `https://github.com/zutm/AISHELL6-Whisper_baseline`；平台 `https://aishelltech.com/aishell_6_Whisper`（429 限流，主机可达）。
- **仓库体积（tree 记录，未取）**：test.tar.gz 1873.1 MB；train.tar.gz 7549.4 MB；valid.tar.gz 1999.5 MB；metadata.tar.gz 1.3 MB。
- **事实（公开资料）**：167 speakers，普通话，30 h whisper + 30 h parallel normal，音视频，48 kHz 单声道 Neumann U87，121 人带 RGBD 视频，CC BY-NC-SA 4.0，诗歌文本；论文 arXiv 2509.23833。
- **状态**：`pending-license`（HF 登录接受条款，或走 AI-SHELL 平台申请）；仅 E8 跨语料备选，**不得**作 E5 主数据。

### 2.7 wTIMIT / Whi-Spe / CHAINS
- **wTIMIT（LDC2010S02 "WTIMIT 1.0"）**：LDC User Agreement 门禁；本地无、无授权 → `blocked: wTIMIT-license`；**禁止任何非授权途径**。注：LDC2010S02 为电话带宽 TIMIT 衍生；ASR 文献中 48 spk 平行耳语 wTIMIT（NUS 发行）为另一版本，本地同样未获取。
- **Whi-Spe**：本地 0 文件。塞尔维亚语，10 spk（5M/5F），50 词 ×10 遍 ×2 模式 = 5000 normal + 5000 whisper，约 2 h；只能作 E8 外部 zero-shot，不得作 E5 主数据。
- **CHAINS（LDC2008S09）**：LDC 门禁/付费 → `blocked: LDC-license`；English / Eastern Hiberno-English，36 spk，normal+whisper 配对。

## 3. 门禁与划分纪律
- speaker-independent 划分；test 绝不参与 α 选择与阈值校准；noise-only 校准段只来自 dev。
- 小样本不得冒充正式实验数据；E4 锁定门槛：clean ≥ 2,000 条、speakers ≥ 20、noise ≥ 8 类、校验通过（MS-SNSD 数据侧已满足，见 `DATA_INVENTORY.md` §1.1）。
- E0/E1/E2/E6/E7 合成线不依赖本代理；E3 现 DEMAND 5 环境续传中；E5/E8 在合法授权平行/第二耳语语料落地前保持 `blocked`。


## 4. 2026-11-21 第二轮：MUSAN 落地 / VCTK 预算核算 / E5 授权跟进（数据补齐与授权代理）

> 时间窗：2026-11-21 11:34–12:05（Asia/Shanghai）。边界不变：仅数据与授权，不跑检测实验、不产 AUC/EER；不删除已有数据集与旧卡片；不覆盖本日志 §1–§3 历史条目，本节为追加。
> 环境复核：Python 3.13.18，soundfile 0.14.0，scipy/numpy 可用；curl.exe 8.9.1；PowerShell 5.1。

### 4.0 磁盘核算（落地前后）

- 核算脚本 `scratch\disk_accounting.py`，结果 `scratch\disk_accounting.json`。
- 落地前实测合计 8,869,398,877 B（8.87 GB / 8.26 GiB），E 剩余 58.13 GiB。
- 落地 MUSAN 后实测合计 **10,304,145,464 B（10.30 GB / 9.60 GiB）**，E 剩余 **56.80 GiB**，距 18 GB 上限余量 7.70 GB；满足 ≤18 GB 与 ≥5 GB 下限。
- 分目录字节：DEMAND 4,378,472,835；LibriSpeech 1,412,393,862；MS-SNSD_full 3,071,433,691；MS-SNSD_pilot 7,098,536；MUSAN_noise 1,434,746,540；wSPIRE 0；AISHELL6-Whisper 0。

### 4.1 wSPIRE — `pending-license`（未代提交，待真实身份）

| 时间 | URL / 端点 | 方法 | HTTP / 错误原文 | 结论 |
|---|---|---|---|---|
| 11:36 | `https://spire.ee.iisc.ac.in/src/wspire.php` | GET | 200，56,028 B；页面 Download 段指向 `spiredatasets.ee.iisc.ac.in/wspirecorpus` | 门户可达，React SPA |
| 11:37 | `https://spiredatasets.ee.iisc.ac.in/wspirecorpus` | GET | 200，649 B（SPA 壳，`#root` 空） | 内容由 JS bundle 渲染 |
| 11:38 | `https://spiredatasets.ee.iisc.ac.in/static/js/main.f9662d98.js` | GET | 200，1,094,595 B | bundle 解析出端点与联系邮箱 |
| 11:38 | `/api/wspire/wspire_form`（带 Origin/Referer 头） | GET | 200，返回历史申请人登记数组（id 1–207；字段 name/email/institute/country/purpose/dataset_type/subdataset_type/download_link/timestamp） | 表单为公开登记式；含他人邮箱，属隐私字段，本盘点不转录 |
| 11:38 | `/api/email/wspire`（带 Origin/Referer 头） | GET | 404，body `Cannot GET /api/email/wspire` | 该路由仅接受 POST（bundle 内调用 email_wspire_url 端点发送 name/email） |
| 11:38 | bundle 字符串扫描 | — | 联系邮箱 `spirelab.ee@iisc.ac.in`；PI 页 `https://ee.iisc.ac.in/~prasantg/` | 官方联系人确认 |

- 提交流程（bundle 反推，未执行）：① `POST /api/wspire/wspire_form`，字段 name / email / institute / country / purpose / dataset_type=wspire / subdataset_type=wspire；② `POST /api/email/wspire`，body `{name, email}` 触发审批邮件；审批后邮件发 `IISc_wSPIRE.tar.gz` 链接。
- 合规动作：本代理无真实申请人身份与机构邮箱，**未 POST 表单、未伪造姓名/邮箱、未绕审批**。状态 `pending-license`，阻塞点 = 待项目负责人以真实身份提交；提交后须回填申请编号（登记 id）与回执邮件原文。
- 未重复无效探测：匿名 API 不再二次探测。

### 4.2 CHAINS（LDC2008S09）— `pending-license`（询价已核，未下单/未代购）

| 时间 | URL | 方法 | HTTP / 错误原文 | 结论 |
|---|---|---|---|---|
| 11:39 | `https://catalog.ldc.upenn.edu/LDC2008S09` | GET | 200，23,159 B；title `CHAracterizing INdividual Speakers (CHAINS)` | 目录页可达 |
| 11:39 | 页内 analytics 与价格表 | 解析 | `price=50.0 USD`；variant_id 6404；价格表 mm Member `$0.00` / nm Non-Member `$50.00` / rl Reduced-License `$50.00` / ec Extra Copy `$0.00` | 报价来源：LDC 目录页本体 |
| 11:39 | 下单端点 | 表单 | `POST /orders/populate`（hidden `authenticity_token`，需 LDC 账号 + 付费）；许可 `/license/ldc-non-members-agreement.pdf` | 渠道确认，未下单 |

- 事实：36 English / Eastern Hiberno-English speakers，两期六风格（solo / synchronous / retell / rsi / whisper / fast），含 whisper 风格； Neumann U87 棚录 + AKG C420 办公室头戴。
- 合规动作：无机构授权与付款渠道，**未提交订单、未找代购、未走非授权来源**。状态 `pending-license`；待机构授权后按 Non-Member / Reduced-License $50.00 采购。
- wTIMIT（LDC2010S02）：维持 `blocked: license`，无会员/授权不下载、不申请代购。

### 4.3 AISHELL6-Whisper — `pending-license`（三路入口各试一次，未提交申请）

| 时间 | 入口 | 方法 | HTTP / 错误原文 | 结论 |
|---|---|---|---|---|
| 11:44 | HF API `https://hf-mirror.com/api/datasets/SMIIP-lab/AISHELL6-Whisper` | GET | 200；`gated: "auto"`；cardData 申请表单：First Name* / Last Name* / Affiliation (Research organization)* / institutional Email* / license(CC BY-NC-SA 4.0) 勾选*；`extra_gated_heading: "Data Application"`，仅学术非商业 | gated 申请制，表单字段已记录 |
| 11:44 | HF 文件 `…/resolve/main/test.tar.gz` | HEAD | **403 Forbidden**（gated 未授权） | 匿名不可下载 |
| 11:45 | ModelScope API `…/api/v1/dolphin/datasets?Query=AISHELL6` | GET | 200，`Code:200, TotalCount:0, Data:[]` | 无镜像 |
| 11:46 | OpenDataLab `https://opendatalab.com/search?keyword=AISHELL6` | GET | 200（SPA 壳，670B 级 JS 渲染） | 网页壳可达，无内容 |
| 11:46 | OpenDataLab `https://opendatalab.com/api/v1/datasets?keyword=AISHELL6-Whisper` | GET | `404 page not found`；直链猜测 `/OpenDataLab/AISHELL6-Whisper` 亦为 SPA 200 壳 | 无 listing（平台仅有 AISHELL-3） |
| 11:48 | 官网 `https://aishelltech.com/aishell_6_Whisper` | GET | 200，670 B；wanwang 静态页 JS 壳（Head.js/Body.js 外部加载），HTML 内无匿名申请链接/邮箱 | 本次未复现 429，但壳内无可填表单 |
| 11:44 | 项目页 `https://zutm.github.io/AISHELL6-Whisper/` | GET | 200，30,796 B；Download 段仅链 HF | 官方分发入口 = HF gated |

- 合规动作：无 HF 账号与机构邮箱，**未提交 gated 申请、未勾选许可、未走非授权镜像**。状态 `pending-license`；待机构邮箱在 HF 完成 gated 审批后回填回执。
- 体量沿用历史记录：test 1,873,051,780 B / valid 1,999,533,689 B / train 7,549,395,050 B / metadata 1,303,382 B；167 spk，30h whisper + 30h normal，CC BY-NC-SA 4.0。

### 4.4 MUSAN noise 子集 — `landed-integrity-ok`

**体积预判（下载前）**

| 时间 | 探测 | 结果 |
|---|---|---|
| 11:34 | HEAD `https://www.openslr.org/resources/17/musan.tar.gz` | 200，Content-Length **11,086,114,085 B**（10.33 GiB，gzip，noise+music+speech 三段），Accept-Ranges bytes |
| 11:35 | 论文 arXiv:1510.08484v1 §2.3 | noise **929 files，约 6 h**；全库 16 kHz WAV；理论 PCM ≈ 6×3600×16000×2 ≈ 0.69 GB，预判 <3 GB 裁剪线 |
| 11:35 | Range 0–20 MB，CN 镜像 `openslr.magicdatatech.com` | exit 28（30.2 s），仅 262,144 B，≈0.008 MB/s |
| 11:36 | Range 0–10 MB，www.openslr.org / trmal.net / elda.org | 三站均 exit 28（10.2 s），0 B | OpenSLR 四镜像本机不可用 |
| 11:37 | HF 整包镜像 `huseinzol05/musan-mirror` API | 200，`musan.tar.gz` size 11,086,114,085 B（与 canonical 一致），`gated:false` | 同源核对用，未下载整包 |
| 11:42 | 整包镜像 Xet CDN Range 0–20 MB（hf-mirror resolve 302 → `cas-bridge.xethub.hf.co`） | 20,000,001 B / 14.3 s，**1.33 MB/s**；整包预估 ≈2.3 h，超 25 min 窗口，不可行 |
| 11:43 | HF 按文件镜像 `bilguun/musan-noise` API tree | 200，930 wav / **717,311,866 B**；free-sound 843 / sound-bible 87；保留 README/ANNOTATIONS/两份 LICENSE | 选定取件路径 |

**落地与核验**

- 下载脚本 `scratch\dl_musan_noise.py`（4 线程，单件 2 次重试，字节数对 tree 校验）；报告 `scratch\musan_dl_report.json`：**930 ok / 0 failed / 717,311,866 B**。
- 核验脚本 `scratch\verify_musan_noise.py`；统计 `scratch\musan_noise_stats.json`；清单 `E:\SCI_Datasets\SMFTEO\MUSAN_noise\SHA256SUMS.txt`（930 行，16k 工作集 SHA-256）。
- 实测：930 wav，0 header 错误；全部 16,000 Hz / 1 ch / PCM_16，**重采样 0 条**；总时长 **6.2263 h（22,414.7175 s）**；free-sound 843 / 5.9120 h / 681,097,792 B；sound-bible 87 / 0.3143 h / 36,214,074 B；16k 工作集 717,311,866 B。
- 目录：`raw\noise\...` 溯源件（含元数据/许可）+ `noise_musan_16k\{free-sound,sound-bible}\` 工作集；目录合计 1,434,746,540 B。
- 裁剪规则：未按类别抽样、未裁时长；music/speech 段直接不取；未触发 >3 GB 裁剪线。文件数口径差异：论文 929 / canonical README 932 / 实测 930，以实测为准，未补齐冒充。
- 许可：SLR17 CC BY 4.0；free-sound PD；sound-bible CC；LICENSE 原件保留于 `raw\`。

### 4.5 VCTK — `buffer-only`（预算已核，未下载）

| 时间 | 记录 | 数值 / 结论 |
|---|---|---|
| 11:39 | ds/2645（DOI 10.7488/ds/2645，handle 10283/3443）bundle API | `VCTK-Corpus-0.92.zip` **11,747,302,977 B（10.94 GiB）**；mic1 DPA 4035 + mic2 MKH 800；bundle README：录制 96 kHz/24-bit，发行降采样 48 kHz/16-bit；许可 CC BY 4.0 |
| 11:41 | ds/1994（DOI 10.7488/ds/1994）bundle API | `VCTK-Corpus.zip` **11,164,894,743 B（10.40 GiB）**；mic1 only；发行 48 kHz/16-bit；ODC-BY |
| 11:41 | 96 kHz 公开包核查 | 两版 README 均载明公开件已降 48 kHz/16-bit；**无公开 96 kHz 发行包** |
| 11:42 | 估算（非实测解压） | TFDS 报告双麦解压 38.86 GiB；mic2 单麦 48k ≈19.43 GiB（对半估算）；降 16k mono ≈6.48 GiB（×16/48 估算） |
| 11:42 | E4 满足度判定 | LibriSpeech 5,323 flac / 80 spk（dev 40 + test 40 交集 0）/ 10.7913 h，满足 ≥2,000 句 / ≥20 spk → **VCTK 不下载**，记 buffer-only；预算明细 `scratch\vctk_budget.json` |

- 若后续 E4 代理报 LibriSpeech 80 spk 不足：仅取 mic2、转 16 kHz mono 子集，单集 ≤2 GB，落地前复核 18 GB 余量。
