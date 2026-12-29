# Numerical Verification Protocol — SM-FTEO Adversarial Audit (strengthened)

This document is a self-contained, repeatable protocol. Every threshold below
is a concrete number; every step maps to a script in `numerics/` and a result
JSON. Running `python adversarial_run_all.py` regenerates the reported scenario
numbers with fixed seed `20261120` and writes JSON copies to
`scratch/results_*.json`. Legacy results from the terminated previous round are
preserved under `scratch/legacy/` and were not deleted; the nine legacy
scenario scripts reproduce those files byte-for-byte under the fixed seed.

## 1. Environment and code paths

| Item | Value |
|---|---|
| OS / shell | Windows, PowerShell 5.1 |
| Python | 3.13.18; `numpy 2.5.4`, `scipy 1.18.1`, `sympy 1.14.0`, `mpmath 1.3.0` |
| Protocol root | `D:\SCI_Agent_Workspace\12_SMFTEO_Proof\` |
| Shared module | `numerics/adversarial_common.py` |
| Scenario scripts | `numerics/adversarial_a_broadband.py` … `adversarial_j_sin2_factor.py` |
| Bias sanity (legacy, R=32, preserved) | `numerics/proof_sanity_bias.py` |
| Bias sanity corrected (R=512) | `numerics/proof_sanity_bias_v2.py` |
| Response / optimum sanity | `numerics/proof_sanity_response.py`, `numerics/proof_sanity_optimal_alpha.py` |
| One-click runner | `numerics/adversarial_run_all.py` |
| Standalone diagnostic (not in runner, evidence only) | `numerics/_diag_bias.py` |
| Scenario results | `scratch/results_<tag>.json` |
| Sanity results | `numerics/results_<tag>.json`, `numerics/results_bias_v2.json` |
| Legacy backups | `scratch/legacy/results_*.json` |
| Master seed | `20261120` (`C.SEED`); every generator takes a `numpy.random.Generator` from `C.rng()` |

Run from `numerics/`:

```
python adversarial_run_all.py
```

Individual scenario:

```
python adversarial_a_broadband.py
python adversarial_b_nonstationary.py
python adversarial_b2_ensemble.py
python adversarial_c_cross_term.py
python adversarial_d_discrete.py
python adversarial_e_alpha_boundary.py
python adversarial_f_multicomponent.py
python adversarial_g_cosine_constancy.py
python adversarial_h_scaling_exponent.py
python adversarial_i_statistics.py
python adversarial_j_sin2_factor.py
python proof_sanity_bias_v2.py
```

## 2. Common sampling and preprocessing

| Parameter | Value | Code |
|---|---|---|
| Sampling rate `fs` | 512 Hz | `C.FS` |
| Record length `N` | 2048 samples | `C.N` |
| Time step `dt` | 1/512 s | `C.DT` |
| Repeats `R` | 200 realizations | `C.N_REPEAT` |
| Interior trim | 10% at each end | local `EDGE=0.10`, `interior(y)` in each script |
| PSD estimate (single record) | Welch, Hann window, `nperseg=256`, density scaling | `C.psd` |
| Ensemble PSD | Welch averaged over 50 realizations | `adversarial_b2_ensemble.py`, `adversarial_j_sin2_factor.py` mode c |
| Signal amplitude `a` | 1.0 unless stated | — |
| Default carrier | 20 Hz | — |
| Default noise σ | 0.2 | — |

Interior statistics (mean, std, CV) are computed on the trimmed record; edge
statistics are reported separately only in scenario (d).

## 3. Signal generation

All signals are functions of `t = arange(N)/fs`. Code functions live in
`adversarial_common.py`.

| Label | Formula / parameters | Code function | Used in |
|---|---|---|---|
| Pure cosine | `x = a cos(2π f t)`, `a=1`, `f=20 Hz` | `cosine(a, f)` | control, c, d, e, g, h, i, j |
| AM sine | `x = a(1 + d cos(2π f_m t)) cos(2π f_s t)`, `f_s=20`, `f_m=2 Hz`, `d=0.5` | `am_sine(a, f_s, f_m, depth)` | a |
| Linear chirp | `phase = 2π(f_0 t + ½ k t²)`, `k=(f_1−f_0)/t_end`, `f_0=5 Hz`, `f_1=60 Hz` | `chirp(a, f0, f1)` | a |
| Transient bursts | `x = Σ a e^{−(t−t_s)/τ} cos(2π f(t−t_s)) 1[t≥t_s]`, `t_s={0.35,0.70} s`, `τ=0.15 s`, `f=20 Hz` | `transient(a, f, tau, spike_times)` | a |
| Two-tone | `x = a1 cos(2π f1 t) + a2 cos(2π f2 t)`, `a1=a2=1`, `f1=12 Hz`, `f2=28 Hz` | `two_tone(a1, f1, a2, f2)` | f |

**Optional real speech hook (not executed in this audit).** Load a WAV with
`scipy.io.wavfile.read`, resample to 512 Hz with `scipy.signal.resample_poly`,
normalize to unit RMS, trim to 2048 samples, and feed it as the signal in place
of `cosine`. Record the file name, RMS, and spectral centroid in the report; do
not mix it into the seeded synthetic corpus.

Spectral concentration (narrowband check): fraction of Welch power inside
`f_dom ± 10%`, reported by scenario (a).

## 4. Noise models

All noise generators accept a `Generator` and return a unit-scaled record
rescaled to the requested σ.

| Label | Model / parameters | Code function | Used in |
|---|---|---|---|
| White Gaussian | `n = σ ε`, `ε ~ N(0,1)` | `white(sigma, gen=g)` | b, e, f, i, j |
| Butterworth low-pass | order-4 Butterworth, `f_c=30 Hz` (5 Hz in e, 15 Hz in f), `filtfilt`, rescaled to σ | `butter_low(sigma, fc, order, gen=g)` | b, c(j mode c), e, f |
| Pink 1/f | white spectrum shaped `1/√f`, DC removed, rescaled to σ | `pink(sigma, gen=g)` | b, b2 |
| Two-tone narrowband | two order-2 Butterworth bandpasses, centers `{18,26} Hz` (c: `{15,25} Hz`, BW 4 Hz; e: `{78,84} Hz`, BW 3 Hz), summed, rescaled | `narrowband_pair(sigma, f_centers, bw, gen=g)` | b, b2, c, e |
| Piecewise variance | first half σ, second half `σ√3`; break at 50% | `piecewise_var(sigma, break_frac, var_ratio, gen=g)` | b |
| Modulated variance | `n(t) = σ(1 + 0.8 cos(2π·2t)) ε(t)` | `modulated_var(sigma, f_mod, depth, gen=g)` | b |
| Impulsive | white base σ; Bernoulli spikes `p=0.01`, magnitude `amp·σ`, sign ±1; b: `amp=12`; i: `amp=15`, then post-calibration scale 0.3148 to match white bias | `impulsive(sigma, spike_prob, spike_amp, gen=g)` | b, i |

Non-stationary models must not be summarized by a single record-level PSD;
scenario (b) reports quarter-wise means instead.

## 5. Fractional derivative implementations and boundary handling

Three implementations are registered in `C.IMPLS`; `C.frac_deriv(x, alpha,
impl=...)` dispatches.

| Key | Definition | Boundary handling | Known artefact |
|---|---|---|---|
| `dft` | DFT multiplier: `X̂(ω)·(iω)^α`, inverse DFT; DC multiplier set to 0 | Circular (periodic) boundary; record treated as one period | DC component removed at α=0; wrap-around correlation between ends |
| `gl` | Grünwald–Letnikov causal convolution, weights `w_0=1`, `w_j = w_{j−1}(1−(α+1)/j)`, scaled by `dt^{−α}` | Zero initial past; left edge has no earlier samples | Causal truncation bias at small α; right edge untouched |
| `rl` | Riemann–Liouville: `m=ceil(α)`, `β=m−α`, fractional integral kernel `t^{β−1}/Γ(β)`, then `m` ordinary gradients | Zero initial past on a finite interval; RL initial-value term retained | Singular kernel near t=0; retained initial-value term on constants; gradient discretization |

The operator under audit:

```
Ψ_α(x) = (D^α x)² − x · D^{2α} x
```

implemented by `C.psi(x, alpha, impl, dt)`. `D^{2α}` uses the same
implementation; when `2α > 1` the RL path takes `m = ceil(2α)`.

## 6. Normalization conventions (fixed, one formula per convention)

**Two-sided angular PSD `S₂(ω)`** (even in ω,
`E[n²]=(1/2π)∫S₂ dω`):

```
M(α) = (1/2π) ∫_{-∞}^{∞} S₂(ω)|ω|^{2α} dω
B(α) = (1 − cos πα) M(α) = 2 sin²(πα/2) M(α)
```

**One-sided cyclic-frequency PSD `P(f)`** (Welch density,
`∫₀^∞ P(f) df = E[n²]`; `ω=2πf`):

```
M(α) = ∫₀^∞ P(f)(2πf)^{2α} df
B(α) = 2 sin²(πα/2) M(α)
```

Single-tone anchor: `Ψ_s = sin²(πα/2) a_s² ω_s^{2α}`. The signal constant
carries one `sin²`; the bias constant carries `2 sin²`; the factor of two is
the `cos²` time average in the signal second moment. The `sin²` cancels only
in the ensemble expectation ratio:

```
SNR_exp = Ψ_s / B(α) = a_s² ω_s^{2α} / (2 M(α)).
```

Code helpers: `C.angular_integrand_derived(P, f, α)` =
`2 sin²(πα/2) P (2πf)^{2α}`; `C.angular_integrand_claimed(P, f, α)` =
`P (2πf)^{2α+2}` (the audited wrong kernel); `C.angular_integral`
trapezoidal over cyclic frequency `f`.

## 7. α grids

| Purpose | Grid | Code |
|---|---|---|
| Main scenario sweep | α ∈ [0.0, 1.5], step 0.01 | script-local `ALPHA_GRID` in e, f |
| Point checks | α ∈ {0.2, 0.3, 0.6, 0.9, 1.0, 1.2} | per-script `ALPHAS` |
| Exponent-fit rows | α ∈ {0.4, 0.8, 1.2} | h |
| Singularity rows (j.d) | α ∈ {0, 1e-6, 1e-4, 1e-3, 0.01, 0.05, 0.1, 0.3, 0.6}; endpoint α ∈ {1.9, 2.0, 2.1} | j mode d |
| Frequency grid for exponent fit | 12 log-spaced points, 5–40 Hz | script-local `F_GRID` in h |
| Amplitude grid | `a ∈ {0.5, 0.75, 1.0, 1.5, 2.0}` | script-local `A_GRID` in h |

## 8. Estimators and statistics

For each realization `r` and interior record:

- Record statistic: `ψ^{(r)} = mean( Ψ_α(x^{(r)}) )` (trimmed mean).
- Mean: `E[Ψ] = (1/R) Σ ψ^{(r)}`.
- Variance: `Var(Ψ) = (1/(R−1)) Σ (ψ^{(r)} − E[Ψ])²`.
- CV: `sqrt(Var)/|E[Ψ]|`; reported `null` when `|E[Ψ]| ≤ 1e-6`.
- MSE against an analytic anchor `μ`: `(1/R) Σ (ψ^{(r)} − μ)²`; bias =
  `E[Ψ] − μ`.
- Cross term (scenario c, j.b):
  `q^{(r)} = Ψ(s+n)^{(r)} − Ψ(s)^{(r)} − Ψ(n)^{(r)}`; report mean `q`, mean
  `|q|`, ratios `mean|q|/|EΨ(s)|`, `mean|q|/|EΨ(n)|`. In j.b the same
  decomposition is computed per non-overlapping window of the stated length.
- Detection (scenario i): threshold `τ` = 95th percentile of noise-only
  `ψ^{(r)}`; `P_detect = fraction` of signal-present realizations with
  `ψ > τ`; `P_fa = fraction` of noise-only realizations with `ψ > τ`.
- Bias integrals (scenario b, b2, j.c):
  - `B_claim(α) = ∫ P(f)(2πf)^{2α+2} df` (audited wrong kernel);
  - `B_derived(α) = 2 sin²(πα/2) ∫ P(f)(2πf)^{2α} df`;
  - b2 and j.c use a 50-realization ensemble-averaged Welch `P(f)`; scenario b
    legacy uses one representative realization and is retained as a
    measurement-condition record.
- Bias term decomposition (proof_sanity_bias_v2):
  `E[(D^αn)²]` compared to `M(α)`, `E[n D^{2α}n]` compared to
  `cos(πα) M(α)`; report z-score `(B_MC − B_ana)/SE`.

## 9. Optimum-order localization

Scenario (f) uses the claimed objective per tone and jointly:

```
R_j(α) = a_j² ω_j^{2α+2} / B_claim(α)
R_joint(α) = (Σ a_j² ω_j^{2α+2}) / B_claim(α)
```

1. **Grid search:** evaluate on the 0.01 grid; record `argmax`.
2. **Parabolic interpolation:** at the interior grid maximum `i`, fit a
   parabola to `(i−1, i, i+1)`; refined optimum
   `α* = α_i + ½(y0−y2)/(y0−2y1+y2)·Δα`. If the max is at a boundary, report
   the boundary value and flag `argmax_on_boundary`.
3. **First-order condition root (S3):** define
   `g(α) = E_{N_α}[log ω] − log ω_s`, with
   `N_α(ω) ∝ N(ω)ω^{2α}`; solve `g(α)=0` by bisection on the grid (tolerance
   1e-4 in α). For two tones, solve against `log ω_1` and `log ω_2` separately.
4. **Comparison:** report `|α*_grid − α*_parabolic|` and
   `|α*_parabolic − α_FOC|`; a passed optimum must satisfy both gaps `< 0.01`.
   Boundary maxima are reported as such; they are not counted as interior
   first-order solutions.

## 10. Assertion pass/fail thresholds

| ID | Assertion under test | Pass threshold | Fail marker | Script | Result JSON |
|---|---|---|---|---|---|
| T1 | Pure cosine Ψ matches analytic anchor `a²ω^{2α}sin²(πα/2)` | `\|Ψ̂/μ_analytic − 1\| < 0.05` | ratio outside [0.95, 1.05] | a, d, g | results_a / d / g |
| T1b | Pure cosine Ψ matches claimed `a²ω^{2α+2}` | `\|Ψ̂/(a²ω^{2α+2}) − 1\| < 0.03` | ratio outside [0.97, 1.03] | a, h | results_a / h |
| T2 | Cross term negligible | `mean\|cross\|/\|EΨ(s)\| < 0.10` | ratio ≥ 0.10 | c, j.b | results_c / results_j |
| T2b | Claimed SNR matches measured `EΨ(s)/EΨ(n)` | `\|SNR_meas/SNR_claim − 1\| < 0.15` | factor outside [0.85, 1.15] | c | results_c |
| T3 | Noise bias matches claimed integral | `\|EΨ/B_claim − 1\| < 0.05` | outside [0.95, 1.05] | b | results_b |
| T3b | Noise bias matches derived stationary anchor | `\|EΨ/B_derived − 1\| < 0.05` | outside [0.95, 1.05] | b, b2 | results_b / results_b2 |
| T4 | Bias removal residual | `\|E[Ψ−B]\|/B < 0.05` | ≥ 0.05 | b | results_b |
| T4b | Within-record stationarity | quarter range `< 0.10·EΨ` | range ≥ 0.10·EΨ | b | results_b |
| T5 | Pure-cosine time constancy | CV < 0.01 and `max\|Ψ−mean\|/μ_analytic < 0.05` | either exceeded | g | results_g |
| T6 | Scaling exponent CI contains predicted value | predicted p inside 95% CI; CI width < 0.15 | outside CI or width ≥ 0.15 | h | results_h |
| T7 | Boundary/edge artefact | edge−interior `< 0.10·μ_analytic`; interior ratio within 5% | either exceeded | d | results_d |
| T8 | Optimum interior consistency | `\|α*_parabolic − α_FOC\| < 0.01`; gap to grid max `< 0.01` | ≥ 0.01 or boundary flag | e, f | results_e / f |
| T9 | Detection performance | `P_detect ≥ 0.90`; `P_fa ∈ [0.025, 0.075]` | detection < 0.90 or FA out of band | i | results_i |
| T10 | Estimator usability | CV < 1.00 | CV ≥ 1.00 flagged unusable | i | results_i |
| T11 | Factor-2 raw subtraction unbiased | residual after `Z=Ψ−B_true` / B_true < 0.05; single-sin² subtraction expected at 0.50 | residual ≥ 0.05 | j.a | results_j |
| T12 | Short-window cross negligence | `mean\|Q\|/Ψ(s) < 0.10` and fraction over band < 0.10 | either exceeded | j.b | results_j |
| T13 | Wrong-kernel bias match | `EΨ/B_wrong` and `SNR_wrong/SNR_true` reported; derived kernel must match within 5% | derived outside [0.95, 1.05] | j.c | results_j |
| T14 | Endpoint singularity handled | raw quotient at α=0 reported as 0/0; cancelled limit finite; factor `2sin²` stable vs `1−cos` | direct quotient evaluated as finite | j.d | results_j |
| T15 | Corrected MC bias vs closed form | `\|B_MC/B_ana − 1\| < 0.05` | outside [0.95, 1.05] | proof_sanity_bias_v2 | results_bias_v2 |

## 11. Per-scenario procedure

### 11.1 (a) Broadband / chirp / transient — `adversarial_a_broadband.py`

1. Generate the four signals in §3 with α=0.6.
2. For each, compute interior mean, std, CV, spectral concentration; evaluate
   T1 and T1b against `f_dom` (carrier; chirp midpoint 32.5 Hz; transient
   20 Hz).
3. Record `Ψ/analytic` and `Ψ/claimed`; flag T1b failure if the claimed ratio
   is outside [0.97, 1.03].

### 11.2 (b) Non-stationary noise — `adversarial_b_nonstationary.py`

1. For each noise model: 200 realizations; one representative realization for
   the Welch PSD and `B_claim`, `B_derived`.
2. Per realization: interior mean Ψ; quarter-wise means; samplewise
   `max(Ψ−B,0)` and `Ψ/B−1` for both B definitions.
3. Aggregate `EΨ`, across-repeat SD, within-record CV, quarter range; apply
   T3, T3b, T4, T4b.

### 11.3 (b2) Stationary ensemble-PSD anchor — `adversarial_b2_ensemble.py`

1. For the four stationary models, average the Welch PSD over 50 realizations.
2. Compute `M(α)`, `B_derived` and `B_claim` from the averaged PSD.
3. 200 repeats of `EΨ(n)`; apply T3b against the ensemble anchor. This script
   isolates PSD-estimation fluctuation from the bias-law check.

### 11.4 (c) Cross terms — `adversarial_c_cross_term.py`

1. Signal fixed at 20 Hz; noise narrowband 15/25 Hz.
2. SNR grid {10, 3, 0, −3} dB; `σ = sqrt(a²/2 / 10^{SNR/10})`.
3. 200 repeats; decompose each realization into Ψ(s), Ψ(n), Ψ(s+n), cross;
   apply T2, T2b.

### 11.5 (d) Discrete implementations — `adversarial_d_discrete.py`

1. Pure cosine 20 Hz; α ∈ {0.2, 0.6, 1.0}; three implementations.
2. Split full record into edge (first+last 10%) and interior; report both
   means and interior CV; apply T7.

### 11.6 (e) Boundary optima — `adversarial_e_alpha_boundary.py`

1. Verify Ψ₀ ≡ 0 on pure cosine and on a noisy record (tolerance 1e-9); record
   claimed S1 value at α=0.
2. Sweep `R(α)` on [0, 1.5] step 0.01 for the low-pass 5 Hz and high-frequency
   78–84 Hz cases; report endpoint values, argmax, boundary flag, monotonicity.

### 11.7 (f) Multicomponent — `adversarial_f_multicomponent.py`

1. Two tones 12/28 Hz; low-pass 15 Hz noise; PSD from one realization.
2. Compute R_12, R_28, R_joint on the grid; parabolic α* per §9; solve the S3
   condition against each `log ω_j`.
3. At α ∈ {0.3, 0.6, 0.9}: measured mean Ψ, sum of per-tone analytic anchors,
   residual, time std, `std/mean`; apply T8 and the 0.10 cross-oscillation
   threshold.

### 11.8 (g) Cosine constancy — `adversarial_g_cosine_constancy.py`

1. Pure cosine; three implementations; α ∈ {0.3, 0.6, 1.0}.
2. Report mean, std, CV, max deviation over analytic anchor; apply T5.

### 11.9 (h) Exponent fits — `adversarial_h_scaling_exponent.py`

1. Frequency: 12 log-spaced carriers 5–40 Hz; α ∈ {0.4, 0.8, 1.2}; DFT
   interior means.
2. Fit `log Ψ = c + p log ω` (`scipy.stats.linregress`); 95% CI
   `p ± t_{0.975,10}·SE`; check claimed `2α+2` and anchor `2α`; apply T6.
3. Amplitude: 5 amplitudes at 20 Hz; fit `log Ψ = c + q log a`; expected q=2.

### 11.10 (i) Estimator statistics — `adversarial_i_statistics.py`

1. Calibrate impulsive scale against white mean bias at α=0.6 over 80
   calibration repeats; report scale.
2. α grid {0.0, 0.3, 0.6, 0.9, 1.2}; 200 repeats per α per noise model;
   record E, Var, CV, mean SNR, p95 threshold, P_detect, P_fa.
3. Regress `log Var Ψ(n)` on α; report slope.
4. Flag ranking inversion when the mean-SNR order disagrees with the P_detect
   order by more than 0.05 in detection; apply T9, T10.
5. Search note: impulsive grid `p ∈ {0.005,0.01,0.02,0.03}` ×
   `amp ∈ {10,15,20,25,30}` at α=0.6, record-mean statistic; any
   high-mean/unusable finding outside this grid must be reported as out of
   scope.

### 11.11 (j) sin² non-cancellation modes — `adversarial_j_sin2_factor.py`

1. **j.a factor-2 subtraction:** estimate `M̂=E[(D^αn)²]` over 200 repeats;
   form `B_true=2sin²·M̂`, `B_half=sin²·M̂`; subtract each from `EΨ(s+n)`;
   report normalized residual, the two expectation SNRs and the inflation
   factor; apply T11.
2. **j.b short-window cross term:** windows {2048, 512, 128, 32} samples;
   per window compute `Q=Ψ(s+n)−Ψ(s)−Ψ(n)` with the window-local DFT
   multiplier; report mean Q, mean |Q|, `|Q|/Ψ(s)`, fraction over the 0.10
   band; apply T12.
3. **j.c wrong kernel:** 50-realization ensemble PSD of LP 30 Hz; compute
   `B_true=2sin²·M`, `B_wrong=∫P(f)(2πf)^{2α+2}df`, `B_nofactor=M`; 200-repeat
   `EΨ(n)`; report ratios and the two SNRs; apply T13.
4. **j.d singularity:** α grid in §7; discrete-white flat-PSD moment
   `M(α)=(2σ²/fs)(2π)^{2α}(fs/2)^{2α+1}/(2α+1)`; report raw quotient
   `Ψ(s)/B`, cancelled limit `a²ω_s^{2α}/(2M)`, the `1−cosπα` vs `2sin²`
   relative gap; check α=2 operator annihilation (`max|Ψ₂|`, mean at
   1.9/2.0/2.1); apply T14.

### 11.12 Bias sanity corrected — `proof_sanity_bias_v2.py`

1. Band-limited white `|ω|<8π` and pink 1/f on [0.5, 4] Hz; α ∈
   {0.25, 0.50, 0.75}; N=8192, T=10 s, R=512, 20% edge trim, seed 20261120.
2. Closed-form `M(α)`; `B_ana=(1−cosπα)M`; MC term decomposition
   `E[(D^αn)²]`, `E[nD^{2α}n]`; report SE, z-score, relative error; apply T15.
3. The legacy `proof_sanity_bias.py` (R=32) is retained for traceability; its
   white α=0.5 6.76% miss is documented in COUNTEREXAMPLES §5 as finite-sample
   scatter, not a formula error.

## 12. Output contract

Each scenario script prints one JSON object to stdout;
`adversarial_run_all.py` saves it under `scratch/results_<tag>.json`. Every
row contains the measured values, the predicted values, the applied threshold,
and the pass/fail-relevant ratio. Numbers in `COUNTEREXAMPLES.md` are copied
from these JSON files; do not hand-edit reported measurements. Sanity scripts
write their own JSON next to themselves in `numerics/`.

## 13. Reproduction checklist

- [ ] `python -c "import numpy, scipy; print(numpy.__version__, scipy.__version__)"`
      shows 2.5.4 / 1.18.1.
- [ ] `python adversarial_run_all.py` exits 0 and lists eleven `[OK]` lines.
- [ ] Eleven `scratch/results_*.json` files exist and parse as JSON.
- [ ] `python proof_sanity_bias_v2.py` writes `numerics/results_bias_v2.json`;
      white rows pass T15 within 5%.
- [ ] Re-running the runner produces identical reported means to the printed
      precision (fixed seed).
- [ ] Legacy files in `scratch/legacy/` are unchanged; old
      `numerics/results_bias.json`, `results_response.json`,
      `results_optimal_alpha.json` remain on disk.
- [ ] No script reads files outside `numerics/` and `scratch/`; no scenario
      writes to `03_Proofs`, `04_Experiments`, or `05_Manuscript`.
