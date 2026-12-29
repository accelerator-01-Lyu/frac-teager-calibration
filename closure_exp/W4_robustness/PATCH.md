# W4 PATCH — replacement text for response letter / manuscript

All numbers below trace to `results.json` keys cited in each `%% evidence` line.
Do not paste the evidence comments into the manuscript.

## R7.3 — impulsive noise and device variation (replaces the "Same reply as C5" line)

> On the impulsive-noise and device-variation conditions named in the comment, we ran a dedicated sweep on the held-out test-clean split (120 utterances per condition, three stationary background classes pooled, 2160 null frames per condition, Wilson 95% FAR intervals). Two impulsive families were overlaid on the stationary noise realization at SNR $\{-5,0,+5\}$ dB: Bernoulli–Gaussian impulses (duty $p\in\{0.001,0.01,0.05\}$, peak/background-$\sigma$ ratio $r\in\{5,10\}$) and symmetric $\alpha$-stable noise ($\alpha\in\{1.9,1.5,1.2\}$, unit realized-power scale). At $-5$ dB the heavy Bernoulli–Gaussian tail breaks the 1% operating point: the worst cell ($p=0.05$, $r=10$) reaches FAR $43.15\%$ [41.07, 45.25] with AUC $0.568$, and the $\alpha=1.9$ stable cell reaches FAR $17.27\%$; at $0$ dB only the heaviest Gaussian-impulse cells exceed the nominal point ($3.47$–$4.72\%$), and at $+5$ dB all cells return to $\le 0.28\%$.
%% evidence: results.json#impulsive.records[bg_p0.05_r10_snr-5].deployed.far; results.json#impulsive.records[bg_p0.05_r10_snr-5].deployed.auc; results.json#impulsive.records[stab_a1.9_snr-5].deployed.far; results.json#impulsive.records[bg_p0.05_r10_snr0].deployed.far

> Four device axes were swept with at least three levels each. The **gain-mismatch axis is the one that genuinely breaks the 1% operating point**: a $+6$ dB test-side gain gives FAR $34.44\%$ [32.47, 36.47] at $-5$ dB, $11.25\%$ [9.99, 12.65] at $0$ dB, and $2.13\%$ at $+5$ dB; a $+3$ dB gain gives $18.84\%$ at $-5$ dB and $4.49\%$ at $0$ dB, while negative gains under-fire. A positive spectral tilt also breaks the point at low SNR ($+6$ dB/oct: $17.69\%$ at $-5$ dB, $5.23\%$ at $0$ dB; $+3$ dB/oct: $12.13\%$ at $-5$ dB). Room reverberation (synthetic RIR, T60 $0.2$–$0.6$ s) and the three telephone-band limiters do not add a breakthrough: their worst $0$ dB FAR are $2.13\%$ and $0.23\%$ respectively, with the loss appearing mainly in Pd rather than FAR.
%% evidence: results.json#device.records[gain_p6_snr-5].deployed.far; results.json#device.records[gain_p6_snr0].deployed.far; results.json#device.records[gain_p6_snr5].deployed.far; results.json#device.records[gain_p3_snr-5].deployed.far; results.json#device.records[gain_p3_snr0].deployed.far; results.json#device.records[tilt_p6_snr-5].deployed.far; results.json#device.records[tilt_p6_snr0].deployed.far; results.json#device.records[tilt_p3_snr-5].deployed.far; results.json#device.records[rir_t600.2_snr0].deployed.far; results.json#device.records[band_am_snr0].deployed.far

> Recalibration on dev-side degraded copies returns the FAR to near nominal (impulsive cells $\le 6.06\%$ at $-5$ dB, device cells $\le 8.10\%$ worst case at $-5$ dB and $\le 1.81\%$ at $0$ dB), but under the heavy impulsive tail the inflated null variance raises the threshold and collapses Pd (heavy-tail Bernoulli–Gaussian Pd $0.000$–$0.040$, stable Pd $0.000$–$0.007$); the FAR recovery is therefore bought at a Pd cost, not at a matched operating point.
%% evidence: results.json#impulsive.records[bg_p0.05_r10_snr-5].recalibrated.far; results.json#impulsive.records[bg_p0.05_r10_snr-5].recalibrated.pd; results.json#device.records[gain_p6_snr0].recalibrated.far; results.json#device.records[gain_p6_snr0].recalibrated.pd

### Suggested Sec. 7 table rows (device axis, worst deployed FAR by SNR)

```latex
\begin{tabular}{lccc}
\hline
Axis & FAR $-5$ dB & FAR $0$ dB & FAR $+5$ dB \\
\hline
RIR T60 $0.2$--$0.6$ s & $7.96\%$ & $2.13\%$ & $0.14\%$ \\
Gain $+6$ dB & $34.44\%$ & $11.25\%$ & $2.13\%$ \\
Gain $+3$ dB & $18.84\%$ & $4.49\%$ & $0.46\%$ \\
Bandlimit (3 bands) & $2.27\%$ & $0.23\%$ & $0.05\%$ \\
Tilt $+6$ dB/oct & $17.69\%$ & $5.23\%$ & $0.60\%$ \\
Tilt $+3$ dB/oct & $12.13\%$ & $2.96\%$ & $0.19\%$ \\
\hline
\end{tabular}
```
%% evidence: results.json#device.records[rir_t600.4_snr-5].deployed.far; results.json#device.records[band_am_snr-5].deployed.far; results.json#device.records[band_tel_snr5].deployed.far; results.json#device.records[tilt_p3_snr0].deployed.far; results.json#device.records[tilt_p3_snr5].deployed.far

## R8.7 — frame-length selection rule (replaces the fixed-25 ms non-adaptive statement)

> The frame length is chosen by an executable condition, not fixed by convention. For a candidate window $T$ we rebuild the active mask, the $\psi_\alpha$ scores and the dev-only threshold, then accept $T$ only if (i) the recalibrated deployed FAR@1% lies inside its Wilson 95% nominal interval, (ii) Pd and AUC do not fall below the 25 ms reference by more than the measured margin (AUC drop $\le 0.02$, no Pd loss), and (iii) the envelope stays stationary within the frame ($T B_a$ within bound). On the held-out speech corpus the measured valid range is $16$–$25$ ms with hop $\approx T/2.5$; the measured envelope bandwidth $B_a$ and Eq. (9) sides are: left $|\rho|/[\sin^2(\pi\alpha/2)a^2\omega_0^{2\alpha}]=2.65$–$3.34$, right $C_\alpha(B_a/f_0)^2=0.56$–$0.69$, so the narrowband local expansion is violated on $94$–$99\%$ of frames and the frame-level mapping remains the operative reading. Outside the valid range the failure modes are: at $\le 10$ ms the cross-term $Q$ is insufficiently averaged down (dilution rises as the window shortens), and at $\ge 40$–$50$ ms the envelope is non-stationary inside the frame, with Pd $0.060\to 0.051$ and AUC $0.806\to 0.788$ from $25$ to $50$ ms.
%% evidence: results.json#frame_length.records[win10_hop4].deployed; results.json#frame_length.records[win16_hop6.4].deployed; results.json#frame_length.records[win25_hop10].deployed; results.json#frame_length.records[win40_hop16].deployed; results.json#frame_length.records[win50_hop20].deployed; results.json#frame_length.records[win25_hop10].envelope

### Frame-length table (stationary noise, 0 dB, dev-recalibrated threshold)

```latex
\begin{tabular}{ccccc|ccc}
\hline
$T$ (ms) & Hop (ms) & FAR@1\% & Pd & AUC & $B_a$ (Hz) & left Eq.(9) & right Eq.(9) \\
\hline
10 & 4  & $1.16\%$ & $0.069$ & $0.812$ & $187.5$ & $2.651$ & $0.562$ \\
16 & 6.4 & $0.97\%$ & $0.068$ & $0.812$ & $187.5$ & $2.926$ & $0.562$ \\
25 & 10 & $1.16\%$ & $0.060$ & $0.806$ & $187.5$ & $2.975$ & $0.610$ \\
40 & 16 & $1.20\%$ & $0.058$ & $0.799$ & $187.5$ & $3.300$ & $0.694$ \\
50 & 20 & $0.97\%$ & $0.051$ & $0.788$ & $187.5$ & $3.338$ & $0.673$ \\
\hline
\end{tabular}
```
%% evidence: results.json#frame_length.records[win10_hop4]; results.json#frame_length.records[win16_hop6.4]; results.json#frame_length.records[win25_hop10]; results.json#frame_length.records[win40_hop16]; results.json#frame_length.records[win50_hop20]
