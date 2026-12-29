# F-12 provenance note — E3 persisted FAR table

Artifact: `e3_far_persisted.csv` (six rows, aligned to manuscript `tab:far`).

## Source
- File: `E3\results.csv` (run `run_full_20261121_052853`).
- Columns used: `arm`, `train_noise`, `test_noise`, `n_h0`,
  `emp_far_test_01`, `emp_far_test_05`, `control_tag`, `ns_mode`.
- Scope filter: `control_tag == "main"` AND `ns_mode` empty (stationary
  synthetic rows). The non-stationary rows (`ns_mode` in {piecewise, am_mod},
  120 per arm) are excluded, matching `tab:far`.

## Formula
- Per-row false alarms: `fp_b = round(emp_far_test_b * n_h0)`, b in {01, 05}.
- Pooled FAR: `FAR_b = sum(fp_b) / sum(n_h0)` over the subset.
- CI: Wilson 95% binomial interval on (sum fp, sum n_h0), z = 1.959964.
- CSV stores fractions (0..1); manuscript table reports fraction x 100 (%).

## Denominators (n_h0, 30 null frames/row)
| Subset | arm | n_h0 | fp@1% | fp@5% |
|---|---|---:|---:|---:|
| same-family PSD, pooled | estimated_test | 28,800 | 300 | 1,524 |
| oracle PSD, pooled | oracle_test | 28,800 | 432 | 2,388 |
| transferred, pooled | transferred | 28,800 | 3,273 | 4,920 |
| transferred, diagonal (train=test) | transferred | 7,200 | 108 | 444 |
| transferred, broadband->broadband | transferred | 16,200 | 462 | 1,362 |
| transferred, two-band source | transferred | 7,200 | 1,605 | 1,746 |

Broadband set = {white, butterworth, pink}; two-band source = train_noise
`two_band`.

## Zero-frame / edge handling
- If a subset had n_h0 = 0 the FAR and CI are recorded NaN; no such subset
  occurs here.
- If fp = 0 the Wilson lower bound evaluates to 0; none of these six subsets
  has fp = 0.
- Per-row fp is rounded before pooling (round-half-even on the product);
  pooled counts match `scratch\agents\runtime\audit_report.md` A.2 exactly.

## Cross-check
Recomputed percentages and Wilson bounds match `tab:far` to 2 decimals:
1.04 [0.93,1.17] / 5.29 [5.04,5.56]; 1.50 [1.37,1.65] / 8.29 [7.98,8.62];
11.36 [11.00,11.74] / 17.08 [16.65,17.52]; 1.50 [1.24,1.81] /
6.17 [5.63,6.75]; 2.85 [2.61,3.12] / 8.41 [7.99,8.84]; 22.29 [21.35,23.27] /
24.25 [23.27,25.25]. No conclusion number was changed.
