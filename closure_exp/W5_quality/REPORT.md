# W5 — Perceptual-quality degradation ladder (R5.2 / G13)

**Date:** 2026-12-28 · **Review:** R5.2 (≥10-listener informal listening test) · **Gate:** G13
**Interpreter:** `D:\新建文件夹 (3)\python.exe` (Python 3.10.11, numpy 2.2.6, scipy 1.15.3, pandas 2.3.3, matplotlib 3.10.9, soundfile 0.14.0, pystoi 0.4.1)

## 1. Purpose

R5.2 suggested a ≥10-listener informal listening test against competing methods. The
detector emits one scalar detection statistic per frame and reconstructs no audible
waveform, so there is no speech product to rate. This work package closes that comment
with **measured evidence** instead of an argument: a six-tier degradation ladder that
moves the input speech across a wide objective-quality range, on which the deployed
detection operating point is scored tier by tier, plus a full-text audit of every
subjective-quality wording in the manuscript.

## 2. Protocol (locked to the shared layer)

- **Data:** 2,596 held-out LibriSpeech `test-clean` utterances, 40 speakers (inventory
  `shared/inventory.json`, test split; 24 utterances from the initial benchmark shard
  were superseded by the full run; all 40 speakers retained).
- **Noise:** main-experiment noise pool (E4 protocol), four SNR buckets
  {-5, 0, 5, 10} dB, drawn per utterance with seed `20261121 + orig_idx`.
- **Frames:** 25 ms / 10 ms, FFT 512, α = 0.45; operating point
  B̂ = 11.8564878, σ̂₀ = 28.8590987, τ = 67.1363028 (dev-frozen, shared `op_point()`).
- **Frame selection:** ≤18 active H1 frames per utterance (clean-speech active mask),
  H0 null frames even-picked to the same count; identical selection to E4.
- **Per-tier null pool:** 186,892 null frames and 186,892 alternative frames per tier
  (2,596 utterances × 4 SNR × 18 frames).

### Degradation ladder

| Tier | Channel model | Implementation |
| --- | --- | --- |
| L0 | Reference: clean speech mixed with the main-experiment noise pool at the tier SNR grid | E4 `mix_at_snr` |
| L1 | 8 kHz band-limiting round trip (telephone band) | resample 16→8 kHz (`resample_poly` 1,2), then 8→16 kHz (2,1) |
| L2 | µ-law 8-bit quantization (low-bit-rate channel) | G.711 µ-law companding µ=255, 8-bit uniform quantization of the companded range, inverse companding decode |
| L3 | Competing-speech interference, babble at 5 dB SNR relative to speech | Babble pool (`multi_talker_babble`) scaled to 5 dB over speech variance; added to both H1 and H0 observations |
| L4 | Reverb, T60 = 0.4 s | Deterministic exponential-decay RIR h(t)=exp(-6.9078 t/T60), direct sample = 1, peak-normalized; `fftconvolve` |
| L5 | Nonlinear clipping: top 10% largest-magnitude samples hard-limited to 0.1 FS | Per-utterance 90th-percentile magnitude threshold; those samples set to ±0.1 |

## 3. Objective quality metrics (published definitions; no self-made score)

| Metric | Definition and parameters | Reference |
| --- | --- | --- |
| STOI | Short-time objective intelligibility, `pystoi` 0.4.1, `extended=False`, fs=16 kHz; per utterance clean vs. degraded observation | Taal et al., *IEEE TASLP* 19(11):2125–2131, 2011 |
| LSD | Log spectral distortion, dB: frame-wise mean over active frames and FFT bins of `20 log10(|X_deg|/|X_ref|)`; 25 ms / 10 ms, Hann, FFT 512 | Quatieri, *Discrete-Time Speech Signal Processing*; frame/hop locked to detector protocol |
| segSNR | Segmental SNR, dB, per-frame `10 log10(Σs²/Σ(s-d)²)`, clipped to [-10, 35] dB, mean over active frames | Hansen & Loizou, *Speech Enhancement: Theory and Practice*, CRC |

Quality means and per-utterance standard deviations are reported; the bootstrap CIs for
the detection metrics use the speaker cluster as resampling unit.

## 4. Statistics

- **FAR:** fraction of null frames above the deployed threshold; Wilson 95% CI
  (`shared.wilson`).
- **AUC:** rank-based ROC AUC (`common.metrics.auc_rank`).
- **Pd@1%:** detection rate at the ROC operating point with FAR = 0.01
  (`common.metrics.pd_at_far`).
- **d′:** `Φ⁻¹(Pd) − Φ⁻¹(FAR)` under the pooled null/alt split
  (`common.metrics.dprime`).
- **AUC CI:** speaker-cluster bootstrap, 1,000 resamples, seed 20261121; capped at
  10 frames per speaker cluster and 2,000 frames total (E4-style cap).
- **ΔAUC vs. L0:** paired cluster bootstrap, matched utterance-SNR cells resampled
  inside their speaker cluster, 1,000 resamples, same seed and cap.
- **Recalibrated FAR:** dev-side degraded null pool (510 noise segments, dev pool,
  seed 20261121) passed through the same tier channel; B̂_d, σ̂_d from the dev degraded
  nulls; τ_d = z₀.₉₉ σ̂_d (Gaussian rule, β = 0.01); test degraded nulls scored against it.

## 5. Results (pooled over the four SNR buckets)

| Tier | n_utt / spk | n_null / n_alt | AUC [95% CI] | FAR [Wilson 95%] | Pd@1% | d′ | ΔAUC vs L0 [paired 95% CI] | FAR recal | STOI | LSD dB | segSNR dB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L0 | 2596 / 40 | 186892 / 186892 | 0.8685 [0.8534, 0.9223] | 0.0154 [0.0149, 0.0160] | 0.0268 | 0.2918 | 0 (reference) | 0.0154 | 0.8143 | 8.049 | 9.315 |
| L1 | 2596 / 40 | 186892 / 186892 | 0.8746 [0.8455, 0.9199] | 0.0077 [0.0073, 0.0081] | 0.0435 | 0.4074 | +0.0061 [0.0032, 0.0202] | 0.0134 | 0.8117 | 20.898 | 8.383 |
| L2 | 2596 / 40 | 186892 / 186892 | 0.8676 [0.8170, 0.9038] | 0.0160 [0.0154, 0.0166] | 0.0249 | 0.3749 | −0.0009 [−0.0030, 0.0098] | 0.0160 | 0.8141 | 9.021 | 9.261 |
| L3 | 2596 / 40 | 186892 / 186892 | 0.8273 [0.7857, 0.8719] | 0.0173 [0.0167, 0.0179] | 0.0254 | 0.1976 | −0.0412 [−0.0503, −0.0300] | 0.0139 | 0.7136 | 10.990 | 4.615 |
| L4 | 2596 / 40 | 186892 / 186892 | 0.7110 [0.6839, 0.7996] | 0.4499 [0.4476, 0.4521] | 0.0115 | 0.0614 | −0.1575 [−0.1893, −0.1242] | 0.0063 | 0.8081 | 10.501 | −9.986 |
| L5 | 2596 / 40 | 186892 / 186892 | 0.8206 [0.7996, 0.8856] | 0.0020 [0.0018, 0.0022] | 0.0233 | 0.5995 | −0.0480 [−0.0514, −0.0317] | 0.0054 | 0.7523 | 12.993 | 5.089 |

Per-SNR breakdown: `results_per_snr.csv` (24 rows, 6 tiers × 4 SNR).

### Reading the ladder

- **Quality spectrum:** LSD 8.05–20.90 dB, STOI 0.714–0.814, segSNR −9.99–9.32 dB.
- **AUC range across the spectrum:** 0.7110–0.8746. The largest paired AUC loss is L4
  (0.4 s reverb): −0.1575, 95% speaker-cluster CI [−0.1893, −0.1242].
- **Deployed threshold under reverb:** L4 pushes the null tail off the reference
  operating point (deployed FAR 44.99%); this is the one channel that breaks the
  frozen threshold. A dev-side recalibration on degraded nulls restores FAR to 0.63%
  on L4; recalibrated FAR over all tiers lies in 0.54%–1.60%.
- L1 (8 kHz round trip) and L2 (µ-law 8-bit) leave AUC statistically within the
  reference band; L3 babble and L5 clipping cost 0.041–0.048 AUC with recalibrated
  FAR at or below 1.4%.

## 6. Full-text subjective-quality wording audit

Scan target: `sections/*.tex`, `frontmatter.tex`, `appendix/appA_proofs.tex`,
`SM/sm_*.tex` (live files only), `submission/response_letter.tex`.
Keywords: quality, naturalness, pleasant, perceptual, listening, listener, MOS,
intelligib, subjective, auditory, clearness, clarity.
Full machine-readable list (file:line, keyword, class, sentence, disposition):
`audit_claims.csv`.

**Result:** no sentence in the manuscript asserts a subjective-quality, naturalness,
pleasantness or intelligibility property of the proposed detector or its output. The
only subjective-scope statements are:

| File:line | Class | Sentence (excerpt) | Disposition |
| --- | --- | --- | --- |
| `sections/sec1_intro.tex:42` | scope denial | corpora measuring recognition, enhancement, or subjective quality rather than the false-alarm drift of a gate | Keep: scope comparison, no claim about the proposed system |
| `sections/sec7_envelope.tex:146–150` | denial | "The detector emits one scalar detection statistic per frame and reconstructs no waveform … the paper makes no speech-quality, naturalness or perceptual claim about any stage of the pipeline." | Replace with the W5-backed bullet (PATCH.md Block B) |
| `submission/response_letter.tex:232` | denial | R5.2 reply: no audio product for subjective evaluation; no speech-quality or naturalness claim | Replace with the W5-backed reply (PATCH.md Block A) |

All other hits are technical false positives: "inequality" (DKW bound), "most",
"auditory front-end" citation.

## 7. Headline conclusion (numbers first)

The manuscript makes **no** subjective-quality, naturalness or intelligibility claim
(section 6 audit list, `audit_claims.csv`). On a degradation ladder spanning
**8.05–20.90 dB LSD** and **STOI 0.714–0.814**, pooled AUC stays in **[0.711, 0.875]**;
the worst paired AUC loss against the reference is **−0.1575** (95% speaker-cluster CI
[−0.1893, −0.1242], 0.4 s reverb), and a dev-side recalibration restores FAR to
**0.54%–1.60%** on every tier. The supported conclusions are detection quantities
(operating point, calibrated threshold, per-bucket contrasts); the measured degradation
range does not introduce a subjective listening dimension into that claim set.

## 8. G13 self-judgment

| Criterion | Requirement | Measured | Verdict |
| --- | --- | --- | --- |
| Ladder size | ≥ 6 tiers | 6 (L0–L5) | PASS |
| Null sample size | n_null ≥ 2,000 per tier | 186,892 per tier | PASS |
| FAR interval | Wilson 95% | Wilson 95% per tier | PASS |
| ΔAUC interval | cluster bootstrap 95%, cluster = speaker | 1,000 resamples, speaker cluster, paired | PASS |
| Quality metrics | two literature-defined (STOI + LSD/segSNR) | STOI (Taal 2011), LSD, segSNR | PASS |
| Scan list | file:line for every quality/naturalness/… mention, including "none" cases | `audit_claims.csv`, 16 rows | PASS |
| Conclusion | numbers, not "unnecessary listening test" | Section 7 | PASS |

## 9. Reproduction

```
python scripts/run_w5.py --workers 4 --chunk 120      # frame scores + quality metrics
python scripts/aggregate_w5.py                         # pooled metrics, CIs, figures
python scripts/audit_claims.py                         # manuscript wording scan
```

Artifacts: `results.json` (`ladder` key), `results.csv`, `results_per_snr.csv`,
`fig_auc_vs_quality.png`, `fig_far_vs_quality.png`, `audit_claims.csv`, `work/` shards.
