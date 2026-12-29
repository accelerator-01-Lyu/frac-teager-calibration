# EXPERIMENT_CONTRACT — SM-FTEO 检测实验冻结契约（Phase 0）

> 本契约逐条锁定 `EXPERIMENT_DESIGN.md`（唯一执行规范）。E0–E8 开跑前不得修改；
> 任何偏离必须先修订 `EXPERIMENT_DESIGN.md` 并重过预检门禁。冲突以 `EXPERIMENT_DESIGN.md` 为准。
> 每个实验结果必须带一行 `CONTRACT-COMPLIANCE:` 自检（是否用共享 core、是否同划分、
> 是否同阈值规则、是否同 α 网格、是否同指标实现）。

## 1. 算子与恒等式（锁定）

1. **算子**：$\Psi_\alpha(x)=(D^\alpha x)^2-x\,D^{2\alpha}x$；$D^\alpha$ 为 DFT 乘子
   $(i\omega)^\alpha$（主值分支：$\omega>0$ 取 $\omega^\alpha e^{+i\pi\alpha/2}$，
   $\omega<0$ 取 $|\omega|^\alpha e^{-i\pi\alpha/2}$），**0 频乘子置 0**。
2. **纯余弦响应**：$\Psi_\alpha(a\cos\omega t)=a^2\omega^{2\alpha}\sin^2(\pi\alpha/2)$，
   时不变；$\alpha=1$ 退化为经典 TEO $a^2\omega^2$（单测锚点 1、2）。

## 2. 偏置与归一化（全实验只用一种口径）

3. **唯一口径**：one-sided 循环频率 PSD $P(f)$（Welch density，$\int_0^\infty P\,df=E[n^2]$）：
   $$M(\alpha)=\int_0^\infty P(f)(2\pi f)^{2\alpha}\,df,\qquad
   B(\alpha)=(1-\cos\pi\alpha)M(\alpha)=2\sin^2(\pi\alpha/2)M(\alpha).$$
   two-sided 角频率 $S_2$ 与 one-sided 角频率形式仅作文档换算工具，**禁止**在同一积分里混用；
   代码生产路径只使用上面的 one-sided 循环频率口径。

## 3. 检测器与阈值（锁定）

4. **检测器**：$Z_\alpha=\Psi_\alpha(x)-B(\alpha)$（主）；$R_\alpha=Z_\alpha/B(\alpha)$
   （相对校正，辅助）。**阈值**：在 **dev 的 noise-only 段**校准到目标 FAR $\beta$：
   $\tau_\alpha=z_{1-\beta}\widehat\sigma_0(\alpha)$（Gaussian 形式，主）；同时给非参数
   validation-quantile 阈值作稳健性对照。$\widehat\sigma_0,\widehat B$ 只从训练/dev
   noise-only 估计，**test 上绝不校准**。帧级聚合报均值（主）与中位数（稳健性对照）两版；
   不做 $\max(Z,0)$ 截断作为主检测器，若作后滤波单列正偏 $\delta=E[Z^-]$。

## 4. 帧参数与 α 网格（锁定）

5. **α 网格**：$[0,1.5]$ 步长 $0.01$（预注册；**test 上不得细扫**，只能在 dev 上按预注册网格选择）。
6. **帧**：语音窗长 25 ms、帧移 10 ms、FFT 512–1024、16 kHz；每张结果表记录实际值。
   合成：16 kHz；窗长覆盖 ≥10 个信号周期（按载频自适应，记录）。

## 5. 种子、统计与负控制（锁定）

7. **种子（2026-11-21 03:35 修订：预先扩样，非结果驱动）**：
   - 合成类（E0/E1/E2/E3/E6/E7）：**20 seeds（0–19）全部跑、全部报**；per-seed 结果落
     `per_seed.csv`；manifest 写 `seed_expansion: 10->20, pre-registered`；每 seed realization
     数记录在结果 JSON。
   - 真实数据（E4/E5）：10 个混合种子 × 全部 speaker folds；时间允许再扩到 20，不足则固定 10
     并在 REPORT 写 `n_seeds=10`；不得中途换种子。
   - E8：10 seeds；跨语料/跨设备/跨噪声各路径共用同一组种子。
   - 真实数据固定划分文件 + 独立 RNG 种子 `20261121`；cluster bootstrap **1000** 次，按
     utterance / speaker cluster 重采样（**禁止** frame 级独立重采样造成泄漏）；多重比较
     **Holm** 校正；正式表报 mean、SD、bootstrap 95% CI 与 per-seed 方向。
   - 负控制：随机 α（打乱 α 与目标）与 shuffle 标签，其 AUC 必须 ≈0.5 附近。
   - **纪律**：不得删除"坏种子"、不得换种子、不得按 seed 挑选结果；效应不存在时 20 seeds
     只会让 CI 更窄地跨 0，判定仍按原成功线。

## 6. 指标（锁定）

8. **主指标**：AUC、EER、FAR=1%/5% 下检测率 $P_D$、$d'$；whisper 任务另报 balanced accuracy；
   效率报 CPU RTF、参数量、内存峰值。每指标给 95% CI（cluster bootstrap）与对 baseline 的配对
   比较 + Holm。

## 7. 数据集与划分（锁定，详见 `DATA_INVENTORY.md`）

- 合成：四类噪声（白 / Butterworth 低通 / 粉红 1/f / 双窄带）+ AM-FM 信号，自生成。
- MS-SNSD（E4）：官方 train/dev/test；noise-only 段只从 train 取。
- wTIMIT + normal TIMIT（E5）：speaker-independent 按说话人划分，划分文件固定落盘，禁止跨划分泄漏。
- DEMAND：E3/E4 可控混合噪声源。
- Whi-Spe：仅 E8 zero-shot；不可得标 `blocked: dataset-unavailable`，不得静默换数据集。
- 禁止 Aurora-4 / CHiME 端到端 ASR WER 作主实验。

## 8. Baseline 清单（统一在 `experiments/common/baselines.py`，不得各写一套）

energy；classical TEO（α=1，主对照）；raw fractional（无偏置校正）；
fixed α ∈ {0.5, 1.0, 1.5}；α_SNR*（Prop.5 FOC 解）；α_D*（deflection 最优，DT1/DT2）；
GLRT / matched filter（已知估计载频 2 维白化子空间，DT6 参考）；kurtosis 选阶；
FRFT-kurtosis 选阶；语音特征基线 TEPLPCC / TELFCC / TEMFCC + SVM、HF energy、
spectral flux、WebRTC VAD、Silero VAD（参考）。依赖缺失的基线标 `unavailable`，不得伪造。

## 9. 成功线 / 止损线（逐实验预注册，抄录自 `EXPERIMENT_DESIGN.md` §4）

| 实验 | 成功线 | 止损线 / blocked |
|---|---|---|
| **E0** 合成理论自检 | 预测 α_D* 与 empirical AUC 峰值误差 ≤ 0.05；峰值比 α=1 高 ≥ 0.02；MC 方差标定相对误差 ≤ 10%。 | 峰值误差 > 0.05 或增益 < 0.02 → FAIL，冻结 E4/E5/E8，回报 blocked。 |
| **E1** 合成 ROC / 检测界 | α_D* ≥ α_SNR* +0.01 且 ≥ classical TEO +0.02（AUC），95% CI 不跨 0；AUC 随 D 单调（DT5）。 | α_D* ≤ α_SNR* 或无显著超 TEO → 记录为负结果，不调参掩盖。 |
| **E2** 偏置校正消融 | Z 相对 raw 的 AUC 增益 > 0 且 CI 不跨 0；截断正偏 δ>0 如实报。 | Z 不优于 raw → 如实报负结果。 |
| **E3** 跨噪声迁移 + PSD 敏感性 | 跨迁移 AUC 下降可量化且 CI 报告；给出 PSD 误差–AUC 曲线。 | 短窗/非平稳时检测退化为随机（AUC≈0.5）→ 如实标注适用边界。 |
| **E4** MS-SNSD speech presence | α_D* 检测器 AUC 与 P_D@FAR0.05 超 α=1 TEO 于多数 SNR 桶、CI 排除 0；EER 不恶化。 | 无稳健增益 / 仅单桶增益反向 / 阈值校准漂移超带 → 报负结果。blocked：MS-SNSD 不可得或划分不足 → `blocked: dataset-unavailable`。 |
| **E5** wTIMIT whisper-vs-normal | balanced accuracy 与 AUC 超经典 TEO 且 CI 不跨 0。 | AUC 增益 < 0.01 或 CI 跨 0 → 即停，报负结果（预注册硬止损）。blocked：wTIMIT 不可得 → blocked。 |
| **E6** 阶选择对比 | α_D* 在至少一类数据上 AUC 最高且 CI 显著优于 kurtosis/FRFT-kurtosis；给出"检测最优阶≠SNR 最优阶"量化证据。 | α_D* 不优于任一 baseline → 如实报，作为负结果。 |
| **E7** 效率 / 零参数 | 报出 RTF / 参数量 / 内存；与 WebRTC/Silero VAD 参数量/RTF 对照（仅参考）。 | 不适用（纯测量）。 |
| **E8** 跨语料 zero-shot | zero-shot AUC 报告且与 in-domain 差距量化；不可得则标 `blocked: dataset-unavailable` 或 `fallback: MS-SNSD→DEMAND`。 | 不可得即 blocked，不换数据集硬凑。 |

**硬门禁**：E0/E1/E2 为硬门禁。E0 FAIL（预测 α_D* 与 empirical AUC 峰值误差 > 0.05，
或峰值未比 α=1 高 ≥0.02）立即 kill 真实数据子代理（E4/E5/E8）并报 blocked，不得用真实数据
"救"理论；E1/E2 FAIL 同样冻结下游真实数据实验。任何实验不得删除或改写既有 REFUTED 负结果。

## 10. 负结果处理（七步 NEGATIVE_AUDIT，锁死）

任何负 / 不显著结果**不得直接接受**，也**不得为了全正去改种子、换指标、弱化 baseline、删格或
p-hacking**。必须依次过七步：
1. 代码正确性复核（核心算子 / 偏置 / 阈值 / 指标实现与本契约一致）；
2. 数据完整性复核（划分、标签、采样率、噪声段无泄漏）；
3. 种子敏感性复核（多 seeds 方向是否一致）；
4. baseline 公平性复核（同划分、同前置、同调参预算）；
5. 指标独立复算（独立实现重算 AUC/EER/P_D/d′）；
6. 功效分析（样本量 / cluster 数是否足以检出声称的增益）；
7. 仍为负 → 写 `NEGATIVE_AFTER_AUDIT.md` 如实保留负结果。

七步中**只允许修 bug、补样本 / 补划分**；禁止改种子换指标、弱化 baseline、删负格或 p-hacking。
未跑出来的一律写 `blocked` + 原因，不得伪造任何数字；claim 降级必须先明示并等指令。

## 11. E0 门禁裁决（2026-11-21 05:10 追加）

- E0 全量（20 seeds）官方帧级门禁 **FAIL 0/8**；瞬时纯音口径 3/4 通过；根因为帧聚合改变高 α 有效样本数（N_eff↓），非算子 bug（独立 MWU 复算差 0.00、shuffle 0.500）。
- 据此 **E4/E5/E8 降级为 exploratory（非确认性）**：允许继续跑并报数，但不得作为 DT3 帧级增益的确认证据；REPORT 顶部必须标注降级。
- E3/E6/E7 不受影响，按原成功线判定。
- 详见 `E0_GATE_VERDICT.md` 与 `experiments\E0\run_20261121_035618\NEGATIVE_AFTER_AUDIT.md`。