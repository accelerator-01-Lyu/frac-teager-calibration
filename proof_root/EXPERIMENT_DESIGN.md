# EXPERIMENT_DESIGN — SM-FTEO 检测实验唯一执行规范

> **权威性**：本文件是 E0–E8 全部实验的**唯一执行规范**。`EXPERIMENT_SPEC.md` 仅为入口，
> 凡与本文件冲突者以本文件为准。任何偏离必须先修订本文件并重新过预检门禁。
>
> **状态**：Phase 0（预检门禁）未 PASS 前，**禁止开跑任何实验**（E0–E8）。

---

## 0. 治理结构与电路保护

```
Phase 0 预检门禁（串行，必须全绿）
  ├─ 0.1 读理论文件并以其为准（DETECTION_THEORY / PROOF_NOTE / VERDICT / COUNTEREXAMPLES / NOVELTY_AUDIT / detection_selfcheck）
  ├─ 0.2 EXPERIMENT_CONTRACT.md（锁死算子/偏置/检测器/帧/种子/数据集/基线/指标/成功线）
  ├─ 0.3 experiments/common/*（smfteo_core / baselines / synth / metrics / unit_tests）+ 单测全过
  ├─ 0.4 独立预检审计子代理 → PREFLIGHT_REPORT.md（PASS/FAIL；FAIL 修到 PASS）
  └─ 0.5 数据集盘点（D 盘现有 + 公开数据下载 + 可得性确认）
Phase 1 并行实验（PASS 后一次性创建，同时跑）
  └─ E0–E8 各一子代理，独立目录 experiments/E0..E8，全部 import common
Phase 2 汇总
  └─ RESULTS_SUMMARY.md（总表 / Go-No-Go / 逐实验成功-失败-blocked / 关键图）
```

**电路保护（硬门禁）**：
- **E0/E1/E2 是硬门禁**。E0 若 FAIL（预测 α_D* 与 empirical AUC 峰值误差 > 0.05，或峰值未比 α=1 高 ≥0.02），**立即 kill 真实数据子代理（E4/E5/E8）并报 blocked**，不得用真实数据"救"理论。
- E1/E2 FAIL 同样冻结下游真实数据实验，先做理论侧修正。
- 任何实验不得删除或改写既有的 REFUTED 负结果来"变好看"。

**统一纪律**：每个实验必须有一行 `CONTRACT-COMPLIANCE:` 自检（是否用共享 core、是否同划分、是否同阈值规则、是否同 α 网格、是否同指标实现）。缺这一行视为未完成。

---

## 1. 锁定协议（EXPERIMENT_CONTRACT.md 必须逐条复述并锁定）

### 1.1 算子与恒等式
- 算子：$\Psi_\alpha(x)=(D^\alpha x)^2-x\,D^{2\alpha}x$；$D^\alpha$ 为 DFT 乘子 $(i\omega)^\alpha$（主值分支），0 频乘子置 0。
- 纯余弦响应：$\Psi_\alpha(a\cos\omega t)=a^2\omega^{2\alpha}\sin^2(\pi\alpha/2)$，时不变；$\alpha=1$ 退化为经典 TEO $a^2\omega^2$（单测锚点）。

### 1.2 偏置与归一化（**全实验只用一种口径**）
- 唯一口径：one-sided 循环频率 PSD $P(f)$（Welch density，$\int_0^\infty P\,df=E[n^2]$），则
  $$M(\alpha)=\int_0^\infty P(f)(2\pi f)^{2\alpha}\,df,\qquad B(\alpha)=2\sin^2(\pi\alpha/2)\,M(\alpha)=(1-\cos\pi\alpha)M(\alpha).$$
- 等价口径（仅文档换算，代码只用上面一种）：two-sided 角频率 $S_2$ 下 $M(\alpha)=\frac1{2\pi}\int S_2|\omega|^{2\alpha}d\omega$。
- **禁止**在同一积分里混用 two-sided/one-sided；上一轮 factor-2 MC 偏差已定位为 $R=32$ 有限样本，非口径错误。

### 1.3 检测器与阈值
- $Z_\alpha=\Psi_\alpha(x)-B(\alpha)$；$R_\alpha=Z_\alpha/B(\alpha)$（相对校正，作辅助）。
- 阈值：在 **dev 的 noise-only 段**校准到目标 FAR $\beta$：$\tau_\alpha=z_{1-\beta}\widehat\sigma_0(\alpha)$（Gaussian 形式）；同时给非参数 validation-quantile 阈值作稳健性对照。$\widehat\sigma_0,\widehat B$ 只从训练/dev noise-only 估计，**test 上绝不校准**。
- 多帧聚合：帧级分数取均值与中位数两版都报；主检测器用**均值**，中位数作稳健性对照。
- 不做 $\max(Z,0)$ 截断作为主检测器；若作后滤波，单列其正偏 $\delta=E[Z^-]$。

### 1.4 帧参数
- 语音：窗长 25 ms、帧移 10 ms、FFT 512–1024（16 kHz 采样下）；记录实际值于每张结果表。
- 合成：16 kHz；窗长覆盖 ≥10 个信号周期（按载频自适应，记录）。
- α 网格：$[0,1.5]$ 步长 0.01（预注册，**test 上不得细扫**；只能在 dev 上按预注册网格选择）。

### 1.5 种子与统计
- 合成：20 seeds（0–19，2026-11-21 预先扩样，非结果驱动），每 seed 固定 realization 数（记录）；全部跑、全部报，manifest 记 `seed_expansion: 10->20, pre-registered`。
- 真实数据：固定划分文件 + 独立 RNG 种子 `20261121`；bootstrap 1000 次，按 utterance / speaker cluster 重采样（**禁止** frame 级独立重采样造成泄漏）。
- 多重比较：Holm 校正；报 AUC 差与 EER **相对降幅**及 95% CI。
- 负控制：随机 α（打乱 α 与目标）与 shuffle 标签，必须报其 AUC≈0.5 附近，证明非泄漏。

### 1.6 数据集与划分
- **合成**：自生成，四类噪声（白 / Butterworth 低通 / 粉红 1/f / 双窄带）+ AM-FM 信号。
- **MS-SNSD**（E4 speech presence）：官方 train/dev/test；噪声-only 段只从 train 取。
- **wTIMIT + normal TIMIT**（E5 whisper-vs-normal）：**speaker-independent** 按说话人划分，划分文件固定落盘，禁止跨划分说话人泄漏。
- **DEMAND**：噪声混合源（E3/E4 的可控混合）。
- **Whi-Spe**：仅 E8 zero-shot；**先查申请/可得性**，不可得则跳过并在 REPORT 标 `blocked: dataset-unavailable`，不得静默换数据集。
- **禁止**：Aurora-4 / CHiME 端到端 ASR WER 作主实验。

### 1.7 Baseline 清单（统一在 `experiments/common/baselines.py` 实现）
1. energy（帧能量 / 平方能量算子）
2. classical TEO（α=1，主对照）
3. raw fractional Teager（无偏置校正）
4. fixed α ∈ {0.5, 1.0, 1.5}
5. α_SNR*（主定理 Prop.5 FOC 解）
6. α_D*（deflection 最优，DT1/DT2）
7. GLRT / matched filter（已知估计载频的 2 维白化子空间检测，DT6 参考）
8. kurtosis 选阶
9. FRFT-kurtosis 选阶
10. 语音特征基线：TEPLPCC / TELFCC / TEMFCC + SVM/CNN；HF energy / spectral flux；WebRTC VAD、Silero VAD（参考）

### 1.8 指标
- 主指标：AUC、EER、FAR=1%/5% 下检测率 $P_D$、$d'$。
- whisper 任务另报 balanced accuracy。
- 效率：CPU RTF、参数量、内存峰值。
- 每指标给 95% CI（cluster bootstrap）与对 baseline 的配对比较 + Holm。

### 1.9 成功线 / 止损线（逐实验预注册，见 §4）

---

## 2. 共享代码架构（禁止各实验各写一套）

```
experiments/
  common/
    smfteo_core.py     # frac_deriv(DFT), psi_alpha, bias_B, alpha_grid, detector_score, threshold_calib
    baselines.py       # 上述 baseline 统一实现/统一调用
    synth.py           # 四类噪声 + AM-FM 合成，固定 seed 接口
    metrics.py         # AUC/EER/P_D@FAR/d'/cluster bootstrap/Holm
    unit_tests.py      # 必过锚点（见 §3）
    io_utils.py        # manifest 写盘、results.csv/json 统一 schema
  E0/ … E8/            # 各实验独立目录，仅 import common
```

**统一约束**：任何实验不得重新实现核心算子或 baseline；只能调用 `common`。结果 JSON schema 统一（含 seed/参数/数据版本/命令/contract-compliance）。

---

## 3. 单元测试（unit_tests.py，全过才可进 Phase 1）

必须验证：
1. 余弦响应：$\Psi_\alpha(a\cos\omega t)$ 数值 ≈ $a^2\omega^{2\alpha}\sin^2(\pi\alpha/2)$，相对误差 < 1e-8（多 α、多频率）。
2. $\alpha=1$ 退化：$\Psi_1\approx a^2\omega^2$，相对误差 < 1e-8。
3. 白噪声偏置：MC 均值 ≈ $B(\alpha)=2\sin^2(\pi\alpha/2)M(\alpha)$，$R=512$ 下相对误差 < 2%。
4. 检测器符号/阈值方向：$Z$ 在 $\mathcal H_1$ 下应偏正；阈值 $\tau_\alpha$ 使 noise-only 超阈比例 ≈ $\beta$。
5. PSD 归一化自洽：one-sided/two-sided 换算得到同一 $M(\alpha)$（互差 < 1e-6）。
6. $\alpha=0$ 退化：$\Psi_0\equiv0$，检测器比值用连续性极限，不直接 $0/0$。

---

## 4. E0–E8 设计与成功/止损线

### E0 — 合成理论自检（Tier 0，必须）
- **目的**：验证 DT1/DT2/DT3/DT5 的预测在合成 Gaussian 有色噪声上成立。
- **数据**：四类噪声 × 20 seeds（0–19）；tone（已知 $f_s$）与窄带 AM-FM。
- **做法**：扫 α，比较 (a) 预测 α_D*（来自 §2.6 方差工作式 + FOC）与 empirical AUC 峰值 α；(b) 峰值 AUC vs α=1；(c) deflection/Fisher/AUC argmax 是否共享；(d) 用 MC 标定 §2.6 方差公式。
- **成功线**：预测 α_D* 与 empirical AUC 峰值误差 ≤ 0.05；峰值比 α=1 高 ≥ 0.02；MC 方差标定相对误差 ≤ 10%。
- **止损线**：峰值误差 > 0.05 或增益 < 0.02 → FAIL，冻结 E4/E5/E8，回报 blocked。
- **交付**：REPORT.md、results.csv/json、manifest.json、α–AUC/α–D 图。

### E1 — 合成 ROC / 检测界（Tier 0，必须）
- **目的**：在合成数据上给出 ROC 与"检测界"，检验 DT3 增益与 DT5 AUC 单调性。
- **数据**：同 E0；固定若干 SNR 桶（-5,0,5,10,15 dB）。
- **做法**：α_D* vs α_SNR* vs α=1 的 ROC；$P_D$@FAR；$d'$；AUC 随 α 单调性。
- **成功线**：α_D* ≥ α_SNR* +0.01 且 ≥ classical TEO +0.02（AUC），95% CI 不跨 0；AUC 随 D 单调（DT5）。
- **止损线**：α_D* ≤ α_SNR* 或无显著超 TEO → 记录为负结果，不调参掩盖。
- **交付**：REPORT.md、ROC 图、results、manifest。

### E2 — 偏置校正消融（Tier 0，必须）
- **目的**：量化偏置校正 $Z=\Psi-B$ 相对 raw $\Psi$ 与 $\Psi/B-1$ 的增益。
- **数据**：合成四噪声；含 PSD 已知（oracle）与估计两版。
- **做法**：比较 raw / $Z$ / $R$ 三种检测分数的 AUC/EER/P_D；测截断 $\max(Z,0)$ 的正偏。
- **成功线**：$Z$ 相对 raw 的 AUC 增益 > 0 且 CI 不跨 0；截断正偏 $\delta>0$ 如实报。
- **止损线**：$Z$ 不优于 raw → 如实报负结果。
- **交付**：REPORT.md、results、消融表、图。

### E3 — 跨噪声迁移 + PSD 敏感性
- **目的**：检验 oracle vs 估计 PSD、非平稳、短窗下的稳健性（对应 DETECTION_THEORY §5 失效模式）。
- **数据**：合成；训练噪声类型 A、测试噪声类型 B（跨迁移）；PSD 估计误差扫；非平稳（分段方差/调制）；短窗。
- **成功线**：跨迁移 AUC 下降可量化且 CI 报告；给出 PSD 误差–AUC 曲线。
- **止损线**：短窗/非平稳时检测退化为随机（AUC≈0.5）→ 如实标注适用边界。
- **交付**：REPORT.md、迁移矩阵、敏感度曲线、图。

### E4 — MS-SNSD speech presence detection
- **目的**：真实语音-噪声混合上的 speech presence 检测。
- **数据**：MS-SNSD 官方 train/dev/test；noise-only 段仅 train。
- **做法**：帧级 $Z_\alpha$（多帧均值）；阈值 dev 校准；按 SNR 桶与噪声类型分层报。
- **成功线**：α_D* 检测器 AUC 与 P_D@FAR0.05 超 α=1 TEO 于多数 SNR 桶、CI 排除 0；EER 不恶化。
- **止损线**：无稳健增益 / 仅单桶增益反向 / 阈值校准漂移超带 → 报负结果。
- **blocked 条件**：MS-SNSD 不可得或划分不足 → `blocked: dataset-unavailable`。
- **交付**：REPORT.md、results、ROC、分层表、图。

### E5 — wTIMIT whisper-vs-normal detection（whisper cue detection）
- **目的**：耳语气声线索检测（**不冒充经典检测理论**），utterance 级分类。
- **数据**：wTIMIT + normal TIMIT，speaker-independent 划分。
- **做法**：帧级 $Z_\alpha$ 聚合到 utterance；与 TEPLPCC/TELFCC/TEMFCC+SVM/CNN 基线比。
- **成功线**：balanced accuracy 与 AUC 超经典 TEO 且 CI 不跨 0。
- **止损线**：AUC 增益 < 0.01 或 CI 跨 0 → **即停**，报负结果（预注册硬止损）。
- **blocked 条件**：wTIMIT 不可得 → blocked。
- **交付**：REPORT.md、results、混淆/ROC、图。

### E6 — 阶选择对比（重点亮点）
- **目的**：α_D* vs α_SNR* vs fixed α vs kurtosis vs FRFT-kurtosis 的检测性能对比。
- **数据**：E4 的 MS-SNSD（若可得）+ E0/E1 合成；两套都报。
- **成功线**：α_D* 在至少一类数据上 AUC 最高且 CI 显著优于 kurtosis/FRFT-kurtosis；给出"检测最优阶≠SNR 最优阶"的量化证据。
- **止损线**：α_D* 不优于任一 baseline → 如实报，作为负结果。
- **交付**：REPORT.md、阶选择对比表、图。

### E7 — 效率 / 零参数
- **目的**：CPU RTF、参数量、内存峰值（仅效率，不扩展成深度模型竞赛）。
- **数据**：E4/E5 的推理路径。
- **成功线**：报出 RTF/参数/内存；与 WebRTC/Silero VAD 的参数量/RTF 对照（仅参考）。
- **止损线**：不适用（纯测量）。
- **交付**：REPORT.md、效率表、图。

### E8 — 跨语料 zero-shot
- **目的**：wTIMIT→Whi-Spe 零样本（若可得）；否则 MS-SNSD→DEMAND 混合并标注。
- **成功线**：zero-shot AUC 报告且与 in-domain 差距量化；若不可得，明确标 `blocked: dataset-unavailable` 或 `fallback: MS-SNSD→DEMAND`。
- **止损线**：不可得即 blocked，不换数据集硬凑。
- **交付**：REPORT.md、results、图。

---

## 5. 明确不做
- 端到端 ASR WER（Aurora-4 / CHiME）。
- emotion、故障诊断主线、RL/Caputo/GL 全比较。
- 深度架构搜索；在 test 上细扫 α；为赢而换指标 / 删负格。
- E7 只做效率，不扩展成深度模型竞赛。

---

## 6. 交付矩阵
| 阶段 | 文件 | 责任 |
|---|---|---|
| 设计 | `EXPERIMENT_DESIGN.md` | Organizer（本文） |
| 预检 | `EXPERIMENT_CONTRACT.md`、`experiments/common/*` + 单测 | 预检构建子代理 |
| 预检审计 | `PREFLIGHT_REPORT.md`（PASS/FAIL） | 独立审计子代理 |
| 实验 | `experiments/E0..E8/{REPORT.md, results.csv/json, manifest.json, *.png}` | 每实验一子代理 |
| 汇总 | `RESULTS_SUMMARY.md`（总表/Go-No-Go/逐实验状态/关键图） | Organizer |

---

## 7. 预注册与反 p-hacking
- α 网格、阈值规则、baseline 集、成功/止损线在 Phase 0 **冻结**；Phase 1 不得改。
- 所有比较按 utterance/speaker cluster bootstrap；Holm 校正；报 AUC 差 + EER 相对降幅 + CI。
- 负控制（随机 α、shuffle 标签）必须报；AUC≈0.5 才证明非泄漏。
- 未跑出来一律写 `blocked` + 原因；**不得伪造任何数字**。
- claim 降级必须先明示并等指令，不得静默降级。
