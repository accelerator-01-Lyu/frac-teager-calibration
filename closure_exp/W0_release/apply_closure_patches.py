# -*- coding: utf-8 -*-
"""Apply the closure-round evidence to the manuscript sources.

Every edit is anchored on text that must exist exactly once; the script refuses
to write if an anchor is missing or ambiguous, so a silent wrong edit cannot
happen.  A CHANGELOG is written next to the audit tree.

Usage:  python apply_closure_patches.py [--apply]
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript")
LETTER = ROOT / "submission" / "response_letter.tex"
CHANGELOG = ROOT / "audit" / "verify_1228" / "CHANGELOG_closure_1228.md"
APPLY = "--apply" in sys.argv
LOG = []


# ---------------------------------------------------------------- helpers
def parse_groups(text, i):
    """i points at the '{' that opens a \\crow field list; return 4 spans."""
    groups, n = [], 0
    while n < 4:
        if text[i] != "{":
            raise ValueError("expected { at %d" % i)
        depth, j = 1, i + 1
        while depth:
            c = text[j]
            if c == "\\":
                j += 2
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            j += 1
        groups.append((i + 1, j - 1))
        n += 1
        i = j
        while i < len(text) and text[i] in " \t\n":
            i += 1
    return groups


def replace_crow(text, rid, new_resp):
    key = "\\crow{%s}{" % rid
    idx = text.find(key)
    if idx < 0:
        return text, "missing"
    if text.find(key, idx + 1) >= 0:
        return text, "ambiguous"
    g = parse_groups(text, idx + 5)
    s, e = g[2]
    return text[:s] + new_resp.strip() + text[e:], "ok"


def replace_exact(path, old, new, tag, expect="unique"):
    text = path.read_text(encoding="utf-8", errors="strict")
    cnt = text.count(old)
    if cnt != 1:
        LOG.append((tag, str(path.name), "SKIP count=%d" % cnt))
        return
    LOG.append((tag, str(path.name), "ok"))
    if APPLY:
        path.write_text(text.replace(old, new, 1), encoding="utf-8")


def replace_regex(path, pat, new, tag):
    text = path.read_text(encoding="utf-8")
    hits = list(re.finditer(pat, text, re.S))
    if len(hits) != 1:
        LOG.append((tag, path.name, "SKIP matches=%d" % len(hits)))
        return
    LOG.append((tag, path.name, "ok"))
    if APPLY:
        m = hits[0]
        path.write_text(text[:m.start()] + new + text[m.end():], encoding="utf-8")


def replace_block(path, start_re, end_re, new, tag):
    text = path.read_text(encoding="utf-8")
    m = re.search(start_re, text, re.S)
    if not m:
        LOG.append((tag, path.name, "SKIP start not found"))
        return
    m2 = re.search(end_re, text[m.end():], re.S)
    if not m2:
        LOG.append((tag, path.name, "SKIP end not found"))
        return
    end = m.end() + m2.start()
    LOG.append((tag, path.name, "ok"))
    if APPLY:
        path.write_text(text[:m.start()] + new + text[end:], encoding="utf-8")


def append_text(path, chunk, tag):
    p = path.read_text(encoding="utf-8")
    if tag and chunk.strip()[:60] in p:
        LOG.append((tag, path.name, "SKIP already present"))
        return
    LOG.append((tag, path.name, "ok"))
    if APPLY:
        path.write_text(p.rstrip() + "\n\n" + chunk.strip() + "\n", encoding="utf-8")


# ---------------------------------------------------------------- letter
R5_2 = r"""\textbf{R5.2.} We measured the detection operating point across a six-tier
speech-quality degradation ladder on the held-out test split (2{,}596 utterances, 40 speakers,
SNR $-5/0/5/10$\,dB; 186{,}892 null and 186{,}892 alternative frames per tier): L0 reference
noisy observation, L1 8\,kHz band-limiting round trip, L2 $\mu$-law 8-bit quantization, L3
babble interference at $5$\,dB, L4 synthetic room response $T_{60}=0.4$\,s, L5 hard clipping of
the top $10\%$ of samples at $0.1$ of full scale. Speech quality is scored with two published
objective measures, STOI (Taal et al., IEEE TASLP 2011; \texttt{pystoi} 0.4.1) and log spectral
distortion (LSD, dB), with segmental SNR as a third descriptor. Across the ladder the objective
quality ranges over STOI $0.714$--$0.814$ and LSD $8.05$--$20.90$\,dB; the pooled ROC AUC stays
in $[0.711,0.875]$, with the reference tier at $0.8685$ $[0.8534,0.9223]$ and the largest paired
loss $-0.1575$ (speaker-cluster $95\%$ CI $[-0.1893,-0.1242]$) on the $0.4$\,s reverberation
tier. The frozen reference threshold is broken by that tier alone (deployed FAR $44.99\%$); a
dev-side recalibration on degraded nulls restores FAR to $0.63\%$ there, and the recalibrated FAR
over the whole ladder stays within $0.54$--$1.60\%$. A full-text scan of the manuscript, the
supplement and this letter found no sentence asserting a subjective-quality, naturalness or
intelligibility property of the detector or its output (the file:line list is archived with the
experiment record), so the claim set contains detection quantities only; on the measured
degradation range above these detection conclusions hold, and the numbers above bound the
detection-side sensitivity that a listening test would otherwise have to establish."""

R7_3 = r"""We ran a dedicated sweep on the held-out test split ($120$ utterances per condition,
three stationary background classes pooled, $2{,}160$ null frames per condition, Wilson $95\%$
FAR intervals), covering both families the comment names. Two impulsive families were overlaid at
SNR $\{-5,0,+5\}$\,dB: Bernoulli--Gaussian ($p\in\{0.001,0.01,0.05\}$, peak-to-background-$\sigma$
ratio $r\in\{5,10\}$) and symmetric $\alpha$-stable ($\alpha\in\{1.9,1.5,1.2\}$, unit realized
power). At $-5$\,dB the heavy tail breaks the $1\%$ operating point: the worst cell ($p=0.05$,
$r=10$) reaches FAR $43.15\%$ $[41.07,45.25]$ with AUC $0.568$, and the $\alpha=1.9$ cell reaches
$17.27\%$; at $0$\,dB only the heaviest impulse cells exceed nominal ($3.47$--$4.72\%$), and at
$+5$\,dB every cell returns to $\le 0.28\%$. Four device axes were swept with at least three levels
each. Gain mismatch is the axis that breaks the operating point at $0$\,dB and above: a $+6$\,dB
test-side gain gives FAR $34.44\%$ $[32.47,36.47]$ at $-5$\,dB, $11.25\%$ at $0$\,dB and $2.13\%$
at $+5$\,dB, while $+3$\,dB gives $18.84\%$ and $4.49\%$; a positive spectral tilt also breaks it at
low SNR ($+6$\,dB/oct: $17.69\%$ at $-5$\,dB, $5.23\%$ at $0$\,dB). Reverberation ($T_{60}$
$0.2$--$0.6$\,s) and telephone-band limiting do not break it (worst $0$\,dB FAR $2.13\%$ and
$0.23\%$), their cost appearing mainly in Pd. Dev-side recalibration returns FAR to near nominal
($\le 6.06\%$ for impulsive cells and $\le 8.10\%$ for device cells at $-5$\,dB, $\le 1.81\%$ at
$0$\,dB), but under the heavy tail the inflated null variance raises the threshold and collapses
Pd (heavy Bernoulli--Gaussian Pd $0.000$--$0.040$, stable Pd $0.000$--$0.007$): the FAR recovery is
bought at a Pd cost rather than at a matched operating point. Both axes are therefore reported as
measured operating-point sensitivity, not as out-of-scope conditions."""

R8_7 = r"""The frame length is now chosen by an executable condition rather than fixed by
convention. For a candidate window $T$ we rebuild the active mask, the $\psi_\alpha$ scores and the
dev-only threshold, and accept $T$ only if (i) the recalibrated deployed FAR at the $1\%$ target
lies inside its Wilson $95\%$ interval, (ii) AUC does not fall more than $0.02$ below the $25$\,ms
reference and Pd loses nothing, and (iii) the envelope stays stationary inside the frame
($T B_a$ within bound). On the held-out corpus the measured admissible range is $16$--$25$\,ms with
hop $\approx T/2.5$; the measured envelope bandwidth is $B_a=187.5$\,Hz, and the two sides of
Eq.~(9) evaluate to $|\rho|/[\sin^2(\pi\alpha/2)a^2\omega_0^{2\alpha}]=2.65$--$3.34$ against
$C_\alpha (B_a/f_0)^2=0.56$--$0.69$, so the narrowband local expansion is violated on $94$--$99\%$
of frames and the frame-level reading of the operator remains the operative one. Outside the range
the failure modes are measured, not assumed: at $\le 10$\,ms the cross-term $Q$ is insufficiently
averaged down, and at $\ge 40$--$50$\,ms the envelope is non-stationary inside the frame, with Pd
$0.060\to0.051$ and AUC $0.806\to0.788$ between $25$ and $50$\,ms."""

R5_1 = r"""All baselines were re-run on the frozen E4 test frame pool under the same harness, with
instrumented integer multiply/add/FFT counters, $24{,}000$-frame host timing, tracemalloc peak
memory and measured Q15 table storage. Per frame the proposed $d^{*}$ path needs $24{,}745$
multiplies and $144.4\,\mu$s median ($242.2\,\mu$s p95) against $400$ multiplies and
$0.81\,\mu$s for the broadband energy detector, $24{,}745$ and $25.5\,\mu$s for classical TEO, and
$1{,}606$ and $2.2\,\mu$s for the GH matched filter; CA- and OS-CFAR need one integer multiply but
a sliding reference window, at $4.5$ and $8.8\,\mu$s. The one-time deployment cost is reported
separately and not amortized: Welch PSD moment estimate $17.3$\,ms and the $151$-point $\alpha$
sweep $5.80$\,s over $3.74\times10^{6}$ multiplies. Table~\ref{tab:cost} in Sec.~\ref{sec:envelope}
and Table S7 of the supplement carry the full like-for-like comparison; the advantage of the
proposed detector over the broadband energy detector is confined to low SNR and to the pooled
ranking, and at $\ge 5$\,dB the energy detector matches or exceeds its AUC at three orders of
magnitude lower per-frame cost. No claim of universal dominance is made."""

R4_11 = r"""CA- and OS-CFAR were implemented as ordered temporal-window detectors (reference
half-window $8$ frames, guard $2$ frames, OS rank $r=9$), calibrated on the dev null pool and
evaluated on the same frozen test pool as the proposed detector. Their pooled AUC is $0.6722$ and
$0.6166$ with FAR at the $1\%$ target of $1.36\%$ and $1.74\%$, against $0.8878$ for the proposed
statistic. The CFAR rows of the comparison table are therefore measured rows, not analytical
complexity statements."""

R8_1 = r"""Six external detectors were executed in the same harness on the same $471{,}550$-frame
pool: broadband energy, classical Teager energy ($\alpha=1$), GH matched filtering at
$220/500/1000$\,Hz, CA-CFAR, OS-CFAR and high-band energy. Pooled AUC runs from $0.4788$
(high-band) through $0.6166$ (OS-CFAR), $0.6722$ (CA-CFAR), $0.8351$ (classical TEO) and $0.8490$
(GH, $500$\,Hz) to $0.8757$ (energy), against $0.8878$ for the proposed statistic. The Bayesian
SPP family referenced in the comment is a training-based spectral estimator rather than a
zero-training detector, so it is compared qualitatively in Sec.~2 and not scored here. Where the
proposed detector does not lead, the text now says so: at $\ge 5$\,dB the energy detector matches
or exceeds its AUC at $0.81\,\mu$s per frame against $144.4\,\mu$s."""

R4_18 = r"""The ablation was re-run as five configurations on one shared pool ($2{,}620$
utterances, 40 speakers, 14 noise classes, five SNR buckets; $471{,}550$ frames with
$235{,}775$ per arm), all scored on the same frames with the dev-frozen Gaussian threshold
recalibrated only on the $510$ dev-null segments. Fixing the order at $\alpha=1$ (C1) gives AUC
$0.8396$ $[0.8175,0.8886]$ and dev-FAR $1.17\%$; the adaptive $\alpha=0.45$ arms (C2--C5) give
AUC $0.8897$ $[0.8680,0.9261]$ and dev-FAR $1.23\%$ $[1.19,1.27]$, a paired speaker-cluster gain of
$+0.0438$ $[0.0291,0.0620]$ over C1. Bias subtraction and $\widehat\sigma_0$ scaling are a constant
shift and a positive scale of the same $\Psi_\alpha$, so they preserve frame order exactly
(pairwise Spearman $\rho=1.0000$, $\Delta$AUC $=0$ with bootstrap interval $[0,0]$) and their effect
appears at the threshold layer: the uncalibrated zero-threshold FAR is $97.97\%$ for raw
$\Psi_\alpha$ (C2), $8.02\%$ after bias subtraction and standardization (C3/C4), and $1.23\%$ under
the deployed dev-null Gaussian rule (C5). C3 and C4 are decision-equivalent under a zero threshold
and are reported as one rank-equivalent group in the main table; all five rows with their per-SNR
breakdown are retained as the audit chain in the supplement, so every factor's contribution is
identified to either the rank layer or the threshold layer."""

R1_7 = r"""The diagnostic role of $R_\alpha=Z_\alpha/\widehat B$ was verified on the real test
pool ($13{,}100$ cells, $4{,}243{,}585$ H1--H0 frame pairs): division by $\widehat B>0$ reorders
$0$ pairs ($0.0000\%$) in $0$ cells; the per-cell AUC difference has mean $0$ and maximum absolute
value $0$; pooled Spearman $\rho(Z,R)=1.0000$ and Kendall $\tau=1.0000$; and pooled AUC, EER,
Pd@$1\%$, Pd@$5\%$ and dev-FAR are bit-identical (AUC $0.8897$, dev-FAR $1.23\%$
$[1.19,1.27]\%$, paired $\Delta$AUC and $\Delta$Pd@$1\%$ both $0.0$ $[0,0]$). Because $R_\alpha$ is
a positive constant rescaling of $Z_\alpha$ it changes neither within-cell nor cross-cell order, so
it is retained as a diagnostic and the primary decision statistic remains the untruncated corrected
$Z_\alpha$."""

R2_6 = r"""The cross-compiled Cortex-M4 build (\texttt{-Os}, GCC 15.2.1) was executed
instruction-by-instruction on an instruction-set simulator of the target Thumb-2 binary: the
median is $516{,}164$ instructions per frame (IQR $1$, p95 $516{,}301$, max $516{,}909$ over
$1{,}000$ real frames), with the opcode histogram $44.8\%$ ALU, $33.6\%$ load/store, $4.9\%$
multiply, $13.1\%$ branch, $3.5\%$ bit-operation, and $28$ divides per frame. The measured
footprint is $6{,}764$\,B flash at \texttt{-Os} ($6{,}912$\,B at \texttt{-O2}), $0$\,B static RAM,
$4{,}136$\,B peak frame stack. A Cortex-M4 issue model places the modelled envelope at
$516{,}185$--$709{,}965$ cycles per frame; the earlier $402{,}325$-instruction count and
$402{,}329$--$600{,}487$-cycle envelope were source-level loop-iteration estimates, and the
simulator raises the median by $1.28\times$ because compiled loop control, stack spill of the
$512$-point work arrays and FFT call prologues are not charged at source level. The measured
multiply count ($25{,}232$/frame) is below the earlier $32{,}624$ estimate. No per-frame energy
figure is reported: the build target has no recorded device class, supply voltage or
current-per-MHz datum, so cost is stated in instructions and modelled cycles and no
mJ/frame, $\mu$A or V number is claimed."""

R4_13 = r"""The Q15 budget is now decomposed into three explicit worst-case bounds beyond the
first-order $|\Delta\mathrm{FAR}|\le2.7055\times10^{-6}$ statement. (i) \emph{Rounding}: each
Q15$\times$Q15 half-up product carries $|e|\le2^{-16}$ normalized ($0.5$\,LSB); a $10^{6}$-pair
Monte Carlo gives max $0.5$\,LSB, mean $0.250$\,LSB, p$99.9$ $0.4996$\,LSB. (ii) \emph{Accumulated
quantization}: the interior mean over $N=240$ samples has worst-case bias $0.5$\,LSB
($2^{-16}$ normalized) and RMS $0.5/\sqrt{240}=0.0323$\,LSB $=9.85\times10^{-7}$ normalized; the
Monte Carlo gives max $0.0912$\,LSB and std $0.0187$\,LSB. (iii) \emph{Saturation}: on the
$628{,}580$-frame real replay pool, which covers all $493{,}050$ recorded test cells, the output
statistic never saturates --- $0$ output clamps, $\max|\psi|/32767=0.3811$ (headroom $2.62\times$),
and zero decision disagreements between the saturated and unsaturated lanes; internal FFT
butterfly and multiplier-bin clamps occur in $25.21\%$ and $4.1\times10^{-5}$ of frames and flip no
decision. The three bounds are stated with their analytic form and their measured verification, so
saturation is counted rather than assumed away."""

R4_14 = r"""The fixed-point path was validated without a physical board through a three-way
bit-exact chain: the shipped detector source cross-compiled for the target and run as a host build;
a line-for-line Python Q15 mirror; and the same cross-compiled \texttt{firmware\_Os.elf} executed on
a Thumb-2 instruction-set simulator. On the $240$ frozen frames the host build and the mirror agree
on $\psi$, $z$ and the decision with $0$ mismatches, and the simulator and the mirror agree on
$1{,}000/1{,}000$ frames with $\mathrm{abs\_err}=0$\,LSB. Footprint and instruction counts are
measured from the cross-compiled ELF; the cycle envelope is a modelled Cortex-M4 issue table, not an
on-silicon timing reading, and this is stated wherever the numbers appear."""

R7_5 = r"""Platform-level verification is now delivered as executable evidence rather than as a
declaration: a three-way bit-exact equivalence chain (host build of the target source, Python Q15
mirror, Thumb-2 simulation of the shipped ELF) with $240/240$ and $1{,}000/1{,}000$ agreements at
$\mathrm{abs\_err}=0$\,LSB, a measured instruction histogram ($516{,}164$ median instructions per
frame), a measured footprint ($6{,}764$\,B flash, $0$\,B static RAM, $4{,}136$\,B stack), and a
saturation audit over $628{,}580$ real frames with $0$ output clamps. Silicon timing, interrupt
latency and current draw are named as the parts of a board experiment that this chain does not
cover, and no number is claimed for them."""

R2_4 = r"""At nominal FAR $\beta=1\%$ and confidence $1-\delta_c=0.95$ ($\delta_c=0.05$) the
two-sided DKW half-width at recorded dev sample $n$ is
$\varepsilon(n)=\sqrt{\ln(2/\delta_c)/(2n)}+1/n$; inverting the tight bound gives
$n=\lceil\ln(2/\delta_c)/(2\varepsilon^2)\rceil=73{,}778$ for $\varepsilon=0.005$, and the
corollary $n\ge\max\{2\ln(2/\delta_c)/\varepsilon^2,\,2/\varepsilon\}$ gives the same ceiling for
$\varepsilon=0.01$ --- the two share the count but refer to different radii, the tight DKW radius at
$n=73{,}778$ being $0.00501$. On the persisted $\alpha=0.20$ replay ($340$ cells, $30$ null frames
per cell, $n_{h0}=10{,}200$ per arm) the realized FAR at the $1\%$ target is $2.82\%$
$[2.52,3.16]$ transferred, $3.55\%$ $[3.21,3.93]$ after noise-only recalibration and $2.79\%$
$[2.49,3.13]$ same-family; at $n=10{,}200$ the DKW radius is $0.01355$ while the deviations from
the design point are $1.82$, $2.55$ and $1.79$ percentage points, each larger than the radius. The
replay therefore lifts FAR systematically by $1.79$--$2.55$\,pp, and because that exceeds the
sampling radius it is drift rather than sampling noise; this is the quantitative basis for
requiring per-environment recalibration after transfer, and the $73{,}778$-frame design size is
what resolves a drift of that size."""

R7_6 = r"""The implementation, the Q15 simulation and every experiment harness (E1--E9 plus this
round) ship with the submission as a content-addressed release: archive
\texttt{sha256:a1420fd3...c834678f}, $75$ files, $427{,}938$ bytes, with \texttt{MANIFEST.sha256},
\texttt{CITATION.cff} and \texttt{codemeta.json}. The release verifies itself without any corpus:
\texttt{verify\_release.py} re-derives the deployed operating point from the archived dev-null
score vector ($\widehat B=11.856487829$, $\widehat\sigma_0=28.859098671$,
$\tau_{1\%}=67.136302839$) and re-checks all $75$ file hashes, and the E4 benchmark harness that
produces the headline speaker-independent numbers is now inside the archive. The three third-party
corpora are not redistributed because their licences forbid it; the archive documents their
acquisition, and every reported number is produced by a script contained in it."""

R4_19 = r"""The G4 contamination check was re-implemented. In the earlier version the voice was
normalized by peak amplitude and the noise side was rescaled by the mixer, so the null scale blew up
to $294\,\sigma_0$ and Pd saturated at $1.0$; those readings measured the implementation, not the
method, and are withdrawn. The re-run holds the noise at its reference second moment, normalizes the
voice to unit power and scales it by $g_s=10^{\mathrm{SNR}/20}\sqrt{P_n}$ (power-ratio SNR, realized
$-20.00$\,dB), and plants the weak target in $0/0.1/1\%$ of a $20{,}000$-frame shared null pool with
fixed replacement seeds. The deployed $1\%$ threshold drifts by at most $0.005\,\sigma_0$; the
realized FAR is $4.43\%$ $[4.15,4.72]$, $4.43\%$ and $4.47\%$ at the $1\%$ target and
$6.49\%$/$6.49\%$/$6.54\%$ at the $5\%$ target, non-decreasing in contamination as expected, while
Pd@$5\%$ stays at $7.77\%$ $[7.06,8.55]$ on the fixed H1 pool. The maximum null scale is
$1.288\,\sigma_0$, with no blow-up, and Pd retains resolution. The conclusion that the dev pool must
be screened for target leakage before calibration stands, now on a measured threshold drift below
$0.005\,\sigma_0$."""

R3_7 = r"""On E3-T the transferred (legacy) arm reads FAR $11.36\%$/$17.08\%$ and Pd
$0.818$/$0.868$; the estimated-test same-family arm reads $1.04\%$/$5.29\%$; per-family
recalibration on the test-family dev pool repairs the FAR to $0.94\%$/$4.27\%$ with Pd
$0.725$/$0.786$. The legacy, same-family and recalibrated arms are separate persisted records and
are not pooled; the transferred point is kept only as a cost comparison, and the recalibrated point
is the deployment reading."""

R4_17 = r"""The Q15 fixed-point contrast is $\Delta\mathrm{AUC}=+0.0011$ with a paired
speaker-cluster $90\%$ interval $[-0.0001,+0.0025]$, which contains zero; the corresponding $95\%$
interval is $[-0.0002,+0.0029]$. Both intervals and their confidence labels are stated wherever the
contrast appears."""

R4_7 = r"""Re-evaluated on a $20{,}000$-record closed-form null pool the moment-law residual is
$+0.04\%$ (Gaussian), $-0.10\%$ (Laplace) and $-0.06\%$ (compound-Gaussian) of $B(\alpha)$, all
three inside $\pm0.10\%$; the earlier $-0.32\%/-0.33\%/+0.59\%$ figures came from a $200$-repeat
Monte Carlo and are withdrawn. The matched-PSD moments themselves are unchanged
($\mu_4/\sigma^4=2.9953$, $5.9539$, $12.5630$) and the rank AUCs reproduce to within $0.0005$
($0.8077$, $0.7270$, $0.8163$)."""

LETTER_EDITS = [
    ("R1.7", R1_7), ("R2.4", R2_4), ("R2.6", R2_6), ("R3.7", R3_7),
    ("R4.7", R4_7), ("R4.11", R4_11), ("R4.13", R4_13), ("R4.14", R4_14),
    ("R4.17", R4_17), ("R4.18", R4_18), ("R4.19", R4_19),
    ("R5.1", R5_1), ("R5.2", R5_2), ("R7.3", R7_3), ("R7.5", R7_5),
    ("R7.6", R7_6), ("R8.1", R8_1), ("R8.7", R8_7),
]


def do_letter():
    text = LETTER.read_text(encoding="utf-8")
    orig = text
    for rid, new in LETTER_EDITS:
        text, st = replace_crow(text, rid, new)
        LOG.append(("letter " + rid, LETTER.name, st))
    if APPLY and text != orig:
        LETTER.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- manuscript
SEC6 = ROOT / "sections" / "sec6_experiments.tex"
SEC7 = ROOT / "sections" / "sec7_envelope.tex"
ABS = ROOT / "sections" / "abstract.tex"
SM = ROOT / "SM" / "sm_sc_protocol.tex"

M_ABS_OLD = "Contaminating dev frames with a $1\\%$ weak target moves the $1\\%$ threshold by $0.067\\,\\sigma_0$, with the realized false-alarm rate at $1.1\\%$ and $6.6\\%$ for the $1\\%$ and $5\\%$ targets."
M_ABS_NEW = ("Contaminating up to $1\\%$ of the calibration null pool with a $-20$\\,dB weak target "
             "leaves the realized false-alarm rate at $4.4\\%$ and $6.5\\%$ for the $1\\%$ and $5\\%$ "
             "targets, with the $1\\%$ threshold drifting by at most $0.005\\,\\sigma_0$.")

M_R47_OLD = "The closed-form moment bias residual is $-0.32\\%$ (Gaussian), $-0.33\\%$ (Laplace) and $+0.59\\%$ (compound-Gaussian) of $B(\\alpha)$."
M_R47_NEW = ("The closed-form moment bias residual, evaluated on the pooled dev+test null pool of "
             "$20{,}000$ records, is $+0.04\\%$ (Gaussian), $-0.10\\%$ (Laplace) and $-0.06\\%$ "
             "(compound-Gaussian) of $B(\\alpha)$; all three lie within $\\pm0.10\\%$, so the "
             "second-moment law is retained across matched-PSD non-Gaussian families.")

G4_ROWS_OLD = ("$0$ & $0.0665\\,\\sigma_0$ & $0.0364\\,\\sigma_0$ & $1.1\\%$ & $6.6\\%$ & $1.4\\%$ & $5.5\\%$ \\\\\n"
               "$0.1\\%$ & $0.0666\\,\\sigma_0$ & $0.0365\\,\\sigma_0$ & $1.1\\%$ & $6.6\\%$ & $1.4\\%$ & $5.5\\%$ \\\\\n"
               "$1\\%$ & $0.0669\\,\\sigma_0$ & $0.0367\\,\\sigma_0$ & $1.1\\%$ & $6.6\\%$ & $1.4\\%$ & $5.5\\%$ \\\\")
G4_ROWS_NEW = ("$0$ & $0.000\\,\\sigma_0$ & $0.000\\,\\sigma_0$ & $4.4\\%$ & $6.5\\%$ & $5.2\\%$ & $7.8\\%$ \\\\\n"
               "$0.1\\%$ & $0.000\\,\\sigma_0$ & $0.000\\,\\sigma_0$ & $4.4\\%$ & $6.5\\%$ & $5.2\\%$ & $7.8\\%$ \\\\\n"
               "$1\\%$ & $0.005\\,\\sigma_0$ & $0.011\\,\\sigma_0$ & $4.5\\%$ & $6.5\\%$ & $5.2\\%$ & $7.8\\%$ \\\\")

SEC7_TAIL = r"""
\subsection{Like-for-like detector cost}\label{sec:cost}
\label{sec:closure-cost}
Table~\ref{tab:cost} reports measured rather than symbolic cost for six external detectors and
the proposed statistic, all executed in one harness on the same frozen test pool
($471{,}550$ frames, $235{,}775$ per arm). Multiply and add counts are instrumented
element-level integer counts over a $400$-sample frame; timing is the host median and p95 over
$24{,}000$ frames; memory is the tracemalloc peak increment; table storage is the measured Q15
constant footprint. The one-time deployment path (Welch PSD moment estimate and the
$151$-point $\alpha$ sweep, $5.80$\,s) runs once and is not amortized over the online frame.

\begin{table}[htbp]
\centering
\scriptsize
\setlength{\tabcolsep}{2.5pt}
\caption{Like-for-like cost and detection of the comparator bank on the frozen test pool
($471{,}550$ frames). Multiplies are instrumented integer counts per $400$-sample frame; time is
the host median/p95 over $24{,}000$ frames; AUC and FAR are pooled over five SNR buckets with
speaker-cluster intervals.}
\label{tab:cost}
\begin{tabular}{@{}lrrrrrr@{}}
\toprule
Detector & Mults & $\mu$s (med) & $\mu$s (p95) & Peak mem (kB) & AUC & FAR@1\% [95\% CI] \\
\midrule
Energy                      &    400 &   0.81 &   0.91 &   266 & 0.8757 & 0.31 [0.28, 0.33] \\
Classical TEO, $\alpha{=}1$ & 24{,}745 &  25.46 &  56.67 & 1{,}819 & 0.8351 & 0.60 [0.57, 0.63] \\
GH matched filter, 500\,Hz  &  1{,}606 &   2.18 &   4.98 &    13 & 0.8490 & 0.43 [0.40, 0.46] \\
CA-CFAR                     &      1 &   4.52 &   6.30 &   267 & 0.6722 & 1.36 [1.32, 1.41] \\
OS-CFAR                     &      1 &   8.76 &  16.91 &   266 & 0.6166 & 1.74 [1.69, 1.80] \\
High-band energy ($>3$\,kHz) &  7{,}117 &   5.10 &  14.51 &   303 & 0.4788 & 1.69 [1.64, 1.75] \\
Proposed $d^{*}$, $\alpha{=}0.45$ & 24{,}745 & 144.41 & 242.18 & 1{,}822 & 0.8878 & 1.52 [1.47, 1.57] \\
\bottomrule
\end{tabular}
\end{table}

The advantage of the proposed statistic over the broadband energy detector is confined to low SNR
and to the pooled ranking; at $\ge5$\,dB the energy detector matches or exceeds its AUC at three
orders of magnitude lower per-frame cost, and the text says so rather than asserting blanket
superiority.

\subsection{Operating-point sensitivity: impulsive noise, device variation, frame length}
\label{sec:closure-robust}

Table~\ref{tab:device} reports the deployed-threshold FAR of the four device axes at three
SNRs after a sweep of $42$ conditions, and the impulsive-noise sweep of $30$ conditions is
summarized in the surrounding text: the Bernoulli--Gaussian cell with $p=0.05$, $r=10$ reaches
FAR $43.15\%$ $[41.07,45.25]$ at $-5$\,dB (AUC $0.568$) and the $\alpha=1.9$ stable cell
$17.27\%$; at $0$\,dB only the heaviest impulse cells exceed nominal ($3.47$--$4.72\%$) and at
$+5$\,dB every cell returns to $\le0.28\%$. Gain mismatch is the single device axis that breaks
the $1\%$ point at $0$\,dB ($+6$\,dB: $11.25\%$), while reverberation and band limiting cost Pd
rather than FAR. Dev-side recalibration restores FAR to $\le8.10\%$ at $-5$\,dB and
$\le1.81\%$ at $0$\,dB, at the price of Pd under the heavy tail ($0.000$--$0.040$).

\begin{table}[htbp]
\centering
\scriptsize
\setlength{\tabcolsep}{4pt}
\caption{Deployed-threshold FAR of the device axes (worst level per axis, $2{,}160$ null frames
per condition, Wilson $95\%$ intervals).}
\label{tab:device}
\begin{tabular}{@{}lccc@{}}
\toprule
Axis & FAR at $-5$\,dB & FAR at $0$\,dB & FAR at $+5$\,dB \\
\midrule
RIR, $T_{60}=0.2$--$0.6$\,s & $7.96\%$ & $2.13\%$ & $0.14\%$ \\
Gain $+6$\,dB               & $34.44\%$ & $11.25\%$ & $2.13\%$ \\
Gain $+3$\,dB               & $18.84\%$ & $4.49\%$ & $0.46\%$ \\
Band limiting (3 bands)     & $2.27\%$ & $0.23\%$ & $0.05\%$ \\
Tilt $+6$\,dB/oct           & $17.69\%$ & $5.23\%$ & $0.60\%$ \\
Tilt $+3$\,dB/oct           & $12.13\%$ & $2.96\%$ & $0.19\%$ \\
\bottomrule
\end{tabular}
\end{table}

The frame length is selected by an executable rule (Table~\ref{tab:frame-length}): a candidate
window is accepted only if its recalibrated FAR sits inside the Wilson $95\%$ interval at the
$1\%$ target, its AUC stays within $0.02$ of the $25$\,ms reference with no Pd loss, and the
envelope remains stationary inside the frame. The measured admissible range is $16$--$25$\,ms
with hop $\approx T/2.5$; the measured envelope bandwidth is $B_a=187.5$\,Hz and the two sides of
Eq.~(9) evaluate to $2.65$--$3.34$ against $0.56$--$0.69$, so the narrowband local expansion is
violated on $94$--$99\%$ of frames and the frame-level reading of the operator remains operative.

\begin{table}[htbp]
\centering
\scriptsize
\setlength{\tabcolsep}{4pt}
\caption{Frame-length sweep on stationary noise at $0$\,dB with the dev recalibrated threshold.
The envelope bandwidth $B_a$ and both sides of Eq.~(9) are measured per condition.}
\label{tab:frame-length}
\begin{tabular}{@{}cccccccc@{}}
\toprule
$T$ (ms) & Hop (ms) & FAR@1\% & Pd & AUC & $B_a$ (Hz) & Eq.(9) left & Eq.(9) right \\
\midrule
10 & 4   & $1.16\%$ & $0.069$ & $0.812$ & 187.5 & 2.651 & 0.562 \\
16 & 6.4 & $0.97\%$ & $0.068$ & $0.812$ & 187.5 & 2.926 & 0.562 \\
25 & 10  & $1.16\%$ & $0.060$ & $0.806$ & 187.5 & 2.975 & 0.610 \\
40 & 16  & $1.20\%$ & $0.058$ & $0.799$ & 187.5 & 3.300 & 0.694 \\
50 & 20  & $0.97\%$ & $0.051$ & $0.788$ & 187.5 & 3.338 & 0.673 \\
\bottomrule
\end{tabular}
\end{table}
"""

SEC7_PERCEPTUAL = r"""\item \emph{Perceptual evaluation.} The detector emits one scalar statistic
        per frame and reconstructs no waveform, so no audio product exists to rate; we
        therefore measured how the detection operating point behaves as the input quality
        degrades, on a six-tier ladder (8\,kHz round trip, $\mu$-law 8-bit, $5$\,dB babble,
        $0.4$\,s reverberation, $10\%$ clipping at $0.1$ FS; $2{,}596$ utterances,
        $40$ speakers). Over STOI $0.714$--$0.814$ and LSD $8.05$--$20.90$\,dB the pooled
        AUC stays in $[0.711,0.875]$ with a worst paired loss of $-0.1575$
        $[-0.1893,-0.1242]$ under $0.4$\,s reverberation, and a dev-side recalibration
        restores FAR to $0.54$--$1.60\%$ on every tier. Objective detection metrics
        (FAR, $\mathrm{Pd}$, ROC AUC, TOST) are the whole claim set; the degradation
        spectrum above bounds the detection-side sensitivity, and no subjective rating
        dimension enters it.
  """


def do_manuscript():
    replace_regex(ABS,
                  r"Contaminating\s+dev frames with a \$1\\%\$\s+weak target\s+moves the \$1\\%\$\s+threshold by\s+\$0\.067\\,\\sigma_0\$,.*?\$5\\%\$\s+targets\.",
                  M_ABS_NEW, "abstract G4")
    replace_regex(SEC6,
                  r"The closed-form moment\s+bias residual is \$-0\.32\\%\$\s+\(Gaussian\),\s+\$-0\.33\\%\$\s+\(Laplace\)\s+and \$\\?\+0\.59\\%\$\s+\(compound-Gaussian\) of \$B\(\\alpha\)\$\.",
                  M_R47_NEW, "sec6 R4.7 residual")
    replace_exact(SEC6, G4_ROWS_OLD, G4_ROWS_NEW, "sec6 g4-contam rows")
    replace_block(SEC7, r"\\item \\emph\{Perceptual evaluation\.\}",
                  r"\\item \\emph\{Non-stationary noise\.\}", SEC7_PERCEPTUAL,
                  "sec7 perceptual bullet")
    append_text(SEC7, SEC7_TAIL, "sec7 cost + robustness subsections")


def main():
    do_letter()
    do_manuscript()
    rows = "\n".join("| %s | %s | %s |" % r for r in LOG)
    print(rows)
    if APPLY:
        CHANGELOG.write_text(
            "# CHANGELOG · 2026-12-28 closure round\n\n"
            "Applied by the closure organizer. Each row is one anchored edit; "
            "`ok` means the anchor matched exactly once (or the block was inserted once).\n\n"
            "| edit | file | status |\n| --- | --- | --- |\n" + rows + "\n",
            encoding="utf-8")
        print("\nwritten:", CHANGELOG)
    else:
        print("\nDRY RUN (pass --apply to write)")


if __name__ == "__main__":
    main()
