# DATA_INVENTORY — SM-FTEO 数据盘点（Phase 0/1，E 盘实测）

> 盘点时间：2026-11-21（实测复核）。数据根已迁到 **`E:\SCI_Datasets\SMFTEO\`**；D 盘 `data\` 仅留
> 代码/结果与 `MOVED_TO_E.md` 指针，旧 D 路径一律标 `moved-to-E`。
> 本地数字全部实测（soundfile header / tarfile / zipfile / 字节数 / MD5·SHA-256），不出现"待查"。
> 本盘点不复用 `11_Experiment_Track` 的任何旧 Track A/B/KL 结果。
> 预算硬约束：E 盘数据集总量 ≤ 18 GB；任一时刻 E 剩余 ≥ 5 GB；单数据集 > 8 GB 先上报。
> 2026-11-21 第二轮实测：E 数据集合计 **10,304,145,464 B（10.30 GB / 9.60 GiB）**，其中 DEMAND 4.38 GB、LibriSpeech 1.41 GB、MS-SNSD_full 3.07 GB、pilot 0.007 GB、MUSAN_noise 1.43 GB（wav 717,311,866 B 两份副本 + 元数据/卡片）；E 剩余 **56.80 GiB**，满足 ≤18 GB 与 ≥5 GB 下限；距 18 GB 上限余量 7.70 GB。

## 1. 目标数据集状态总表（E 盘实测）

字段：status | n_utterances | n_speakers | n_noise_types | duration_hours | split

| 数据集 | status | n_utterances | n_speakers | n_noise_types | duration_hours | split / 路径 |
|---|---|---|---|---|---|---|
| MS-SNSD 全量 | `landed-integrity-ok` · **E4: ready（数据侧）** | 24,175 条唯一 clean utterance（train 23,075 + test 1,100；stem 去重 0 重复、train/test 交集 0）；另 noise 179 wav、20 工具文件，磁盘 24,374 wav | clean_train 58；clean_test 说话人文件名不可辨 | 论文规范 14 类均有对应；磁盘细粒度前缀 train 25 / test 9 | clean 22.6708 h；四 split 26.6201 h（95,832.519 s） | `E:\SCI_Datasets\SMFTEO\MS-SNSD_full\MS-SNSD-master\`（clean_train/clean_test/noise_train/noise_test） |
| MS-SNSD pilot | `pilot-only`（n_small，**不得进正式表**） | 10 wav（5 clean + 5 noise） | 1 可识别（p234；clean_test 不可辨） | 2（AirConditioner, Babble） | 0.0616 h | `E:\SCI_Datasets\SMFTEO\MS-SNSD_pilot\` |
| DEMAND | `landed-integrity-ok`（17/17 环境，逐包 size+MD5+testzip 通过） | 272 通道 wav（17 环境 ×16 通道） | n/a（环境噪声） | 17 环境 | 唯一环境 1.4167 h；通道求和 22.6670 h | `E:\SCI_Datasets\SMFTEO\DEMAND\` |
| LibriSpeech dev/test-clean | `landed-integrity-ok`（已解压 flac，header 0 错误） | 5,323 flac（dev 2,703 + test 2,620） | 80（dev 40 + test 40，交集 0） | n/a（正常语音对照/构造源） | 10.7913 h（dev 5.3878 + test 5.4035） | `E:\SCI_Datasets\SMFTEO\LibriSpeech\LibriSpeech\` |
| MUSAN noise 子集 | `landed-integrity-ok`（noise 段；930 wav header 0 错误，全部 16 kHz mono PCM_16） | 930 wav | n/a（噪声集） | 2 来源批次（free-sound 843 / sound-bible 87）；技术+环境噪声 | 6.2263 h（22,414.7175 s） | `E:\SCI_Datasets\SMFTEO\MUSAN_noise\`（`raw\` 溯源件 + `noise_musan_16k\` 工作集）；卡片 `MUSAN_noise\DATA_CARD.md` |
| VCTK 0.92/0.80 | `buffer-only`（预算已核，按 ≤18 GB 约束**暂不落地**；E4 由 LibriSpeech 80 spk 构造，无需 VCTK） | 0（未下载） | 0（原库 110 spk） | n/a | 0 | 无本地划分；预算见 §2.9 与 `scratch\vctk_budget.json` |
| wSPIRE | `pending-license`（表单 POST `/api/wspire/wspire_form` 后触发 `/api/email/wspire`；联系邮箱 spirelab.ee@iisc.ac.in；需真实身份/机构邮箱，本代理未代提交、未伪造） | 0 | 0（原库 88 spk / 5 设备 / Indian English） | n/a | 0 | `E:\SCI_Datasets\SMFTEO\wSPIRE\`（空占位）；探针回执见 `DATA_ACQUISITION_LOG.md` §4.1 |
| AISHELL6-Whisper | `pending-license`（HF `gated: auto` 申请制；hf-mirror 文件 HEAD 403；ModelScope TotalCount 0；OpenDataLab 无 listing；aishelltech 为 JS 壳 200 无匿名表单） | 0 | 0（原库 167 spk / 普通话） | n/a | 0 | `E:\SCI_Datasets\SMFTEO\AISHELL6-Whisper\`（空占位）；探针回执见 `DATA_ACQUISITION_LOG.md` §4.3 |
| wTIMIT（耳语，Lim 2011） | `blocked: wTIMIT-license` | 0 | 0（原语料约 48 人） | n/a | 0 | 无本地划分；E5 主数据，阻塞 |
| TIMIT（正常对照，LDC93S1） | `blocked: dataset-unavailable` | 0 | 0 | n/a | 0 | 无本地划分；E5 正常语音对照，阻塞 |
| CHAINS（LDC2008S09） | `pending-license`（LDC 目录页询价已核：Non-Member $50.00 / Reduced-License $50.00 / Member $0.00；下单走 catalog `/orders/populate`，需账号+付费；本代理未下单、未代购） | 0 | 0（36 spk，含 whisper 风格） | n/a | 0 | 门禁，未获取；探针回执见 `DATA_ACQUISITION_LOG.md` §4.2 |
| Whi-Spe | `blocked: dataset-unavailable` | 0（原库 ≈5000 words / 10 spk / 2 h） | 10（5F/5M） | n/a | 0 | 仅 E8 外部 zero-shot 候选，**不得**当 E5 主数据 |
| LibriVAD-small | `unavailable: 仓库不预置成品音频` | 0 | n/a | n/a | 0 | 仅脚本/对齐/模型；setup≈61 GB、成品 15/150/1500 GB；本机缺 LibriSpeech 源且管线未跑，成品 split 不可得。脚本副本在 `scratch\librivad_*` |

### 1.1 E4 / E5 / E8 ready 判定（数据侧）

| 门 | 判定线 | 当前实测 | 结论 |
|---|---|---|---|
| E4 | clean ≥ 2,000；speakers ≥ 20；noise ≥ 8 类；校验通过 | clean 24,175 唯一 utterance；train 58 spk；论文规范 14 类噪声均有磁盘对应（细粒度前缀 train 25 / test 9）；testzip None，24,354 split wav header 0 错误，16 kHz mono，stem 去重 0 重复、train/test 交集 0。P2 构造 benchmark 语音源 LibriSpeech 5,323 flac / 80 spk（dev 40 + test 40 交集 0），满足 ≥2,000 句 / ≥20 spk；VCTK 核为 buffer-only，不落地 | **E4: ready（数据侧）**；保留事项：clean_test 说话人身份未标注，train/test 说话人互斥性须在划分阶段按 speaker-independent 规则复核；test 不得参与 α 选择与阈值校准 |
| E5 | ≥ 30 speakers 平行对且配对校验通过 | 全部平行语料（wTIMIT/wSPIRE/AISHELL6/CHAINS/TIMIT）门禁，0 合法平行对 | **blocked** |
| E8 | 第二语料 test ≥ 1,000 条 | 无第二耳语语料（Whi-Spe 申请制、不可得） | **blocked** |
| E3 | ≥ 8 环境 | DEMAND 17/17 环境解压校验通过，272 通道 wav | **环境数满足（17 ≥ 8）**；E3 正式跨噪声结论以实验结果为准 |

### 1.2 实验目录实测状态（2026-11-21 07:45，磁盘核验）

| 实验 | 目录 | 实测状态 | 正式 run |
|---|---|---|---|
| E0 | `experiments\E0\` | done（帧级 gate FAIL，负结果已审计） | `run_20261121_035618`（20 seeds） |
| E1 | `experiments\E1\` | done（全量 20 seeds，400 格） | `run_full_20261121_040555` |
| E2 | `experiments\E2\` | done (partial)：white 20/20、butterworth 2/20、pink/two_band not-run | `run_full_20261121_065854` |
| E3 | `experiments\E3\` | done：PASS_WITH_BOUNDARY（20 seeds × 4×4 × 3 SNR） | `run_full_20261121_052853` |
| E4 | `experiments\E4\` | done (partial)：探索性 tie，10 seeds × 60 句 × 5 SNR × 9 噪声 | `run_full_20261121_065830` |
| E5 | `experiments\E5\` | blocked：all-parallel-corpora-gated | `run_20261121_0656`（探针） |
| E6 | `experiments\E6\` | done (partial)：white 20 seeds、butterworth 5 seeds；pink/two_band not-run | `run_partial_20261121_065904` |
| E7 | `experiments\E7\` | done：RTF 0.0153、params 0、mem 192 MB | `run_full_20261121_053552` + `run_real_20261121_060156` |
| E8 | `experiments\E8\` | done (partial)：noise-domain shift（非 whisper 跨语料） | `E8\run_*`（见 REPORT） |

> 上表为磁盘实测；正式判定以各自 `REPORT.md` 与结果 JSON 为准。

## 2. 逐数据集核查记录（E 盘实测）

### 2.1 MS-SNSD 全量 — `E:\SCI_Datasets\SMFTEO\MS-SNSD_full\`（`landed-integrity-ok`，E4 ready）

卡片：`E:\SCI_Datasets\SMFTEO\MS-SNSD_full\DATA_CARD.md`；扫描清单：`scratch\msnsnd_full_inv.json`、`scratch\msnsnd_real_stats.json`。

- **去重口径**：仓库只持久化干净语音 + 噪声；SNR 混合件由 `noisyspeech_synthesizer.py` 运行时合成，归档内无混合副本。按文件名 stem 去重：clean_train 23,075 唯一、clean_test 1,100 唯一，**clean 合计 24,175 条唯一 utterance**，train/test stem 交集 0。

| split | n_wav | 唯一 stem | 时长 (s) | 时长 (h) | 采样率 | 声道 | 说话人 / 噪声类 |
|---|---:|---:|---:|---:|---|---|---|
| clean_train | 23,075 | 23,075 | 68,511.210 | 19.0309 | 16000 | 1 | 58 speakers（p234…p376） |
| clean_test | 1,100 | 1,100 | 13,103.592 | 3.6399 | 16000 | 1 | 说话人身份文件名不可辨 |
| noise_train | 128 | 128 | 11,845.863 | 3.2905 | 16000 | 1 | 25 细粒度前缀 |
| noise_test | 51 | 51 | 2,371.854 | 0.6588 | 16000 | 1 | 9 细粒度前缀 |
| **clean 合计** | **24,175** | **24,175** | **81,614.802** | **22.6708** | 16000 | 1 | — |
| **四 split 合计** | **24,354** | — | **95,832.519** | **26.6201** | 16000 | 1 | — |

- 另有 20 个 wav 在 `hitapps/`、`Test_Triplets/`、`Training_Files/`（主观测试/工具文件），不计入四 split；归档 wav 总数 24,374，与磁盘一致。
- **噪声**：论文 arXiv:1909.08050 规范 14 类（air conditioner / announcements / appliances washer-dryer / car noise / copy machine / door shutting / eating munching / multi-talker babble / neighbor speaking / squeaky chair / traffic / road-transport / typing / vacuum cleaner）在磁盘均有对应前缀；磁盘细粒度前缀并集 25 个：AirConditioner, AirportAnnouncements, Babble, Bus, Cafe, Car, CopyMachine, Field, Hallway, Kitchen, LivingRoom, Metro, Munching, NeighborSpeaking, Office, Park, Restaurant, ShuttingDoor, Square, SqueakyChair, Station, Traffic, Typing, VacuumCleaner, WasherDryer。noise_train 25 / noise_test 9。
- 归档校验：`MS-SNSD_master.zip` 2,445,984,453 B；24,410 条目；24,374 wav；SHA-256 `361C40EBA8787B396AD442F9E350B058AE90D47074F3DA4242887413D806DDD1`；`zipfile.testzip()` 返回 `None`。归档在解压校验通过后从 D 盘删除以释放空间。
- 来源：GitHub `https://github.com/microsoft/MS-SNSD`；归档 `codeload.github.com/.../zip/refs/heads/master`；API tree 实时核对 `truncated=False`。
- License：代码 MIT；clean 语音 PTDB-TUG（ODbL）/ Edinburgh 56-speaker；噪声 Freesound CC0 / DEMAND CC BY-SA 3.0；整体 AS IS。
- Citation：Reddy et al., "A scalable noisy speech dataset and online subjective test framework," Interspeech 2019, pp.1816–1820。
- 限制：干净语音 + 环境噪声语料，**不是平行耳语语料**，不满足 E5/E8。

### 2.2 MS-SNSD pilot — `E:\SCI_Datasets\SMFTEO\MS-SNSD_pilot\`（`pilot-only`, n_small）

- 10 wav，7,098,489 B（含卡片/manifest），16 kHz 单声道 PCM；0.0616 h（221.686 s）；清单 `_subset_manifest.json`（manifest 内 `ms` 字段与 header 实测不符，以 soundfile header 为准）。
- 状态：**只够 pilot**；E4 正式表不得引用本目录。全量见 §2.1。

### 2.3 DEMAND — `E:\SCI_Datasets\SMFTEO\DEMAND\`（`landed-integrity-ok`，17/17 环境）

卡片：`E:\SCI_Datasets\SMFTEO\DEMAND\DATA_CARD.md`；清单：`scratch\demand_verified.json`、`scratch\zenodo_1227121.json`。

- 来源：Zenodo record 1227121，DOI `10.5281/zenodo.1227121`；17 个 16k 场景 zip；许可 cc-by-4.0（record 元数据）。
- 实测：17 环境 ×16 通道 = **272 wav**，16 kHz 单声道，每通道 300.004 s / 9,600,172 B；逐包 size 与 Zenodo 一致、MD5 匹配、`testzip()` None，解压后每环境 16 wav、0 读取错误。
- 17 场景：DKITCHEN, DLIVING, DWASHING, NFIELD, NPARK, NRIVER, OHALLWAY, OMEETING, OOFFICE, PCAFETER, PRESTO, PSTATION, SPSQUARE, STRAFFIC, TBUS, TCAR, TMETRO（逐场景字节/MD5 见卡片表）。
- 目录布局：嵌套 `<scene>_16k\<scene>\ch*.wav`（NPARK、OHALLWAY）；扁平 `<scene>\ch*.wav`（其余 15 场景）。
- 时长口径：唯一环境 17 × 300.004 s = 1.4167 h；16 通道求和 272 × 300.004 s = 22.6670 h（通道求和，勿当作独立录音时长）。
- 目录占用 4,378,472,835 B（含 zip、wav、`DEMAND.pdf`、`scripts.zip`）。
- 网络备注：本机默认 DNS 将 `zenodo.org` 污染解析为 `0.0.0.0`（curl exit 6）；绕过方式为公共 DNS 解析真实 IP 后 `curl --resolve zenodo.org:443:<IP>`。
- 限制：本记录 16k 集为 17 环境（论文标题 "18 environments" 含未纳入本 16k 重采样集的场景）；噪声为环境录音，非平行语音，不得用作 E5/E8。

### 2.4 LibriSpeech dev/test-clean — `E:\SCI_Datasets\SMFTEO\LibriSpeech\`（`landed-integrity-ok`，已解压）

卡片：`E:\SCI_Datasets\SMFTEO\LibriSpeech\DATA_CARD.md`；清单：`scratch\librispeech_inv.json`。

| split | n_flac | n_speakers | 时长 (h) | 采样率 | 声道 | 错误 |
|---|---:|---:|---:|---|---|---:|
| dev-clean | 2,703 | 40 | 5.3878 | 16000 | 1 | 0 |
| test-clean | 2,620 | 40 | 5.4035 | 16000 | 1 | 0 |
| **合计** | **5,323** | **80（dev/test 交集 0）** | **10.7913** | 16000 | 1 | 0 |

| 归档 | 字节 | 条目 | flac | gzip 校验 |
|---|---:|---:|---:|---|
| `dev-clean.tar.gz` | 337,926,286 | 2,943 | 2,703 | 解压完整性 OK |
| `test-clean.tar.gz` | 346,663,984 | 2,840 | 2,620 | 解压完整性 OK |

- 来源：OpenSLR 12（`https://www.openslr.org/12`）；支持 206 Partial Content，可 `curl -C -` 续传。解压根 `E:\SCI_Datasets\SMFTEO\LibriSpeech\LibriSpeech\<split>\<speaker>\<chapter>\<utt>.flac`。
- 用途：E4 P2 构造 VAD benchmark 的正常语音源（与 DEMAND 噪声按 0/5/10/15 dB 混合，打帧级语音/静音/噪声标签；产物须标注"非 MS-SNSD 原始标签"）。dev/test 说话人交集 0，符合 speaker-independent 要求。

### 2.5 wSPIRE — `E:\SCI_Datasets\SMFTEO\wSPIRE\`（`pending-license`）

- 门户 `https://spire.ee.iisc.ac.in/src/wspire.php`；后端 `https://spiredatasets.ee.iisc.ac.in`（API 须带 Origin/Referer，否则 403 Missing origin information）；制品 `IISc_wSPIRE.tar.gz` ≈ 4.7 GB；88 speakers、5 设备（Zoom H6 XYH-6、Philips SHP1900/97、iPhone 7、Nokia 5.1、Motorola moto e5 plus）、Indian English、neutral+whisper 平行、44.1k 录制降 16k，英文 whisper 约 18h。
- 2026-11-21 复核：`/api/datasets/wspire` 仅返回 `dataset_name=IISc_wSPIRE.tar.gz`、`size="4.7"`、`duration_sec=38`，**无下载 URL 字段**；前端 bundle 中制品名仅作文案展示，无 `window.open`/静态文件路由；审批后经 `/api/email/wspire` 邮件发链接，**无匿名直链**。HF `SpireLab/Whisper` 是 ASR 模型 checkpoint，**不是** wSPIRE 音频。
- 2026-11-21 第二轮授权跟进：前端 bundle 解析出提交流程——先 `POST /api/wspire/wspire_form`（字段 name / email / institute / country / purpose / dataset_type=wspire / subdataset_type=wspire），再 `POST /api/email/wspire`（{name, email}）触发审批邮件；公开联系邮箱 **spirelab.ee@iisc.ac.in**（PI: Prasanta Kumar Ghosh, `https://ee.iisc.ac.in/~prasantg/`）。`GET /api/wspire/wspire_form` 返回历史申请人登记（含他人邮箱，本盘点不转录隐私字段）；`GET /api/email/wspire` → `Cannot GET`（该路由仅接受 POST）。**本代理无真实申请人身份/机构邮箱，未代提交、未伪造**；状态 `pending-license`，待项目负责人以真实身份提交表单后回执编号回填。探针明细见 `DATA_ACQUISITION_LOG.md` §4.1。

### 2.6 AISHELL6-Whisper — `E:\SCI_Datasets\SMFTEO\AISHELL6-Whisper\`（`pending-license`）

- 2026-11-21 三路复核：HF 直连 `huggingface.co` 匿名 resolve → `000`（不可达）；`hf-mirror.com` resolve → `403`（gated）；ModelScope 检索 → `404`/无镜像；平台 `https://aishelltech.com/aishell_6_Whisper`（429 限流）；项目页 `https://zutm.github.io/AISHELL6-Whisper/`；baseline `https://github.com/zutm/AISHELL6-Whisper_baseline`。
- 体量：test.tar.gz 1,873,051,780 B、valid 1,999,533,689 B、train 7,549,395,050 B、metadata 1,303,382 B；167 speakers、普通话、30h whisper + 30h normal、48 kHz Neumann U87、CC BY-NC-SA 4.0、arXiv 2509.23833。
- 2026-11-21 第二轮授权跟进：HF API 元数据 `gated: "auto"`，gated 申请表单字段 = First Name / Last Name / Affiliation (Research organization) / institutional Email / license 同意勾选（仅学术非商业用途，须机构邮箱）；hf-mirror 文件 HEAD `test.tar.gz` → **403**；ModelScope API `TotalCount: 0`；OpenDataLab 搜索页为 SPA 壳（HTTP 200），数据集 API `404 page not found`，无 AISHELL6 listing（仅有 AISHELL-3）；aishelltech 页面为 wanwang JS 壳（HTTP 200），HTML 内无匿名申请链接/表单。**未提交申请**（需 HF 账号 + 机构邮箱 + 许可勾选，本代理无真实身份）；状态 `pending-license`。探针明细见 `DATA_ACQUISITION_LOG.md` §4.3。
- 未获授权前 E8 保持 blocked；不得走非授权镜像。

### 2.7 wTIMIT / TIMIT / CHAINS / Whi-Spe — 门禁（同 §1 总表）

- wTIMIT（Lim 2011 耳语）：IDEALS 仅挂论文 PDF，音频未公开附挂；LDC `LDC2010S02` "WTIMIT" 是 3G AMR 宽带传输语料，**不是**耳语 wTIMIT。TIMIT `LDC93S1`、CHAINS `LDC2008S09` 均 LDC 会员/付费授权，本地无副本。**wTIMIT 无 LDC 会员/授权不下载、不申请代购**，仅标 `blocked: license`。
- CHAINS（`LDC2008S09`）2026-11-21 第二轮询价：LDC 目录页 `https://catalog.ldc.upenn.edu/LDC2008S09` 可达（HTTP 200），analytics 记录 `price=50.0 USD`；价格表 Member $0.00 / Non-Member $50.00 / Reduced-License $50.00 / Extra Copy $0.00；下单表单 `POST /orders/populate`（variant_id 6404，需 LDC 账号 + 付费）；许可 `ldc-non-members-agreement.pdf`。36 speakers，六种风格含 whisper/rsi/fast。**本代理未下单、未代购**；状态 `pending-license`，待机构授权后采购。探针明细见 `DATA_ACQUISITION_LOG.md` §4.2。
- Whi-Spe：作者申请制（University of Banja Luka）；GitHub `jovan81etf/whisper` 仅含 DBtest 测试集与代码，不含本体；仅 E8 zero-shot 候选。

### 2.8 MUSAN noise 子集 — `E:\SCI_Datasets\SMFTEO\MUSAN_noise\`（`landed-integrity-ok`，E3/E4 增补）

卡片：`E:\SCI_Datasets\SMFTEO\MUSAN_noise\DATA_CARD.md`；清单：`SHA256SUMS.txt`；统计 `scratch\musan_noise_stats.json`；下载报告 `scratch\musan_dl_report.json`；脚本 `scratch\dl_musan_noise.py`、`scratch\verify_musan_noise.py`。

| 指标 | 实测值 |
|---|---:|
| n_files（wav） | 930（free-sound 843 + sound-bible 87） |
| n_speakers | n/a（噪声集） |
| n_noise_types | 2 来源批次；技术噪声 + 环境噪声（README 口径） |
| 时长 | 6.2263 h（22,414.7175 s） |
| 原始 wav 字节 | 717,311,866 B |
| 16k 工作集字节 | 717,311,866 B |
| 目录合计字节 | 1,434,746,540 B（两份 wav 副本 + 元数据/许可/卡片） |
| 采样率/声道/位深 | 16,000 Hz / 1 ch / PCM_16（930/930，0 重采样，0 header 错误） |

- 来源：canonical OpenSLR SLR17 `https://www.openslr.org/17/`（整包 musan.tar.gz 11,086,114,085 B，含 noise+music+speech）；本机全部 OpenSLR 镜像 Range 探测 0 字节/近 0 速率（exit 28），改用 HF 按文件镜像 `bilguun/musan-noise`（经 hf-mirror.com）取件；同源整包镜像 `huseinzol05/musan-mirror` 仅作体积核对。许可 CC BY 4.0；free-sound PD、sound-bible CC，LICENSE 原件保留于 `raw\`。
- 裁剪规则：未按类别抽样、未裁时长；music/speech 段直接不取；未触发 >3 GB 裁剪线（wav 0.717 GB）。文件数口径差异：论文 929 / canonical README 932 / 实测 930，以实测为准。
- 用途：E3/E4 噪声多样性增补，**不得替换** MS-SNSD 噪声，不作 E5/E8 平行语料。

### 2.9 VCTK — `buffer-only`（预算已核，暂不落地）

预算记录：`scratch\vctk_budget.json`。E4 speaker-independent benchmark 由 LibriSpeech 80 spk / 5,323 句构造（dev/test 互斥），满足 ≥2,000 句 / ≥20 spk，**VCTK 不下载**。

| 版本 | 归档 | 压缩字节 | 口径 | 解压体积 | 许可 |
|---|---|---:|---|---|---|
| 0.92（ds/2645, handle 10283/3443） | VCTK-Corpus-0.92.zip | 11,747,302,977 B（10.94 GiB） | mic1 DPA 4035 + mic2 MKH 800；公开发行 48 kHz/16-bit（录制 96 kHz/24-bit，发行前降采样） | TFDS 报告双麦合计 38.86 GiB；mic2 单麦 48k 解压 ≈19.43 GiB（估算），降 16k mono ≈6.48 GiB（估算） | CC BY 4.0 |
| 0.80 旧版（ds/1994） | VCTK-Corpus.zip | 11,164,894,743 B（10.40 GiB） | mic1 DPA 4035；发行 48 kHz/16-bit | 未单独核解压体积 | ODC-BY（bundle 内 LICENSE） |

- **无公开 96 kHz 发行包**：两版 bundle README 均载明公开件已降采样至 48 kHz/16-bit；96 kHz/24-bit 仅为录制原始格式，未公开发行。
- 若后续 E4 代理报 LibriSpeech 80 spk 不足：仅取 mic2、转 16 kHz mono 子集，单集 ≤2 GB；落地前须复核 18 GB 总量余量。

## 3. D 盘旧路径（moved-to-E）

| 原 D 路径 | 现状 | 现 E 路径 |
|---|---|---|
| `data\MS-SNSD\`（pilot 10 wav） | `moved-to-E` | `E:\SCI_Datasets\SMFTEO\MS-SNSD_pilot\` |
| `data\DEMAND\`（2 环境） | `moved-to-E` | `E:\SCI_Datasets\SMFTEO\DEMAND\` |
| `data\_downloads\MS-SNSD_master.zip` | 已删（解压校验通过、SHA-256 已记录于 §2.1） | 解压于 `E:\SCI_Datasets\SMFTEO\MS-SNSD_full\` |
| `data\_downloads\dev-clean.tar.gz` | `moved-to-E` | `E:\SCI_Datasets\SMFTEO\LibriSpeech\dev-clean.tar.gz` |
| `data\_downloads\test-clean.tar.gz` | `moved-to-E` | `E:\SCI_Datasets\SMFTEO\LibriSpeech\test-clean.tar.gz` |
| `data\LibriVAD_small\` | 已删（成品不可得；脚本副本在 `scratch\librivad_*`） | — |
| `data\wSPIRE\`、`data\AISHELL6-Whisper\` | `moved-to-E`（空占位） | `E:\SCI_Datasets\SMFTEO\wSPIRE\`、`...\AISHELL6-Whisper\` |
| `data\MS-SNSD_full\`（空目录） | `moved-to-E` | `E:\SCI_Datasets\SMFTEO\MS-SNSD_full\` |

指针文件：`D:\SCI_Agent_Workspace\12_SMFTEO_Proof\data\MOVED_TO_E.md`。

## 4. 阻塞点与下一步（交数据获取代理 / Phase 1）

1. **E4 数据侧 ready**：MS-SNSD 全量已落地并通过校验；划分阶段须复核 train/test 说话人互斥，test 不参与 α 选择与阈值校准。
2. DEMAND：17/17 环境已落地并通过 size+MD5+testzip 校验（272 wav）；E3 环境数满足 ≥8。
3. LibriSpeech：dev/test-clean 已解压为 5,323 flac（80 spk，dev/test 交集 0，10.7913 h）；供 E4 P2 构造 benchmark。
4. wSPIRE / CHAINS / AISHELL6-Whisper：均 `pending-license`。wSPIRE 表单端点与联系邮箱已定位，待真实身份提交；CHAINS 待机构授权后按 Non-Member $50.00 采购；AISHELL6 待 HF 账号 + 机构邮箱过 gated 申请。未获批前 E5/E8 保持 blocked；不得走非授权镜像或伪造表单绕过。
5. wTIMIT / TIMIT / Whi-Spe：授权或申请门禁，保持 blocked；wTIMIT 不代购。
6. MUSAN noise 已落地（930 wav / 6.2263 h / 0.717 GB wav），作 E3/E4 增补；VCTK 为 buffer-only，预算已核未下载。备选语料落地前必须先写 `DATASET_SUBSTITUTION.md` 并经 Organizer 批准，不得直接顶替 wTIMIT / MS-SNSD / DEMAND。
7. 实验目录进度以 §1.2 磁盘实测为准；E0/E1/E2 已建，E3–E8 目录未建，未建目录不得声称已有结果。
