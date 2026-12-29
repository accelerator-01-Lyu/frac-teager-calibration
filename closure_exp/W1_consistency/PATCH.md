# W1 Consistency — PATCH sentences and LaTeX rows

All values below are the authoritative recomputed values in `results.json`. Each block states the target file, the role, and the ready-to-paste replacement. The manuscript itself is read-only in this work package; these patches are applied by the organizer.

Notation: `[lo, hi]` on a detection AUC/FAR number is the speaker-cluster percentile bootstrap (95% unless a 90% interval is explicitly labeled). The same physical quantity must carry one identical string across body, SM, reply letter and JSON.

---

## 1. G4 · E9 fixed-point widths (Q15 / Q13 / Q11 / Q9)

**Authoritative strings** (source: `12_SMFTEO_Proof/experiments/E9/e9_paired_ci.json`, verification rerun `recompute.py --block e9`, 2000 resamples, speaker cluster, seed 20261122; point estimate reproduces the persisted artifact to ≤1e-4).

| Width | ΔAUC point | 95% interval | 90% interval |
| --- | --- | --- | --- |
| Q15 | $+0.0011$ | $[-0.0002,\,0.0029]$ | $[-0.0001,\,0.0025]$ |
| Q13 | $+0.0013$ | $[+0.0001,\,0.0033]$ | $[+0.0003,\,0.0029]$ |
| Q11 | $+0.0010$ | $[-0.0002,\,0.0030]$ | $[-0.0000,\,0.0026]$ |
| Q9  | $+0.0066$ | $[+0.0022,\,0.0123]$ | $[+0.0028,\,0.0114]$ |

### 1.1 Body table `tab:fixed` — `sections/sec6_experiments.tex` (~L1366–1369)
Brackets are 95% paired speaker-cluster intervals (caption already states this). Replace the four ΔAUC cells with:

```latex
Q15 & 15 & 0.7008 & $+0.0011$ $[-0.0002,0.0029]$ & 0.3676 & 0.0208 \\
Q13 & 13 & 0.7011 & $+0.0013$ $[+0.0001,0.0033]$ & 0.3676 & not timed \\
Q11 & 11 & 0.7008 & $+0.0010$ $[-0.0002,0.0030]$ & 0.3676 & not timed \\
Q9  &  9 & 0.7064 & $+0.0066$ $[+0.0022,0.0123]$ & 0.3578 & not timed \\
```

### 1.2 Body prose — `sections/sec6_experiments.tex` (~L1334, L1343)
Q15 headline (90% interval, keep the 90% label explicit):

```latex
the Q15 comparison gives $\Delta\mathrm{AUC}=+0.0011$ with a paired speaker-cluster $90\%$
interval $[-0.0001,+0.0025]$.
```

Q9 contrast (state both interval types with their labels):

```latex
the Q9 contrast is $\Delta\mathrm{AUC}=+0.0066$; the $95\%$ interval is
$[+0.0022,+0.0123]$ and the $90\%$ interval is $[+0.0028,+0.0114]$.
```

### 1.3 SM table — `SM/sm_sc_protocol.tex` (~L532–535)
Two interval columns per width (95% then 90%):

```latex
Q15 & $+0.0011$ & $[-0.0002,+0.0029]$ & $[-0.0001,+0.0025]$ \\
Q13 & $+0.0013$ & $[+0.0001,+0.0033]$ & $[+0.0003,+0.0029]$ \\
Q11 & $+0.0010$ & $[-0.0002,+0.0030]$ & $[-0.0000,+0.0026]$ \\
Q9  & $+0.0066$ & $[+0.0022,+0.0123]$ & $[+0.0028,+0.0114]$ \\
```

### 1.4 Abstract — `sections/abstract.tex` (L30)
The Q15 90% interval already matches; keep the 90% label:

```latex
by $0.0011$ (90\% CI $[-0.0001,0.0025]$), no significant difference.
```

### 1.5 Reply letter R4.17 — `submission/response_letter.tex` (L208)
```latex
the Q15 fixed-point contrast is $\Delta\mathrm{AUC}=+0.0011$, $90\%$ CI
$[-0.0001,+0.0025]$, which contains zero.
```

---

## 2. G5 · E3-T legacy / same-family / recalibrated FAR and Pd

**Authoritative values** (source: `12_SMFTEO_Proof/experiments/E3/e3_far_persisted.csv`; `audit/rev/rev_e3t_recal_summary.json`). Eight headline numbers, each with a JSON landing.

| Arm | FAR@1% | FAR@5% | Pd@1% | Pd@5% |
| --- | --- | --- | --- | --- |
| Transferred (legacy, unrecalibrated) | 11.36% [11.00, 11.74] | 17.08% [16.65, 17.52] | 0.818 | 0.868 |
| Estimated-test (same-family) | 1.04% [0.93, 1.17] | 5.29% [5.04, 5.56] | — | — |
| Per-family recalibrated | 0.94% | 4.27% | 0.725 | 0.786 |

### 2.1 Body recalibration table — `sections/sec6_experiments.tex` (~L456)
```latex
Pooled & 28{,}800 & $11.36$ / $17.08$ & $0.818$ / $0.868$ & $0.94$ / $4.27$ & $0.725$ / $0.786$ \\
```

### 2.2 Body prose — `sections/sec7_envelope.tex` (~L100–109)
```latex
The pooled transferred FAR rises to $11.36\%$ at the $1\%$ target and $17.08\%$ at the
$5\%$ target (Pd $0.818$/$0.868$). Per-family recalibration on the test-family dev pool
reads pooled FAR $0.94\%$/$4.27\%$ at the $1\%$/$5\%$ targets and Pd $0.725$/$0.786$; the
estimated-test (same-family) arm is $1.04\%$/$5.29\%$. The transferred point is kept only
as a cost comparison.
```

### 2.3 Reply letter R3.7 — `submission/response_letter.tex` (L168)
```latex
On E3-T the transferred (legacy) arm reads FAR $11.36\%$/$17.08\%$, Pd $0.818$/$0.868$;
the estimated-test same-family arm reads $1.04\%$/$5.29\%$; per-family recalibration on
the test-family dev pool repairs the FAR to $0.94\%$/$4.27\%$ with Pd $0.725$/$0.786$.
The legacy, same-family and recalibrated arms are separate persisted records and are not pooled.
```

---

## 3. G9 · R4.9 AM-FM fit constant K

**Authoritative values** (source: `audit/rev/rev_p6_amfm_fit.csv`; `audit/rev/rev_p6_summary.json` #bound_check). The reported constants $7.50/0.76/0.095$ are the anchor-normalized ratios $K/C_\sigma$ with $C_\sigma=\sin^2(\pi\alpha/2)$; the bound check uses $K/C_\alpha$ with $C_\alpha=\max\{1,(2\alpha)^2/2\}$.

| $\alpha$ | $K$ | $K/C_\sigma$ | $C_\sigma$ | $K/C_\alpha$ | $C_\alpha$ |
| --- | --- | --- | --- | --- | --- |
| 0.2 | 0.7165 | 7.50 | 0.09549 | 0.7165 | 1.0 |
| 0.6 | 0.4976 | 0.76 | 0.65451 | 0.4976 | 1.0 |
| 1.0 | 0.0946 | 0.095 | 1.00000 | 0.0473 | 2.0 |

### 3.1 Body landing — `sections/sec5_theory.tex` (~L47, end of the AM-FM remainder bound paragraph)
```latex
In the AM--FM check ($\alpha\in\{0.2,0.6,1.0\}$, $B_a/\omega_0\in[0.02,0.3]$, 200 repeats),
the fitted coefficient $K$ is normalized against the anchor $C_\sigma=\sin^2(\pi\alpha/2)$;
the ratios $K/C_\sigma$ are $7.50$, $0.76$ and $0.095$ at $\alpha=0.2,0.6,1.0$, respectively.
The fitted coefficient itself remains below the bound constant $C_\alpha=\max\{1,(2\alpha)^2/2\}$,
with $K/C_\alpha=0.7165/0.4976/0.0473$ at the same three orders.
```

### 3.2 Reply letter R4.9 — `submission/response_letter.tex` (L192)
```latex
The fitted coefficient $K$ is normalized against the anchor $C_\sigma=\sin^2(\pi\alpha/2)$;
$K/C_\sigma$ is $7.50$ at $\alpha=0.2$, $0.76$ at $\alpha=0.6$ and $0.095$ at $\alpha=1.0$.
The fitted $K$ itself stays below $C_\alpha=\max\{1,(2\alpha)^2/2\}$: $K/C_\alpha=0.7165/0.4976/0.0473$.
The anchor $C_\sigma$ is a normalization reference and is distinct from the bound constant $C_\alpha$.
```

---

## 4. R1.2 · $\alpha=0$ degenerate boundary reading (clamped-cell treatment)

**Treatment sentence** (target: `sections/sec6_experiments.tex` around the carrier sweep, ~L875; reply letter R1.2 L80).

Persisted selector records (`audit/revD/alpha_vs_carrier_selections.csv`, 187 selections × 3 carriers) carry **no** endpoint clamp at the lower grid limit: the smallest selected order is 0.13 (bootstrap) / 0.15 (base). The $\alpha=0$ endpoint is the degenerate reading at which the multiplier is the identity, $\Psi_\alpha(x)\equiv0$, and AUC is $0.5$ by construction; it certifies the lower admissible grid limit only.

```latex
The $\alpha=0$ endpoint is recorded as a degenerate boundary reading, not a detector
performance and not a baseline comparison: at $\alpha=0$ the multiplier is the identity,
$\Psi_\alpha(x)\equiv0$, and the AUC is $0.5$ for any signal by construction. Cells whose
sweep clamps to a grid endpoint are recorded as clamped, are excluded from the deployment-order
comparison, and the detection conclusion rests on the nearest admissible interior order.
```

The rejected empirical-reference selector that rises to the upper boundary $\alpha=1.50$ is reported separately as a clamped boundary point; it is not a selected operating order.

---

## 5. Other caliber corrections

### 5.1 Mode-(b) proxy distribution — reply letter R1.1 (`response_letter.tex` L78)
Use the bootstrap arm consistently (1000 Hz):

```latex
mode $0.42$, median $0.45$, IQR $0.395$--$0.51$, std $0.099$, range $0.24$--$0.78$,
$44.9\%$ within $0.45\pm0.05$, $17.6\%$ within $0.35\pm0.05$ ($187$ selections, dev-pool bootstrap).
```

The base arm (already in Sec. 6.1) is median $0.45$, IQR $0.40$--$0.51$, range $0.29$--$0.65$, std $0.091$, $47.1\%$ within $0.45\pm0.05$, $11.8\%$ within $0.35\pm0.05$.

### 5.2 GH–energy rank correlation — body `sec6_experiments.tex` L1295; letter L116; SM `sm_rev4.tex` L128
The persisted replay-split Spearman is $0.8663$; the $0.76$ labeled-split value has no persisted landing:

```latex
the per-bin SPP is a genuine per-bin posterior, with rank correlation $\rho=0.866$ to the
frame energy on the $628{,}580$-frame replay split.
```

### 5.3 Low-band quintile AUC — body `sec6_experiments.tex` L1277
```latex
$0.500$--$0.519$ for the high band and $0.482$--$0.503$ for the low band
```

### 5.4 Constrained selector fires — body `sec6_experiments.tex` (~L194)
```latex
the $510$ dev null frames give $3$ fires at $\alpha^\ast=0.48$ (dev-FAR $0.588\%$).
```

### 5.5 Fig. 5 caption — body `sec6_experiments.tex` L337–338 (already aligned; confirm against E4 FAR record)
```latex
$0.010\%$ at $10$~dB and $0.002\%$ at $15$~dB
```

### 5.6 Energy baseline caliber — body `sec6_experiments.tex` L807–808
Replace the mixed-pairing pooled AUC: the per-SNR energy AUCs $0.7253/0.8464/0.9583/0.9930/0.9997$ are the rev4 compare-table Energy rows, so the pooled value is $0.8738$ (not $0.8739$). The org-metrics replay energy set (pooled $0.8739$, per-SNR $0.7141/0.8521/0.9500/0.9889/0.9982$) is a separate persisted record and must not be mixed into this table.

```latex
energy replayed on the same frames gives pooled AUC $0.8738$, per-SNR
$0.7253\slash0.8464\slash0.9583\slash0.9930\slash0.9997$.
```
