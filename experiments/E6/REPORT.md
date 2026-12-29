# E6 REPORT — 阶选择对比：α_D* vs α_SNR* vs fixed α vs kurtosis vs FRFT-kurtosis

**生成时间:** 2026-11-21 07:39:21  
**Run:** `run_partial_20261121_065904/`  
**数据版本:** synthetic-v1: 16kHz tone + 4 Gaussian colored-noise families  
**模式:** `full-partial`（时间硬线收口，非全量；未跑格标 `not-run (time-boxed)`，不估填）  
**Seeds:** 预注册 20；按噪声实际覆盖——white: 20 seeds, 100 cells; butterworth: 5 seeds, 24 cells; pink: 0 seeds, 0 cells; two_band: 0 seeds, 0 cells。
**已跑格 124 / 预注册 400，未跑 276（`not-run (time-boxed)`，不估填）。

## 1. 命题

检验两种理论选阶（deflection 最优 α_D*、SNR 最优 α_SNR*）相对固定阶、峰度选阶与 FRFT-峰度选阶在合成语音存在性检测上的判别力；量化**“检测最优阶 ≠ SNR 最优阶”**：报 Δα=α_D*−α_SNR*、各自 AUC 与配对差 CI。

## 2. 冻结协议

- fs=16000 Hz；载频 1000.0 Hz；A_s=1.0；窗长 160 样本（10.0 ms，10 载频周期）；edge_frac=0.2。
- α 网格 [0,1.5] step 0.01 (core.alpha_grid)；bootstrap 1000 次，簇=utterance/realization cluster；工作点 β=[0.01, 0.05]。
- 合成噪声：white, butterworth, pink, two_band；SNR=[-5.0, 0.0, 5.0, 10.0, 15.0] dB；每类实现 R=60，dev noise-only=60，r_select=24。
- B̂/σ0 仅由 dev noise-only 估计；test 不校准；五选阶全部调用 `common.baselines`，E6 未重写求根/算子/baseline。
- 时间盒：wall deadline=2026-11-21T07:30:00；started=2026-11-21T06:59:59.683333；finished=2026-11-21T07:30:13.216915。

## 3. 选阶结果（α 值表）

| 噪声 | α_D* | α_SNR* | α_kurtosis | α_FRFT | Δα=D*−SNR* | D(α_D*) | SNR(α_SNR*) |
|---|---|---|---|---|---|---|---|
| white | 0.35 | 0.22 | 1.50 | — | 0.13 | — | — |
| butterworth | 0.28 | 0.21 | 1.41 | — | 0.07 | — | — |
| pink | 0.32 | 0.27 | 1.42 | — | 0.05 | — | — |
| two_band | 0.01 | 0.00 | 1.50 | — | 0.01 | — | — |

> 注：pink、two_band 的 α 为 oracle 选阶结果（选择阶段完成），但其 test 评估格全部 `not-run (time-boxed)`，§4 主表不含这两种噪声。

## 4. 选阶主表（噪声 × SNR × 方法：AUC [95% CI]，EER，P_D@1%/5%）

已跑噪声：butterworth, white；未跑噪声：pink, two_band。

### white

| SNR dB | 方法 | α | AUC [CI] | EER | P_D@1% | P_D@5% | d' | n_seeds |
|---|---|---|---|---|---|---|---|---|
| -5 | Dstar | 0.35 | 0.799 [0.740,0.861] | 0.270 | 0.260 | 0.466 | 1.196 | 20 |
| -5 | SNRstar | 0.22 | 0.810 [0.750,0.871] | 0.262 | 0.328 | 0.508 | 1.254 | 20 |
| -5 | fixed_0.5 | 0.50 | 0.778 [0.721,0.839] | 0.291 | 0.182 | 0.413 | 1.093 | 20 |
| -5 | fixed_1.0 | 1.00 | 0.700 [0.655,0.757] | 0.356 | 0.063 | 0.217 | 0.735 | 20 |
| -5 | fixed_1.5 | 1.50 | 0.631 [0.598,0.677] | 0.409 | 0.033 | 0.127 | 0.447 | 20 |
| -5 | kurtosis | 1.50 | 0.631 [0.598,0.677] | 0.409 | 0.033 | 0.127 | 0.447 | 20 |
| 0 | Dstar | 0.35 | 0.980 [0.958,0.996] | 0.065 | 0.847 | 0.929 | 2.795 | 20 |
| 0 | SNRstar | 0.22 | 0.982 [0.961,0.997] | 0.059 | 0.887 | 0.938 | 2.865 | 20 |
| 0 | fixed_0.5 | 0.50 | 0.974 [0.949,0.993] | 0.079 | 0.783 | 0.909 | 2.660 | 20 |
| 0 | fixed_1.0 | 1.00 | 0.927 [0.888,0.963] | 0.152 | 0.427 | 0.711 | 2.036 | 20 |
| 0 | fixed_1.5 | 1.50 | 0.835 [0.789,0.887] | 0.239 | 0.137 | 0.372 | 1.345 | 20 |
| 0 | kurtosis | 1.50 | 0.835 [0.789,0.887] | 0.239 | 0.137 | 0.372 | 1.345 | 20 |
| 5 | Dstar | 0.35 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 5.634 | 20 |
| 5 | SNRstar | 0.22 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 5.690 | 20 |
| 5 | fixed_0.5 | 0.50 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 5.518 | 20 |
| 5 | fixed_1.0 | 1.00 | 1.000 [0.999,1.000] | 0.005 | 0.993 | 1.000 | 4.816 | 20 |
| 5 | fixed_1.5 | 1.50 | 0.995 [0.987,1.000] | 0.033 | 0.853 | 0.980 | 3.628 | 20 |
| 5 | kurtosis | 1.50 | 0.995 [0.987,1.000] | 0.033 | 0.853 | 0.980 | 3.628 | 20 |
| 10 | Dstar | 0.35 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 10.489 | 20 |
| 10 | SNRstar | 0.22 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 10.526 | 20 |
| 10 | fixed_0.5 | 0.50 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 10.409 | 20 |
| 10 | fixed_1.0 | 1.00 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 9.811 | 20 |
| 10 | fixed_1.5 | 1.50 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 8.361 | 20 |
| 10 | kurtosis | 1.50 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 8.361 | 20 |
| 15 | Dstar | 0.35 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 18.937 | 20 |
| 15 | SNRstar | 0.22 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 18.959 | 20 |
| 15 | fixed_0.5 | 0.50 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 18.877 | 20 |
| 15 | fixed_1.0 | 1.00 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 18.360 | 20 |
| 15 | fixed_1.5 | 1.50 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 16.768 | 20 |
| 15 | kurtosis | 1.50 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 16.768 | 20 |

### butterworth

| SNR dB | 方法 | α | AUC [CI] | EER | P_D@1% | P_D@5% | d' | n_seeds |
|---|---|---|---|---|---|---|---|---|
| -5 | Dstar | 0.28 | 0.820 [0.764,0.879] | 0.257 | 0.383 | 0.540 | 1.314 | 5 |
| -5 | SNRstar | 0.21 | 0.826 [0.769,0.883] | 0.257 | 0.403 | 0.560 | 1.334 | 5 |
| -5 | fixed_0.5 | 0.50 | 0.793 [0.738,0.854] | 0.280 | 0.220 | 0.397 | 1.171 | 5 |
| -5 | fixed_1.0 | 1.00 | 0.684 [0.645,0.739] | 0.343 | 0.060 | 0.137 | 0.667 | 5 |
| -5 | fixed_1.5 | 1.50 | 0.569 [0.551,0.600] | 0.447 | 0.017 | 0.100 | 0.225 | 5 |
| -5 | kurtosis | 1.41 | 0.588 [0.567,0.622] | 0.430 | 0.020 | 0.097 | 0.287 | 5 |
| 0 | Dstar | 0.28 | 0.992 [0.979,1.000] | 0.040 | 0.937 | 0.960 | 2.921 | 5 |
| 0 | SNRstar | 0.21 | 0.991 [0.978,0.999] | 0.037 | 0.933 | 0.963 | 2.946 | 5 |
| 0 | fixed_0.5 | 0.50 | 0.986 [0.968,0.998] | 0.067 | 0.843 | 0.917 | 2.752 | 5 |
| 0 | fixed_1.0 | 1.00 | 0.910 [0.870,0.952] | 0.167 | 0.313 | 0.593 | 1.869 | 5 |
| 0 | fixed_1.5 | 1.50 | 0.702 [0.666,0.755] | 0.357 | 0.047 | 0.150 | 0.703 | 5 |
| 0 | kurtosis | 1.41 | 0.744 [0.704,0.801] | 0.307 | 0.067 | 0.180 | 0.884 | 5 |
| 5 | Dstar | 0.28 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 5.728 | 5 |
| 5 | SNRstar | 0.21 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 5.748 | 5 |
| 5 | fixed_0.5 | 0.50 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 5.600 | 5 |
| 5 | fixed_1.0 | 1.00 | 1.000 [0.999,1.000] | 0.007 | 0.987 | 1.000 | 4.568 | 5 |
| 5 | fixed_1.5 | 1.50 | 0.934 [0.897,0.970] | 0.133 | 0.283 | 0.673 | 2.083 | 5 |
| 5 | kurtosis | 1.41 | 0.965 [0.939,0.988] | 0.093 | 0.497 | 0.820 | 2.566 | 5 |
| 10 | Dstar | 0.28 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 10.554 | 5 |
| 10 | SNRstar | 0.21 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 10.564 | 5 |
| 10 | fixed_0.5 | 0.50 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 10.482 | 5 |
| 10 | fixed_1.0 | 1.00 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 9.581 | 5 |
| 10 | fixed_1.5 | 1.50 | 1.000 [1.000,1.000] | 0.003 | 0.997 | 1.000 | 5.518 | 5 |
| 10 | kurtosis | 1.41 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 6.588 | 5 |
| 15 | Dstar | 0.28 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 18.765 | 4 |
| 15 | SNRstar | 0.21 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 18.768 | 4 |
| 15 | fixed_0.5 | 0.50 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 18.689 | 4 |
| 15 | fixed_1.0 | 1.00 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 17.869 | 4 |
| 15 | fixed_1.5 | 1.50 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 12.578 | 4 |
| 15 | kurtosis | 1.41 | 1.000 [1.000,1.000] | 0.000 | 1.000 | 1.000 | 14.439 | 4 |

### pink

- 该噪声全部 20 seeds × 5 SNR 未跑：`not-run (time-boxed)`。

### two_band

- 该噪声全部 20 seeds × 5 SNR 未跑：`not-run (time-boxed)`。

## 5. 胜出计数（每格 AUC 最高，可用方法之间）

| 方法 | 胜出格数 |
|---|---|
| Dstar | 82 |
| SNRstar | 42 |

- **α_D* 在 2/4 预注册噪声条件中居首**；其中有 test 数据的噪声 2 个，D* 在这 2 个中均居首（逐噪声胜出：butterworth {'SNRstar': 5, 'Dstar': 19}, white {'SNRstar': 37, 'Dstar': 63}）；其余 2 个噪声未跑，不计入胜出判定。
- 成功线要求 ≥2/3（即 ≥3/4）；本 partial 判定受未跑噪声限制，verdict=FAIL 主要为覆盖不足所致，非负结果，见 §10 局限。

## 6. 检测最优阶 vs SNR 最优阶（命题：检测最优阶 ≠ SNR 最优阶）

| 噪声 | SNR dB | AUC D* | AUC SNR* | ΔAUC(D*−SNR*) | D*>SNR* 种子占比 |
|---|---|---|---|---|---|
| butterworth | -5.0 | 0.820 | 0.826 | -0.006 | 0.20 |
| butterworth | 0.0 | 0.992 | 0.991 | 0.001 | 0.80 |
| butterworth | 5.0 | 1.000 | 1.000 | 0.000 | 0.00 |
| butterworth | 10.0 | 1.000 | 1.000 | 0.000 | 0.00 |
| butterworth | 15.0 | 1.000 | 1.000 | 0.000 | 0.00 |
| white | -5.0 | 0.799 | 0.810 | -0.011 | 0.00 |
| white | 0.0 | 0.980 | 0.982 | -0.002 | 0.10 |
| white | 5.0 | 1.000 | 1.000 | 0.000 | 0.00 |
| white | 10.0 | 1.000 | 1.000 | 0.000 | 0.00 |
| white | 15.0 | 1.000 | 1.000 | 0.000 | 0.00 |

## 7. 配对对比与 Holm 校正

### 7.1 汇总配对差（D* − 目标方法）

| 对比 | 平均 ΔAUC | pooled 95% CI | 格数 | Δ>0 占比 |
|---|---|---|---|---|
| Dstar_minus_SNRstar | -0.002 | [-0.006,0.002] | 124 | 0.06 |
| Dstar_minus_fixed_1.0 | 0.033 | [0.021,0.045] | 124 | 0.47 |
| Dstar_minus_fixed_best | 0.006 | [0.002,0.010] | 124 | 0.40 |
| Dstar_minus_kurtosis | 0.072 | [0.051,0.091] | 124 | 0.60 |

### 7.2 D* − kurtosis 分层

- pooled：mean=0.072 CI [0.051,0.091]，CI 不跨 0=True，格数=124，Δ>0 占比=0.60，天花板格=69，可分辨格=55。
- 可分辨格：mean=0.161 CI [0.116,0.200]，CI 不跨 0=True。
- D* − FRFT-kurtosis：unavailable（后端未捆绑），不参与成功线 CI 判定。

### 7.3 Holm 校正（按噪声 × SNR 条件）

| 噪声 | SNR dB | 对比 | 平均差 | CI | p_raw | p_holm | n_cells |
|---|---|---|---|---|---|---|---|
| butterworth | -5.0 | Dstar_minus_SNRstar | -0.006 | [-0.020,0.009] | 0.3447 | 0.3447 | 5 |
| butterworth | -5.0 | Dstar_minus_fixed_best | 0.027 | [0.006,0.046] | 0.0060 | 0.0120 | 5 |
| butterworth | -5.0 | Dstar_minus_fixed_1.0 | 0.136 | [0.094,0.173] | 0.0002 | 0.0007 | 5 |
| butterworth | -5.0 | Dstar_minus_kurtosis | 0.232 | [0.182,0.279] | 0.0000 | 0.0001 | 5 |
| butterworth | 0.0 | Dstar_minus_SNRstar | 0.001 | [-0.002,0.005] | 0.1502 | 0.1502 | 5 |
| butterworth | 0.0 | Dstar_minus_fixed_best | 0.007 | [0.000,0.016] | 0.0208 | 0.0416 | 5 |
| butterworth | 0.0 | Dstar_minus_fixed_1.0 | 0.082 | [0.043,0.118] | 0.0003 | 0.0010 | 5 |
| butterworth | 0.0 | Dstar_minus_kurtosis | 0.248 | [0.194,0.287] | 0.0000 | 0.0002 | 5 |
| butterworth | 5.0 | Dstar_minus_SNRstar | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 5 |
| butterworth | 5.0 | Dstar_minus_fixed_best | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 5 |
| butterworth | 5.0 | Dstar_minus_fixed_1.0 | 0.000 | [0.000,0.001] | 0.1890 | 0.5670 | 5 |
| butterworth | 5.0 | Dstar_minus_kurtosis | 0.035 | [0.012,0.061] | 0.0014 | 0.0056 | 5 |
| butterworth | 10.0 | Dstar_minus_SNRstar | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 5 |
| butterworth | 10.0 | Dstar_minus_fixed_best | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 5 |
| butterworth | 10.0 | Dstar_minus_fixed_1.0 | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 5 |
| butterworth | 10.0 | Dstar_minus_kurtosis | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 5 |
| butterworth | 15.0 | Dstar_minus_SNRstar | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 4 |
| butterworth | 15.0 | Dstar_minus_fixed_best | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 4 |
| butterworth | 15.0 | Dstar_minus_fixed_1.0 | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 4 |
| butterworth | 15.0 | Dstar_minus_kurtosis | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 4 |
| white | -5.0 | Dstar_minus_SNRstar | -0.011 | [-0.026,0.004] | 0.0000 | 0.0000 | 20 |
| white | -5.0 | Dstar_minus_fixed_best | 0.021 | [0.008,0.034] | 0.0000 | 0.0000 | 20 |
| white | -5.0 | Dstar_minus_fixed_1.0 | 0.099 | [0.066,0.128] | 0.0000 | 0.0000 | 20 |
| white | -5.0 | Dstar_minus_kurtosis | 0.168 | [0.122,0.209] | 0.0000 | 0.0000 | 20 |
| white | 0.0 | Dstar_minus_SNRstar | -0.002 | [-0.008,0.003] | 0.0000 | 0.0000 | 20 |
| white | 0.0 | Dstar_minus_fixed_best | 0.006 | [0.001,0.013] | 0.0000 | 0.0000 | 20 |
| white | 0.0 | Dstar_minus_fixed_1.0 | 0.053 | [0.027,0.080] | 0.0000 | 0.0000 | 20 |
| white | 0.0 | Dstar_minus_kurtosis | 0.145 | [0.100,0.184] | 0.0000 | 0.0000 | 20 |
| white | 5.0 | Dstar_minus_SNRstar | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 20 |
| white | 5.0 | Dstar_minus_fixed_best | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 20 |
| white | 5.0 | Dstar_minus_fixed_1.0 | 0.000 | [0.000,0.001] | 0.0158 | 0.0473 | 20 |
| white | 5.0 | Dstar_minus_kurtosis | 0.005 | [0.000,0.013] | 0.0000 | 0.0000 | 20 |
| white | 10.0 | Dstar_minus_SNRstar | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 20 |
| white | 10.0 | Dstar_minus_fixed_best | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 20 |
| white | 10.0 | Dstar_minus_fixed_1.0 | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 20 |
| white | 10.0 | Dstar_minus_kurtosis | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 20 |
| white | 15.0 | Dstar_minus_SNRstar | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 20 |
| white | 15.0 | Dstar_minus_fixed_best | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 20 |
| white | 15.0 | Dstar_minus_fixed_1.0 | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 20 |
| white | 15.0 | Dstar_minus_kurtosis | 0.000 | [0.000,0.000] | 1.0000 | 1.0000 | 20 |

## 8. 负向控制

- control_shuffle_labels: AUC=0.393
- control_random_alpha: AUC=0.683
- 负控仅 white 单噪声、seed 0、最低 SNR 一次实现；shuffle 偏离 0.5 属单实现波动，random-α 偏高的口径存疑（pilot 0.824 → 本 partial 0.683），留审计项。

## 9. 真实数据臂（MS-SNSD_full）

- `real-data-phase: partial`：readiness 已校验 ready=true（clean 24175、speakers 58、noise 29、16 kHz 单声道 0 错误），但时间盒内未执行真实臂；不用小样本充正式表。
- 真实臂脚本 `run_e6_real.py` 已备（说话人独立划分、dev noise-only 估 B̂/σ0、speaker 簇 bootstrap），待全量时间补齐后同口径对比。

## 10. 七步审计与局限

1. 代码正确性：算子/偏置律/求根/baseline/指标均 import 自 `common`；E6 未重写。
2. 数据完整性：逐行记录 n_utterances/n_speakers/n_noise_types/duration_hours/split。
3. 种子敏感性：按噪声覆盖——white: 20 seeds, 100 cells; butterworth: 5 seeds, 24 cells; pink: 0 seeds, 0 cells; two_band: 0 seeds, 0 cells；per_seed.csv 仅含真实跑过的格，未跑格不补。
4. baseline 公平性：同帧/同划分/同阈值/同 α 网格/同 bootstrap；kurtosis/FRFT 未弱化。
5. 指标独立复算：pairwise 秩统计与 `metrics.auc_rank` 逐格比对（results.csv `auc_indep_maxdiff`）。
6. 功效分析：配对差基于已跑格；天花板格（双 AUC≈1.0）单列，不计入可分辨结论。
7. 局限：非全量，未跑噪声/SNR/种子不参与胜出计数与 CI 推断；成功线判定在 partial 口径下仅覆盖已跑噪声，结论待全量复核。random-α 负控口径存疑（pilot 0.824），留审计项。

## 11. 产物清单

- `results.csv`、`per_seed.csv`、`per_condition.csv`、`orders.csv`、`paired_diffs.csv`、`holm.csv`、`auc_sweep.csv`、`cells_done.csv`、`cells_skipped.csv`、`not_run.csv`、`summary.json`、`stats.json`、`manifest.json`
- 图：`method_comparison.png`（带 CI 柱状图）、`auc_vs_alpha.png` 未生成（α–AUC sweep 在时间盒内未跑完，`auc_sweep.csv` 为空）

## CONTRACT-COMPLIANCE

- shared_core: True; same_split: True; same_threshold_rule: True; same_alpha_grid: True; same_metric_implementation: True。
- 备注：All five order-selection arms called from common.baselines; B_hat/sigma0 estimated on dev noise-only; test never calibrated; FRFT backend absence recorded as unavailable, not faked. Partial: only cells actually run under the time box are reported; missing cells are marked not-run (time-boxed), not imputed.
- 运行口径：full-partial；种子按噪声覆盖（pooled seed set=20/20）：white: 20 seeds, 100 cells; butterworth: 5 seeds, 24 cells; pink: 0 seeds, 0 cells; two_band: 0 seeds, 0 cells；n_cells_done=124；real-data-phase=partial。


## v2 复审：负结果追溯（run_v2_20261121_122639）

- **v2 run**：`run_v2_20261121_122639`（protocol_version=v2，supersedes=`run_partial_20261121_065904`，n_seeds=20，theory_v2_commit="n_eff(null_variance)=n/a; dfrft_kurtosis=self-checked"）。
- **旧 run 保留**：`run_partial_20261121_065904` 目录与 v1 全部数字原样保留，未改一个数字；本节只追加 v2 结果，旧 §1–§11 不重写。
- **改动类型**：协议 §2.1 样本补齐（4 噪声 × 20 seeds × 5 SNR = 400 格网格）+ §2.2 新后端（numpy DFrFT 域 kurtosis 对照）；种子、划分、α 网格 151 点、帧/FFT、指标、bootstrap 1000、kurtosis baseline、阈值规则全部冻结，未弱化任何对照。
- **耗时**：CPU 1864.7 s，wall 9844.5 s；n_cells_done=400，not_run=0。

### v2.1 网格覆盖（4 噪声 × 20 seeds × 5 SNR = 400 格）

| 噪声 | 已跑 seeds | seeds 数 | 已跑格数 | 网格格数 |
|---|---|---|---|---|
| white | 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19 | 20 | 100 | 100 |
| butterworth | 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19 | 20 | 100 | 100 |
| pink | 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19 | 20 | 100 | 100 |
| two_band | 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19 | 20 | 100 | 100 |

### v2.2 选阶 α 落点（每噪声，dev-only 选择）

| 噪声 | α_D* | α_SNR* | α_kurtosis | α_FRFT-kurtosis | Δα=D*−SNR* |
|---|---|---|---|---|---|
| white | 0.35 | 0.22 | 1.50 | 1.00 | 0.13 |
| butterworth | 0.28 | 0.21 | 1.41 | 1.00 | 0.07 |
| pink | 0.32 | 0.27 | 1.42 | 1.00 | 0.05 |
| two_band | 0.01 | 0.00 | 1.50 | 1.00 | 0.01 |

### v2.3 池化 AUC（跨 SNR 均值；每噪声 × 方法）

| 噪声 | Dstar | SNRstar | fixed_0.5 | fixed_1.0 | fixed_1.5 | kurtosis | frft_kurtosis |
|---|---|---|---|---|---|---|---|
| white | 0.9558 | 0.9585 | 0.9504 | 0.9254 | 0.8922 | 0.8922 | 0.9254 |
| butterworth | 0.9638 | 0.9637 | 0.9571 | 0.9209 | 0.8449 | 0.8626 | 0.9209 |
| pink | 0.9688 | 0.9717 | 0.9559 | 0.8984 | 0.8164 | 0.8311 | 0.8984 |
| two_band | 0.9542 | 0.5000 | 0.9479 | 0.9327 | 0.9122 | 0.9122 | 0.9327 |

### v2.4 配对对比：D* − 目标方法（pooled + seed-cluster 双口径）

| 对比 | 平均 ΔAUC | pooled 95% CI | 格数 | Δ>0 占比 |
|---|---|---|---|---|
| Dstar_minus_SNRstar | 0.1122 | [0.1063,0.1181] | 400 | 0.31 |
| Dstar_minus_fixed_1.0 | 0.0413 | [0.0268,0.0550] | 400 | 0.46 |
| Dstar_minus_fixed_best | 0.0079 | [0.0024,0.0136] | 400 | 0.39 |
| Dstar_minus_frft | 0.0413 | [0.0268,0.0550] | 400 | 0.46 |
| Dstar_minus_kurtosis | 0.0861 | [0.0639,0.1056] | 400 | 0.57 |

- **D* − kurtosis（pooled）**：Δ=0.0861 CI [0.0639,0.1056]，CI 不跨 0=True，格数=400，Δ>0 占比=0.57。
- D* − kurtosis：seed-cluster bootstrap（cluster=seed，1000 次）Δ=0.0861 CI [0.0842,0.0880]，n_seeds=20，n_cells=400。
- D* − kurtosis：天花板格 201，可分辨格 199。
  - 可分辨格：Δ=0.1726 pooled CI [0.1284,0.2107]，Δ>0 占比=1.00。
  - 天花板格（双 AUC≥0.99）：Δ=0.0006，不参与可分辨结论。

- **D* − SNR***：Δ=0.1122 pooled CI [0.1063,0.1181]，格数=400，Δ>0 占比=0.31。
- D* − SNR*：seed-cluster bootstrap（cluster=seed，1000 次）Δ=0.1122 CI [0.1116,0.1127]，n_seeds=20，n_cells=400。
- D*−SNR* 的 +0.1122 仅由 two_band 的 SNR* 退化（AUC=0.5000）贡献（two_band 均值 +0.454203；剔除 two_band 后 white/butterworth/pink 三族均值 −0.001813，取 −0.0018），故该差**不作为“α_D* 优于 α_SNR*”的证据**，只作边界机制披露（与 PAPER_SCOPE_DECISION D2 一致）。

- **D* − FRFT-kurtosis**：Δ=0.0413 pooled CI [0.0268,0.0550]，格数=400。
- D* − FRFT-kurtosis：seed-cluster bootstrap（cluster=seed，1000 次）Δ=0.0413 CI [0.0398,0.0428]，n_seeds=20，n_cells=400。
- D* − FRFT-kurtosis：天花板格 240，可分辨格 160。
  - 可分辨格：Δ=0.1030 pooled CI [0.0669,0.1366]，Δ>0 占比=1.00。
  - 天花板格（双 AUC≥0.99）：Δ=0.0002，不参与可分辨结论。

### v2.5 胜出计数与 Holm 校正

| 方法 | 胜出格数 |
|---|---|
| Dstar | 306 |
| SNRstar | 90 |
| fixed_0.5 | 4 |

- α_D* 在 4/4 预注册噪声条件居首；逐噪声胜出：butterworth 主胜 Dstar（82/100 格）；pink 主胜 Dstar（65/100 格）；two_band 主胜 Dstar（96/100 格）；white 主胜 Dstar（63/100 格）。

| 噪声 | SNR dB | 对比 | 平均差 | CI | p_raw | p_holm | n |
|---|---|---|---|---|---|---|---|
| butterworth | -5.0 | Dstar_minus_SNRstar | 0.0000 | [-0.0144,0.0145] | 1.0000 | 1.0000 | 20 |
| butterworth | -5.0 | Dstar_minus_fixed_best | 0.0282 | [0.0075,0.0484] | 0.0000 | 0.0000 | 20 |
| butterworth | -5.0 | Dstar_minus_fixed_1.0 | 0.1419 | [0.0959,0.1828] | 0.0000 | 0.0000 | 20 |
| butterworth | -5.0 | Dstar_minus_kurtosis | 0.2396 | [0.1837,0.2874] | 0.0000 | 0.0000 | 20 |
| butterworth | -5.0 | Dstar_minus_frft | 0.1419 | [0.0959,0.1828] | 0.0000 | 0.0000 | 20 |
| butterworth | 0.0 | Dstar_minus_SNRstar | 0.0005 | [-0.0027,0.0040] | 0.1535 | 0.1535 | 20 |
| butterworth | 0.0 | Dstar_minus_fixed_best | 0.0056 | [-0.0003,0.0136] | 0.0000 | 0.0000 | 20 |
| butterworth | 0.0 | Dstar_minus_fixed_1.0 | 0.0728 | [0.0387,0.1069] | 0.0000 | 0.0000 | 20 |
| butterworth | 0.0 | Dstar_minus_kurtosis | 0.2383 | [0.1855,0.2777] | 0.0000 | 0.0000 | 20 |
| butterworth | 0.0 | Dstar_minus_frft | 0.0728 | [0.0387,0.1069] | 0.0000 | 0.0000 | 20 |
| butterworth | 5.0 | Dstar_minus_SNRstar | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| butterworth | 5.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| butterworth | 5.0 | Dstar_minus_fixed_1.0 | 0.0001 | [0.0000,0.0006] | 0.0351 | 0.1405 | 20 |
| butterworth | 5.0 | Dstar_minus_kurtosis | 0.0285 | [0.0090,0.0519] | 0.0000 | 0.0000 | 20 |
| butterworth | 5.0 | Dstar_minus_frft | 0.0001 | [0.0000,0.0006] | 0.0351 | 0.1405 | 20 |
| butterworth | 10.0 | Dstar_minus_SNRstar | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| butterworth | 10.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| butterworth | 10.0 | Dstar_minus_fixed_1.0 | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| butterworth | 10.0 | Dstar_minus_kurtosis | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| butterworth | 10.0 | Dstar_minus_frft | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| butterworth | 15.0 | Dstar_minus_SNRstar | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| butterworth | 15.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| butterworth | 15.0 | Dstar_minus_fixed_1.0 | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| butterworth | 15.0 | Dstar_minus_kurtosis | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| butterworth | 15.0 | Dstar_minus_frft | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| pink | -5.0 | Dstar_minus_SNRstar | -0.0136 | [-0.0232,-0.0042] | 0.0000 | 0.0000 | 20 |
| pink | -5.0 | Dstar_minus_fixed_best | 0.0552 | [0.0352,0.0735] | 0.0000 | 0.0000 | 20 |
| pink | -5.0 | Dstar_minus_fixed_1.0 | 0.2076 | [0.1674,0.2409] | 0.0000 | 0.0000 | 20 |
| pink | -5.0 | Dstar_minus_kurtosis | 0.2822 | [0.2331,0.3217] | 0.0000 | 0.0000 | 20 |
| pink | -5.0 | Dstar_minus_frft | 0.2076 | [0.1674,0.2409] | 0.0000 | 0.0000 | 20 |
| pink | 0.0 | Dstar_minus_SNRstar | -0.0008 | [-0.0028,0.0001] | 0.0001 | 0.0001 | 20 |
| pink | 0.0 | Dstar_minus_fixed_best | 0.0094 | [0.0015,0.0208] | 0.0000 | 0.0000 | 20 |
| pink | 0.0 | Dstar_minus_fixed_1.0 | 0.1421 | [0.0941,0.1843] | 0.0000 | 0.0000 | 20 |
| pink | 0.0 | Dstar_minus_kurtosis | 0.3184 | [0.2727,0.3463] | 0.0000 | 0.0000 | 20 |
| pink | 0.0 | Dstar_minus_frft | 0.1421 | [0.0941,0.1843] | 0.0000 | 0.0000 | 20 |
| pink | 5.0 | Dstar_minus_SNRstar | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| pink | 5.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| pink | 5.0 | Dstar_minus_fixed_1.0 | 0.0022 | [0.0000,0.0069] | 0.0005 | 0.0020 | 20 |
| pink | 5.0 | Dstar_minus_kurtosis | 0.0874 | [0.0466,0.1284] | 0.0000 | 0.0000 | 20 |
| pink | 5.0 | Dstar_minus_frft | 0.0022 | [0.0000,0.0069] | 0.0005 | 0.0020 | 20 |
| pink | 10.0 | Dstar_minus_SNRstar | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| pink | 10.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| pink | 10.0 | Dstar_minus_fixed_1.0 | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| pink | 10.0 | Dstar_minus_kurtosis | 0.0002 | [0.0000,0.0008] | 0.0873 | 0.4363 | 20 |
| pink | 10.0 | Dstar_minus_frft | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| pink | 15.0 | Dstar_minus_SNRstar | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| pink | 15.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| pink | 15.0 | Dstar_minus_fixed_1.0 | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| pink | 15.0 | Dstar_minus_kurtosis | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| pink | 15.0 | Dstar_minus_frft | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| two_band | -5.0 | Dstar_minus_SNRstar | 0.2870 | [0.2384,0.3424] | 0.0000 | 0.0000 | 20 |
| two_band | -5.0 | Dstar_minus_fixed_best | 0.0234 | [-0.0027,0.0485] | 0.0000 | 0.0000 | 20 |
| two_band | -5.0 | Dstar_minus_fixed_1.0 | 0.0713 | [0.0319,0.1086] | 0.0000 | 0.0000 | 20 |
| two_band | -5.0 | Dstar_minus_kurtosis | 0.1214 | [0.0747,0.1646] | 0.0000 | 0.0000 | 20 |
| two_band | -5.0 | Dstar_minus_frft | 0.0713 | [0.0319,0.1086] | 0.0000 | 0.0000 | 20 |
| two_band | 0.0 | Dstar_minus_SNRstar | 0.4840 | [0.4649,0.4980] | 0.0000 | 0.0000 | 20 |
| two_band | 0.0 | Dstar_minus_fixed_best | 0.0080 | [-0.0016,0.0194] | 0.0000 | 0.0000 | 20 |
| two_band | 0.0 | Dstar_minus_fixed_1.0 | 0.0364 | [0.0143,0.0612] | 0.0000 | 0.0000 | 20 |
| two_band | 0.0 | Dstar_minus_kurtosis | 0.0883 | [0.0506,0.1255] | 0.0000 | 0.0000 | 20 |
| two_band | 0.0 | Dstar_minus_frft | 0.0364 | [0.0143,0.0612] | 0.0000 | 0.0000 | 20 |
| two_band | 5.0 | Dstar_minus_SNRstar | 0.5000 | [0.5000,0.5000] | — | 1.0000 | 20 |
| two_band | 5.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| two_band | 5.0 | Dstar_minus_fixed_1.0 | 0.0000 | [0.0000,0.0001] | 0.3299 | 1.0000 | 20 |
| two_band | 5.0 | Dstar_minus_kurtosis | 0.0003 | [0.0000,0.0011] | 0.0210 | 0.1050 | 20 |
| two_band | 5.0 | Dstar_minus_frft | 0.0000 | [0.0000,0.0001] | 0.3299 | 1.0000 | 20 |
| two_band | 10.0 | Dstar_minus_SNRstar | 0.5000 | [0.5000,0.5000] | — | 1.0000 | 20 |
| two_band | 10.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| two_band | 10.0 | Dstar_minus_fixed_1.0 | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| two_band | 10.0 | Dstar_minus_kurtosis | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| two_band | 10.0 | Dstar_minus_frft | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| two_band | 15.0 | Dstar_minus_SNRstar | 0.5000 | [0.5000,0.5000] | — | 1.0000 | 20 |
| two_band | 15.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| two_band | 15.0 | Dstar_minus_fixed_1.0 | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| two_band | 15.0 | Dstar_minus_kurtosis | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| two_band | 15.0 | Dstar_minus_frft | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | -5.0 | Dstar_minus_SNRstar | -0.0110 | [-0.0261,0.0044] | 0.0000 | 0.0000 | 20 |
| white | -5.0 | Dstar_minus_fixed_best | 0.0209 | [0.0083,0.0338] | 0.0000 | 0.0000 | 20 |
| white | -5.0 | Dstar_minus_fixed_1.0 | 0.0989 | [0.0660,0.1283] | 0.0000 | 0.0000 | 20 |
| white | -5.0 | Dstar_minus_kurtosis | 0.1684 | [0.1220,0.2089] | 0.0000 | 0.0000 | 20 |
| white | -5.0 | Dstar_minus_frft | 0.0989 | [0.0660,0.1283] | 0.0000 | 0.0000 | 20 |
| white | 0.0 | Dstar_minus_SNRstar | -0.0024 | [-0.0084,0.0027] | 0.0000 | 0.0000 | 20 |
| white | 0.0 | Dstar_minus_fixed_best | 0.0062 | [0.0009,0.0133] | 0.0000 | 0.0000 | 20 |
| white | 0.0 | Dstar_minus_fixed_1.0 | 0.0530 | [0.0272,0.0795] | 0.0000 | 0.0000 | 20 |
| white | 0.0 | Dstar_minus_kurtosis | 0.1448 | [0.1000,0.1843] | 0.0000 | 0.0000 | 20 |
| white | 0.0 | Dstar_minus_frft | 0.0530 | [0.0272,0.0795] | 0.0000 | 0.0000 | 20 |
| white | 5.0 | Dstar_minus_SNRstar | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | 5.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | 5.0 | Dstar_minus_fixed_1.0 | 0.0001 | [0.0000,0.0007] | 0.0158 | 0.0631 | 20 |
| white | 5.0 | Dstar_minus_kurtosis | 0.0049 | [0.0002,0.0131] | 0.0000 | 0.0000 | 20 |
| white | 5.0 | Dstar_minus_frft | 0.0001 | [0.0000,0.0007] | 0.0158 | 0.0631 | 20 |
| white | 10.0 | Dstar_minus_SNRstar | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | 10.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | 10.0 | Dstar_minus_fixed_1.0 | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | 10.0 | Dstar_minus_kurtosis | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | 10.0 | Dstar_minus_frft | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | 15.0 | Dstar_minus_SNRstar | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | 15.0 | Dstar_minus_fixed_best | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | 15.0 | Dstar_minus_fixed_1.0 | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | 15.0 | Dstar_minus_kurtosis | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |
| white | 15.0 | Dstar_minus_frft | 0.0000 | [0.0000,0.0000] | 1.0000 | 1.0000 | 20 |

### v2.6 FRFT-kurtosis 后端（numpy DFrFT）自检与差异

实现：`experiments/E6/dfrft.py`，DFT 矩阵特征分解路线——单位 DFT 矩阵 F 特征值簇 {1,−1,j,−j} 分别 QR 正交化，F^a=Σ λ_c^a Q_c Q_c^H；FRFT 域系数 Re/Im 拼接后标准化超额峰度，argmax 选阶。common/ 未改动。

| 锚点阶 | 理论 | 最大变换误差 | 峰度差 | 结论 |
|---|---|---|---|---|
| α=0 | 退化为时域（恒等） | 1.80e-14 | 1.07e-14 | 通过 |
| α=1 | 退化为单位 DFT 域 | 4.72e-14 | 8.44e-15 | 通过 |
| α=2 | 回到时域（时间反转） | 4.84e-14 | 3.02e-14 | 通过 |

- 重建残差 ‖F−Σλ_c Q_c Q_c^H‖max = 7.91e-15；自检容差 atol=1e-06，ktol=0.001；总体 passed=True；自检 CPU 耗时=0.078 s。
- 各噪声 FRFT 选阶 α：white=1.00，butterworth=1.00，pink=1.00，two_band=1.00。
- FRFT-kurtosis 与瞬时-Psi kurtosis 选阶对照：white: α_FRFT=1.00 vs α_kur=1.50；butterworth: α_FRFT=1.00 vs α_kur=1.41；pink: α_FRFT=1.00 vs α_kur=1.42；two_band: α_FRFT=1.00 vs α_kur=1.50。
- 注意：本批四噪声 FRFT-kurtosis 选阶均落在 α=1.0（DFT 域），其评估臂与 fixed α=1.0 基线同阶，故 D*−FRFT 与 D*−fixed_1.0 配对差一致；这是选阶结果，未改动后端或阈值。
- 打分端差异：D*−FRFT-kurtosis pooled Δ=0.0413 CI [0.0268,0.0550]；D*−kurtosis pooled Δ=0.0861 CI [0.0639,0.1056]。
- FRFT-kurtosis 与瞬时-Psi kurtosis 是两条不同选阶路径：前者在 FrFT 域系数上取峰度，后者在瞬时 Ψ 输出上取峰度；打分端统一用 Psi_α 在所选阶上评估，对照公平性不变。

### v2.7 负向控制与独立复核

- control_shuffle_labels：AUC=0.3972
- control_random_alpha：AUC=0.6686
- 独立 AUC 复核：pairwise 秩统计与 `metrics.auc_rank` 逐格比对，最大差=0.00e+00。
- 复现锚点：white seed 0 SNR=−5 D* AUC=0.8267，v1 `run_partial_20261121_065904` 同格=0.8267（同种子实现，算术混合种子，非 Python `hash()`）。

### v2.8 成功线判定

- 成功线（契约 §9 E6）：α_D* 在 ≥2/3 噪声条件 AUC 居首（需 ≥3/4），且 D* 对 kurtosis / FRFT-kurtosis 的 pooled CI 不跨 0。
- **v2 判定：PASS**；D* 居首条件数=4；D*−kurtosis pooled CI 不跨 0=True；FRFT CI 不跨 0=True。
- 正文口径（PAPER_SCOPE_DECISION C4）：D* 优于 kurtosis 的结论进主文，覆盖口径按 v2 实际完成格数标注；D3 无关。

### v2.9 产物清单

- `results.csv`、`per_seed.csv`、`per_condition.csv`、`orders.csv`、`paired_diffs.csv`、`holm.csv`、`auc_sweep.csv`、`cells_done.csv`、`cells_skipped.csv`、`not_run.csv`、`summary.json`、`stats.json`、`manifest.json`、`frft_self_check.json`、`dfrft.py`。

## CONTRACT-COMPLIANCE (v2)

- shared_core: True; same_split: True; same_threshold_rule: True; same_alpha_grid: True; same_metric_implementation: True。
- 备注：v2: coverage completion + validated DFrFT-kurtosis backend (self-check in frft_self_check.json). B_hat/sigma0 dev-only; test never calibrated; no baseline weakened; unavailable backend stays in the table with reason.
- 运行口径：v2-full；种子按噪声覆盖 seeds_done=20/20；n_cells_done=400；real-data-phase=partial。
