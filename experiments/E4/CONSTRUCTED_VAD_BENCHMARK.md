# E4 v2 — Constructed Speaker-Independent Frame-Level VAD Benchmark

> 协议版本：`protocol_version="v2"`（RERUN_PROTOCOL_v2.md）。
> 本文件定义 v2 benchmark 的数据、划分、标签、检测器与指标口径；旧 run
> `run_full_20261121_065830`（60 句、utterance-level、speaker 不可辨的 tie 结果）
> 原样保留，本 benchmark 不回调、不改写其任何数字。
> 生成时间：2026-11-21（UTC+8）；harness：`run_e4_v2.py`。

## 1. 数据来源与许可（read-only E 盘）

| 角色 | 数据集 | 路径 | 许可 / 来源 |
|---|---|---|---|
| 语音（校准 split） | LibriSpeech **dev-clean** | `E:\SCI_Datasets\SMFTEO\LibriSpeech\LibriSpeech\dev-clean\` | OpenSLR 12，CC-BY-4.0；16 kHz mono FLAC |
| 语音（评估 split） | LibriSpeech **test-clean** | `E:\SCI_Datasets\SMFTEO\LibriSpeech\LibriSpeech\test-clean\` | 同上 |
| 噪声主池 | MS-SNSD `noise_train` | `E:\SCI_Datasets\SMFTEO\MS-SNSD_full\MS-SNSD-master\noise_train\` | 代码 MIT；噪声 Freesound CC0 / DEMAND CC BY-SA 3.0；Reddy et al., Interspeech 2019, arXiv:1909.08050 |
| 噪声增补 | DEMAND（映射场景 ch01–ch04） | `E:\SCI_Datasets\SMFTEO\DEMAND\` | Zenodo 1227121，cc-by-4.0；16 kHz mono WAV，每通道 300.004 s |
| 噪声增补（未纳入 14 类，仅登记） | DEMAND 11 个未映射场景 | 同上 | 同上；manifest `demand_unmapped` 登记通道数，v2 不参与混合 |

MUSAN noise 子集（`MUSAN_noise\raw\noise`，930 wav / 16 kHz）在落盘核查时
16 k 转码目录为空；按 RERUN_PROTOCOL_v2.md §7，MUSAN 仅作增补，v2 不等待、
不混入，manifest 中登记为 `not-used (supplement available)`。

## 2. 说话人划分（speaker-disjoint，脚本实测交集为空）

- **dev-clean：40 spk / 2,703 flac** —— 仅用于选阶 α_D* / α_SNR*、偏置 B̂、
  零假设标准差 σ̂₀ 与阈值 τ 校准；不进入任何评估指标。
- **test-clean：40 spk / 2,620 flac** —— 仅用于评估；不参与选阶、不参与
  B̂/σ̂₀/τ 估计、不参与噪声电平标定。
- **交集证明**：`build_inventory()` 取两 split 顶层说话人目录名集合求交，
  实测 `n_speaker_intersection = 0`（断言 `==0`，非 0 即抛错中止）。
  清单写入 run 目录 `inventory.json`（含逐 spk 句数、逐噪声类文件清单）。
- 说话人 ID 即目录名（`<spk>-<chapter>-<utt>.flac`），评估侧 speaker 身份
  可辨，cluster bootstrap 以 utterance 为簇、speaker 字段随记录留存。

### 2.1 规模目标与降级规则

- 目标：test **≥ 2,000 句 / 40 spk / 14 噪声类 × 5 SNR（−5, 0, 5, 10, 15 dB）**。
- 时间盒 ≤180 min；先跑 pilot（200 句 × 3 SNR）实测单格耗时再定全量网格。
- 若单格耗时过高，按协议降级：**先保 2,000 句 × 14 噪声 × 3 SNR
  （−5, 0, 10 dB）**；被跳过的 SNR 格在 REPORT 与 manifest `not_run` 中
  如实登记。**不得降句数、不得降 speaker 数。**

## 3. 噪声类与 SNR

### 3.1 14 个规范噪声类（MS-SNSD 论文 14 类口径）

| # | canonical class | MS-SNSD 前缀 | DEMAND 映射场景 |
|---:|---|---|---|
| 1 | air_conditioner | AirConditioner | — |
| 2 | announcements | AirportAnnouncement(s) | — |
| 3 | appliance_washer_dryer | WasherDryer, Washing | DWASHING |
| 4 | car_noise | Car | TCAR |
| 5 | copy_machine | CopyMachine | — |
| 6 | door_shutting | ShuttingDoor | — |
| 7 | eating_munching | Munching | — |
| 8 | multi_talker_babble | Babble | — |
| 9 | neighbor_speaking | NeighborSpeaking, Neighbor | — |
| 10 | squeaky_chair | SqueakyChair | — |
| 11 | traffic | Traffic | STRAFFIC |
| 12 | road_transport | Bus, Metro, Station | TBUS, TMETRO, PSTATION |
| 13 | typing | Typing | — |
| 14 | vacuum_cleaner | VacuumCleaner | — |

每句测试语音按排序下标对 14 类做轮询分配（`i mod 14`），各类句数均衡；
句内噪声录音从该类池中按固定 RNG（seed `20261121 + 句下标`）抽取一段，
跨 SNR 复用同一段基础噪声，仅按目标 SNR 重新定标。

### 3.2 SNR 混合

- 目标 SNR ∈ {−5, 0, 5, 10, 15} dB（降级网格 {−5, 0, 10}）。
- 定标：`target_noise_power = var(speech) / 10^(SNR/10)`，
  `scale = sqrt(target_noise_power / var(noise))`，`mixed = speech + scale·noise`；
  记录实测 SNR（`realized_snr_db`）。
- **噪声电平不得用 test 语音反推**：混合公式只使用该句自身语音方差定义
  目标 SNR（标准 SNR 合成口径）；H0 纯噪声帧取自同一噪声录音、同一
  `scale` 定标后的噪声实现，保证 H1/H0 背景电平移分布一致。

## 4. 帧定义（锁定常量，common.smfteo_core）

- fs = 16,000 Hz；帧窗 25 ms（400 样本）；帧移 10 ms（160 样本）；
  FFT 512–1024；`edge_frac = 0.20`（剔除 FFT 环绕瞬态的端点样本）。
- α 网格 [0, 1.5] 步长 0.01（`core.alpha_grid`）；test 侧不得细化或重选。
- 每句 H1 / H0 帧各封顶 24 帧（均匀抽样），控制内存与 bootstrap 体量；
  点估计使用全部保留帧，bootstrap 另按簇封顶（10 帧/簇，总量 800）。

## 5. 假设定义（帧级）

- **H1（语音+噪声混合帧）**：干净语音活动区间内的混合帧
  `mixed = speech + scale·noise`。
- **H0（纯噪声帧）**：同一噪声录音、同一 SNR 定标 `scale` 下的纯噪声
  实现 `scale·noise` 切出的帧；不混入任何语音样本。
- H0 与 H1 配对来自同一噪声实现、同一电平分布；不另取“安静段”充 H0，
  也不用 test 语音的首尾静音段估噪声电平。

## 6. 帧标签规则与边界剔除

1. 对干净语音 `speech` 逐帧计能量 `e[k] = mean(fr_k²)`。
2. 活动阈值：`e[k] ≥ 0.05 · max(e)`；低于阈值的帧判为非活动。
3. **边界剔除**：每句首尾各 2 帧强制置为非活动；活动段短于 3 帧的
   连续段剔除（瞬时单帧抖动不计入 H1）。
4. 句内停顿（活动区间之间的非活动帧）**既不计 H1 也不计 H0**，不打分；
   v1 把句内停顿标为语音活动的口径在 v2 修正。
5. H0 帧从纯噪声实现均匀抽取，数量与该句保留的 H1 帧对齐。
6. 短于一帧窗的语音句跳过；所有标签随帧记录（`label ∈ {0,1}`，
   `cluster = utt_id`，`speaker`，`noise_cat`，`realized_snr_db`）。

## 7. 为什么这是 frame-level 而非 utterance-level

- **评分单元是帧**：每个 25 ms 帧独立得到一组检测器分数与 0/1 标签；
  AUC / EER / P_D / d′ 全部在帧集合上计算，不再把整句压成一个分数。
- **v1 的问题**：60 句、utterance-level 聚合、clean_test 文件名
  `clnsp<idx>` 说话人不可辨，无法证明 speaker-independent；v2 以
  LibriSpeech 目录名携带 speaker，dev/test 说话人交集脚本实测为 0，
  评估帧来自 40 个未见说话人。
- **聚类单位仍是 utterance**：bootstrap 按句簇重抽样（帧不独立重抽），
  避免帧间重叠相关造成的置信区间过窄（RERUN_PROTOCOL_v2.md §1；
  DETECTION_THEORY.md §9.2 N_eff/κ_var 修正登记在 manifest）。

## 8. 检测器

| 检测器 | 口径 | 角色 |
|---|---|---|
| `d_star` | FTEO `Z@α_D* = Ψ(α_D*) − B̂(α_D*)`，α_D* 仅在 dev 选 | **主检测器** |
| `teo_a1` | 经典 TEO，α=1.0，`Ψ(1) − B̂(1)` | baseline |
| `energy` | 帧均方能量 | baseline |
| `raw_psi_d` | 未减偏置 raw Ψ(α_D*) | baseline（偏置消融） |
| `fixed_05` / `fixed_15` | 固定 α=0.5 / 1.5 raw Ψ | baseline |
| `snr_star` | `Ψ(α_SNR*) − B̂(α_SNR*)` | baseline（SNR 最优阶） |
| `hf_energy` | 3 kHz 以上高频能量比 | baseline |

α_D* / α_SNR*：dev 噪声 Welch PSD 矩 + dev 代表载波，经
`common.baselines.alpha_d_star` / `alpha_snr_star` 在锁定网格取 argmax；
另用 `theory_v2.alpha_d_cv_corrected` 在 dev 经验挠度曲线上做变 CV 校正
交叉登记。B̂(α) = dev 零假设 Ψ 均值；σ̂₀(α) = dev 零假设 Z 标准差；
τ = z_{1−β}·σ̂₀（β=0.01 / 0.05，Gaussian 口径，dev-only）。

## 9. 指标与统计

- 帧级：AUC（精确秩统计，tie 平均秩，`common.metrics.auc_rank`）、EER、
  P_D@FAR=0.01 / 0.05、d′。
- 置信区间：utterance-cluster bootstrap 1000 次（seed 20261121）；
  配对 bootstrap 给 d_star − baseline 的 AUC 差 95% CI。
- 多重比较：Holm 校正；检验单元为逐句 AUC 差（每句 H1/H0 齐备，
  逐句算 AUC 后对 0 做单样本 t 检验），按 SNR 桶内跨 contrast 校正。
- 理论修正登记：`theory_v2.n_eff`、`theory_v2.null_variance`、
  `theory_v2.alpha_d_cv_corrected` 的函数名与输出写入 manifest
  `theory_v2_commit`；阈值不随理论修正放宽（DETECTION_THEORY.md §11）。

## 10. 预注册成功线（跑前写入 REPORT 顶部；OR 规则，2026-11-21 定稿）

相对**最佳非 FTEO baseline**（逐 SNR 池化 AUC 最高者）：

1. 池化 AUC 提升 **≥ 0.02**，**或** EER 相对降幅 **≥ 10%**（两条都报，
   任一达标即主指标方向成立）；
2. 对应对比的配对 95% CI **不跨 0**；
3. Holm 校正后 **至少一条对比 p < 0.05**。

Scope B 准入（PAPER_SCOPE_DECISION.md，Scope A 锁定后）：≥2,000 句、
80 spk、speaker-disjoint、14 噪声，且 AUC 或 EER 至少一个主指标显著。
任一不达 → 如实写，E4 保持 **EXPLORATORY**，进 Limitations；不再迭代、
不换基线、不调阈值。

## 11. 审计项

- speaker 交集 = 0（脚本断言，`inventory.json` 留证）。
- α / B̂ / σ̂₀ / τ 仅来自 dev；test 不参与任何标定（代码路径审查 +
  manifest 记录）。
- 负控制：标签打乱 ≥1 次，d_star / teo_a1 / energy 的 shuffle AUC 应
  ≈ 0.5（容差 [0.4, 0.6]），超出即记泄漏迹象。
- 独立复算：至少 1 个 (噪声, SNR) 格，用纯成对 win/tie 手算 AUC，与
  `metrics.auc_rank` 秩实现比对，记录两值与绝对差。
- 旧 run `run_full_20261121_065830` 目录、数字、报告一律不动；根目录
  `NEGATIVE_ROOT_CAUSE.md` 不改。

## 12. 已知边界（不掩盖）

- 帧级单帧上下文，无时间平滑 / hangover；E0 帧聚合 N_eff 上游问题
  仍按 D1 登记，本 benchmark 只报告帧级实测，不代其确认 DT3 帧级增益。
- 外部 VAD 后端（WebRTC / Silero / torch / librosa）探测结果写入
  manifest；缺失记 `unavailable`，不伪造分数。
- 非平稳 / 脉冲噪声、重尾四阶矩无穷、窄带矩标定不可靠的格，按
  DETECTION_THEORY.md §9.5 / §10.5 记 `boundary`，不并入 PASS 计数。
