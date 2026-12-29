# PATCH · W7 R4.7 偏差残差读数替换建议

## 判定
12 个复核读数中，9 项与正文在 |Δ|≤0.0005 内一致；3 项闭环矩定律偏差残差超出闸门，根因为旧 n=200 Monte Carlo 口径（非公式错误、非检测器实现错误）。下列替换以闭环 n=10,000/20,000 复算值为准。

## 落点 A：`sections/sec6_experiments.tex` L1105–1107（正文 P7 行偏差残差句）

### 原文（逐字）
> The closed-form moment bias residual is $-0.32\%$ (Gaussian), $-0.33\%$ (Laplace) and $+0.59\%$ (compound-Gaussian) of $B(\alpha)$.

### 替换句
> The closed-form moment bias residual, evaluated on the pooled dev+test null pool of 20,000 records, is $+0.04\%$ (Gaussian), $-0.10\%$ (Laplace) and $-0.06\%$ (compound-Gaussian) of $B(\alpha)$; all three residuals lie within $\pm0.10\%$, so the second-moment law is retained across matched-PSD non-Gaussian families.

### 替换后对应表行数值（α=0.6，B_ana=4190.1195，合并池 n=20,000）

| 族 | E[ψ] 合并池 | B(α) | 残差（闭环新值） | 正文旧值 |
|---|---|---|---|---|
| Gaussian | 4191.678 | 4190.1195 | +0.04% | −0.32% |
| Laplace | 4186.051 | 4190.1195 | −0.10% | −0.33% |
| compound-Gaussian | 4187.595 | 4190.1195 | −0.06% | +0.59% |

## 无需改动的落点
- 矩 triple `2.9953 / 5.9539 / 12.5630`（sec6 L1089/1093/1097，sec7 L200–202）：闭环复算 2.995319 / 5.953895 / 12.563005，CI 与正文一致。
- 秩 AUC triple `0.8077 / 0.7270 / 0.8163`（sec6 L1089/1093/1097，sec5 L144，sec7 L197–199）：主臂复算 0.8075 / 0.7267 / 0.8158，|Δ|≤0.0005。
- n=10,000 大臂 FAR@1% `1.28% / 0.89% / 0.80%`（sec6 L1102）：复算 1.25% / 0.89% / 0.82%，Wilson 区间与正文重叠。

## 次级同步项（非正文，审稿追踪表）
`audit/verify_1228/A_response_letter.md` L50 的 R4.7 括注仍引用旧残差 `−0.32%…−0.33%…+0.59%`；正文替换后，该处括注应同步改为 `+0.04%…−0.10%…−0.06%`，避免回信与正文数字脱节。

## 备注
- 未改动任何 tex 源文件；本包只读 `13_SMFTEO_Manuscript\**` 与 `12_SMFTEO_Proof\**`。
- 闭环 α=0.45 部署序辅助 AUC（G 0.9539、L 0.8808、C 0.9471）仅备查，不进正文 12 读数。
