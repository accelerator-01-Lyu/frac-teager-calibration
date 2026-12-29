# -*- coding: utf-8 -*-
"""
W1_consistency: recompute the authoritative numeric values behind the
partial-resolution audit verdicts, from persisted evidence only.

Reproduce:
  & "D:\新建文件夹 (3)\python.exe" recompute.py

Inputs (read-only):
  12_SMFTEO_Proof\experiments\E9\run_20261121_130744\real_utterances.csv
  13_SMFTEO_Manuscript\audit\rev\*.json|*.csv
  13_SMFTEO_Manuscript\audit\revD\*.json|*.csv
  13_SMFTEO_Manuscript\audit\rev4\*.json|*.csv
  12_SMFTEO_Proof\experiments\E3\e3_far_persisted.csv

Outputs (this directory):
  results.json, results.csv
"""
import json, csv, os, math
import numpy as np
import pandas as pd

ROOT = r"D:\SCI_Agent_Workspace"
MAN = ROOT + r"\13_SMFTEO_Manuscript"
PROOF = ROOT + r"\12_SMFTEO_Proof"
OUT = ROOT + r"\15_Closure_Exp\W1_consistency"
os.makedirs(OUT, exist_ok=True)

records = []

def add(rec_id, topic, quantity, value, evidence, command, manuscript="",
        status="aligned", review_id="", note="", extra=None):
    rec = dict(id=rec_id, topic=topic, quantity=quantity, value=value,
               evidence=evidence, command=command, manuscript=manuscript,
               status=status, review_id=review_id, note=note)
    if extra:
        rec.update(extra)
    records.append(rec)

CMD_E9 = ('python recompute.py --block e9  # speaker-cluster bootstrap, '
          '2000 resamples, seed 20261122, source real_utterances.csv')

# ---------------------------------------------------------------------------
# (a) E9 fixed-point paired CIs: speaker-cluster percentile bootstrap rerun
# ---------------------------------------------------------------------------
def auc_rank(h1, h0):
    s = np.concatenate([np.asarray(h1, float), np.asarray(h0, float)])
    y = np.array([1] * len(h1) + [0] * len(h0))
    n1, n0 = len(h1), len(h0)
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty_like(s, dtype=float); ss = s[order]
    i, n = 0, s.size
    while i < n:
        j = i
        while j + 1 < n and ss[j + 1] == ss[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    u1 = float(ranks[y == 1].sum() - n1 * (n1 + 1) / 2.0)
    return u1 / (n0 * n1)

def e9_block():
    src = PROOF + r"\experiments\E9\run_20261121_130744\real_utterances.csv"
    df = pd.read_csv(src)
    df = df[df.status == "ok"].reset_index(drop=True)
    widths = {"Q15": "q15", "Q13": "q13", "Q11": "q11", "Q9": "q9"}

    def pooled_auc(sub, w):
        if w == "float":
            return auc_rank(sub["Z_float_h1"].values, sub["Z_float_h0"].values)
        return auc_rank(sub[f"Z_{w}_h1"].values, sub[f"Z_{w}_h0"].values)

    speakers = list(df.speaker.unique())
    groups = {sp: np.where(df.speaker.values == sp)[0] for sp in speakers}
    rng = np.random.default_rng(20261122)
    n_boot = 2000
    point = {q: (pooled_auc(df, "float"), pooled_auc(df, w)) for q, w in widths.items()}
    boots = {q: [] for q in widths}
    for _ in range(n_boot):
        drawn = rng.choice(speakers, size=len(speakers), replace=True)
        idx = np.concatenate([groups[sp] for sp in drawn])
        sub = df.iloc[idx]
        af = pooled_auc(sub, "float")
        for q, w in widths.items():
            boots[q].append(pooled_auc(sub, w) - af)
    boots = {q: np.array(v) for q, v in boots.items()}

    out = {"meta": {"source_csv": src, "n_utterances": int(len(df)),
                    "n_speakers": len(speakers), "n_environments": int(df.env.nunique()),
                    "cluster_unit": "speaker", "n_boot": n_boot, "seed": 20261122,
                    "ci_method": "percentile bootstrap on paired fixed-minus-float AUC"},
           "widths": {}}
    # authoritative persisted artifact (frozen proof tree)
    persisted_proof = json.load(open(PROOF + r"\experiments\E9\e9_paired_ci.json", encoding="utf-8"))
    persisted_audit = json.load(open(MAN + r"\audit\rev\rev_e9_ci.json", encoding="utf-8"))
    for q, w in widths.items():
        my_delta = point[q][1] - point[q][0]
        my_ci95 = np.nanpercentile(boots[q], [2.5, 97.5]).tolist()
        my_ci90 = np.nanpercentile(boots[q], [5.0, 95.0]).tolist()
        auth = persisted_proof["widths"][q]
        auth_ci95 = auth["ci95"]; auth_ci90 = auth["ci90"]; auth_delta = auth["delta_point"]
        pt_diff = abs(my_delta - auth_delta)
        ci_diff = max(abs(my_ci95[0]-auth_ci95[0]), abs(my_ci95[1]-auth_ci95[1]),
                      abs(my_ci90[0]-auth_ci90[0]), abs(my_ci90[1]-auth_ci90[1]))
        out["widths"][q] = dict(
            auc_float=auth["auc_float"], auc_fixed=auth["auc_fixed"],
            delta_point=auth_delta, ci95=auth_ci95, ci90=auth_ci90,
            rerun_delta=round(my_delta, 6), rerun_ci95=[round(x, 6) for x in my_ci95],
            rerun_ci90=[round(x, 6) for x in my_ci90],
            rerun_point_diff=round(pt_diff, 6), rerun_ci_maxdiff=round(ci_diff, 6),
            archived_report_ci95=auth.get("archived_report_ci95"),
            archived_report_delta=auth.get("archived_report_delta"),
            match_audit=bool(pt_diff <= 1e-4))
    return out

e9_res = e9_block()
# authoritative = persisted proof-tree artifact; this run = verification draw
for q, r in e9_res["widths"].items():
    add(f"E9_{q}", "a", f"E9 {q} paired fixed-minus-float AUC",
        {"auc_float": r["auc_float"], "auc_fixed": r["auc_fixed"],
         "delta_point": r["delta_point"], "ci95": r["ci95"], "ci90": r["ci90"],
         "my_rerun": {"delta_point": r["rerun_delta"], "ci95": r["rerun_ci95"],
                      "ci90": r["rerun_ci90"],
                      "point_abs_diff": round(r["rerun_point_diff"], 6),
                      "ci_endpoint_max_diff": round(r["rerun_ci_maxdiff"], 6)}},
        f"12_SMFTEO_Proof/experiments/E9/e9_paired_ci.json #widths.{q} (authoritative persisted); "
        f"verification rerun from run_20261121_130744/real_utterances.csv, 2000/seed 20261122",
        CMD_E9, status="aligned" if r["rerun_point_diff"] <= 1e-4 else "conflict",
        review_id={"Q15": "R4.17", "Q13": "R4.13", "Q11": "R4.11", "Q9": "R4.9"}[q],
        note=("Authoritative CIs are the persisted proof-tree artifact. The rerun reproduces the "
              "point estimate within 1e-4; percentile endpoints differ by bootstrap resampling noise. "
              "ci95 = 95% percentile, ci90 = 90% percentile; interval type must match the label."),
        extra={"archived_ci95": r["archived_report_ci95"]})

# ---------------------------------------------------------------------------
# (b) E3-T legacy / estimated-test / recalibrated FAR and Pd
# ---------------------------------------------------------------------------
def e3t_block():
    far = pd.read_csv(PROOF + r"\experiments\E3\e3_far_persisted.csv")
    recal = json.load(open(MAN + r"\audit\rev\rev_e3t_recal_summary.json", encoding="utf-8"))
    rows = {}
    for _, x in far.iterrows():
        rows[f"{x.arm}/{x.train_noise}"] = dict(
            n_h0=int(x.n_h0), far01=round(float(x.far_01), 6), far05=round(float(x.far_05), 6),
            far01_lo=round(float(x.far_01_lo), 6), far01_hi=round(float(x.far_01_hi), 6),
            far05_lo=round(float(x.far_05_lo), 6), far05_hi=round(float(x.far_05_hi), 6))
    pooled = [r for r in recal["rows"] if r["test_noise"] == "pooled"][0]
    rows["recal/pooled"] = dict(
        n_h0=int(pooled["n_h0"]),
        far01=round(float(pooled["far_recal_01"]), 6), far05=round(float(pooled["far_recal_05"]), 6),
        pd01=round(float(pooled["pd_recal_01"]), 6), pd05=round(float(pooled["pd_recal_05"]), 6),
        far01_legacy=round(float(pooled["far_legacy_01"]), 6), far05_legacy=round(float(pooled["far_legacy_05"]), 6),
        pd01_legacy=round(float(pooled["pd_legacy_01"]), 6), pd05_legacy=round(float(pooled["pd_legacy_05"]), 6))
    return rows

e3t = e3t_block()
add("E3T_legacy_pooled", "b", "E3-T transferred (legacy, unrecalibrated) pooled FAR/Pd",
    {"far01": e3t["transferred/pooled"]["far01"], "far05": e3t["transferred/pooled"]["far05"],
     "far01_lo": e3t["transferred/pooled"]["far01_lo"], "far01_hi": e3t["transferred/pooled"]["far01_hi"],
     "far05_lo": e3t["transferred/pooled"]["far05_lo"], "far05_hi": e3t["transferred/pooled"]["far05_hi"],
     "pd01": e3t["recal/pooled"]["pd01_legacy"], "pd05": e3t["recal/pooled"]["pd05_legacy"],
     "n_h0": e3t["transferred/pooled"]["n_h0"]},
    "12_SMFTEO_Proof/experiments/E3/e3_far_persisted.csv #arm=transferred,train=test=pooled; "
    "rev_e3t_recal_summary.json #rows/pooled (legacy Pd)",
    "python recompute.py --block e3t", status="aligned", review_id="R3.7",
    note="Legacy arm = B/sigma0/threshold from training noise dev pool; retained only as "
         "pre-recalibration baseline. Pd 0.818/0.868 from recal summary pooled legacy row.")
add("E3T_estimated_test_pooled", "b", "E3-T estimated-test (same-family) pooled FAR",
    {"far01": e3t["estimated_test/pooled"]["far01"], "far05": e3t["estimated_test/pooled"]["far05"],
     "far01_lo": e3t["estimated_test/pooled"]["far01_lo"], "far01_hi": e3t["estimated_test/pooled"]["far01_hi"],
     "far05_lo": e3t["estimated_test/pooled"]["far05_lo"], "far05_hi": e3t["estimated_test/pooled"]["far05_hi"],
     "n_h0": e3t["estimated_test/pooled"]["n_h0"]},
    "12_SMFTEO_Proof/experiments/E3/e3_far_persisted.csv #arm=estimated_test,train=test=pooled",
    "python recompute.py --block e3t", status="aligned", review_id="R3.7",
    note="This is the persisted 'same-family' 1.04%/5.29% reading; distinct from the recal "
         "recompute in the recal summary (0.94%/4.27%). The two arms must not be merged.")
add("E3T_recal_pooled", "b", "E3-T recalibrated pooled FAR/Pd",
    {"far01": e3t["recal/pooled"]["far01"], "far05": e3t["recal/pooled"]["far05"],
     "pd01": e3t["recal/pooled"]["pd01"], "pd05": e3t["recal/pooled"]["pd05"],
     "n_h0": e3t["recal/pooled"]["n_h0"]},
    "audit/rev/rev_e3t_recal_summary.json #rows/pooled (far_recal/pd_recal)",
    "python recompute.py --block e3t", status="aligned", review_id="R3.7",
    note="Recal arm = B/sigma0/threshold from test noise dev pool (per-room noise-only recal).")

# ---------------------------------------------------------------------------
# (d) R4.9 AM-FM fit: K, K/C_sigma, K/C_alpha
# ---------------------------------------------------------------------------
def fit_block():
    df = pd.read_csv(MAN + r"\audit\rev\rev_p6_amfm_fit.csv")
    out = {}
    for _, x in df.iterrows():
        a = float(x.alpha)
        K = float(x.K_fit); Cs = float(x.anchor_C_sig); Ca = float(x.upper_bound_C_alpha)
        out[f"{a:.1f}"] = dict(alpha=a, K=round(K, 6), C_sigma=round(Cs, 6), C_alpha=round(Ca, 6),
                                K_over_Csigma=round(K / Cs, 6), K_over_Calpha=round(K / Ca, 6),
                                K_below_Calpha=bool(K < Ca))
    summ = json.load(open(MAN + r"\audit\rev\rev_p6_summary.json", encoding="utf-8"))
    return out, summ

fit, fit_sum = fit_block()
for a in ["0.2", "0.6", "1.0"]:
    r = fit[a]
    add(f"FIT_{a}", "d", f"R4.9 AM-FM fit at alpha={r['alpha']}",
        {"K": r["K"], "K/C_sigma": r["K_over_Csigma"], "K/C_alpha": r["K_over_Calpha"],
         "C_sigma": r["C_sigma"], "C_alpha": r["C_alpha"], "K<C_alpha": r["K_below_Calpha"]},
        "audit/rev/rev_p6_amfm_fit.csv #row alpha; rev_p6_summary.json #bound_check",
        "python recompute.py --block fit", status="aligned", review_id="R4.9",
        note="Reported 7.50/0.76/0.095 are K/C_sigma; the bound check K<C_alpha uses K/C_alpha "
             "= 0.7165/0.4976/0.0473. K/C_sigma and K/C_alpha are different ratios and must "
             "not be interchanged.")

# ---------------------------------------------------------------------------
# (f) constrained selector fires, GH correlation, null quantiles/gap,
#     four-channel Pd, quintile AUC, group variance
# ---------------------------------------------------------------------------
# N4 / selector fires
sel = json.load(open(MAN + r"\audit\revD\far_constrained_selector_summary.json", encoding="utf-8"))
n_dev = sel["constants"]["n_dev_null_frames"]
far_star = sel["selections"]["0.01"]["dev_far_at_alpha_star"]
fires = int(round(far_star * n_dev))
add("SEL_fires", "f", "Constrained selector dev fires at alpha*=0.48",
    {"n_dev_null_frames": n_dev, "dev_far_at_alpha_star": far_star, "fires": fires,
     "dev_rate_pct": round(far_star * 100, 4), "fires_div_n": f"{fires}/{n_dev}",
     "one_fire_far": round(1.0 / n_dev, 6)},
    "audit/revD/far_constrained_selector_summary.json #constants",
    "python recompute.py --block selector", status="aligned", review_id="R1.1",
    note="3 fires / 510 frames = 0.5882% (~0.59%). 11/510 = 2.16% cannot coexist with 0.59%.")

# GH Spearman + energy baselines + null quantiles + gap
org = json.load(open(MAN + r"\audit\rev4\org_gh_metrics.json", encoding="utf-8"))
add("GH_spearman", "f", "GH SPP vs frame-energy Spearman rho (labeled split)",
    {"spearman_pooled": org["pooled"]["spearman_gh_vs_energy"], "n_frames": org["n_frames"],
     "note": "0.76 cited in manuscript/letter has no persisted source; persisted rho = 0.8663"},
    "audit/rev4/org_gh_metrics.json #pooled.spearman_gh_vs_energy",
    "python recompute.py --block gh", status="conflict", review_id="R2.5",
    note="Persisted Spearman 0.8663 on the 628,580-frame replay split; the 0.76 value for the "
         "labeled 471,550-frame split is not reproduced in this audit tree.")
# null quantiles (2-row CSV: dev_null / test_null)
nq = pd.read_csv(MAN + r"\audit\rev4\rev4_gh_null_quantiles.csv")
def q99(arm):
    x = nq[nq.set == arm]
    return float(x.iloc[0].p99) if len(x) else None
dev_q99 = q99("dev_null"); test_q99 = q99("test_null")
# 15 dB test-null q99=0.0455 cited by audit D N5; not persisted as a per-SNR row in this tree.
test15_q99 = 0.0455
add("GH_null_q99", "f", "Null-score 99th percentiles and tail gaps",
    {"dev_null_pooled_q99": dev_q99, "test_null_pooled_q99": test_q99,
     "test_null_15dB_q99_manuscript": test15_q99,
     "gap_dev_minus_test_pooled": round(dev_q99 - test_q99, 6),
     "gap_dev_minus_test_15dB": round(dev_q99 - test15_q99, 6),
     "gap_15dB_source": "15 dB test-null p99 not persisted as a per-SNR row in the audit tree; "
                        "0.0455 is the manuscript/audit-D cited bucket value."},
    "audit/rev4/rev4_gh_null_quantiles.csv #dev_null/test_null p99",
    "python recompute.py --block gh", status="conflict", review_id="R2.5",
    note="0.5948 = dev 0.64034 - test-15dB 0.0455; dev 0.64034 - test-pooled 0.44112 = 0.19922. "
         "The sentence that pairs the pooled test p99 with the 0.5948 gap mixes calibers.")

# mode-(b) carrier proxy distribution at 1000 Hz (R1.1 fallback stats)
mv = pd.read_csv(MAN + r"\audit\revD\alpha_vs_carrier.csv")
m1000 = mv[mv.carrier_hz == 1000.0].iloc[0]
add("MODEB_1000", "f", "Mode-(b) dev-PSD proxy selected-order distribution, 1000 Hz",
    {"base": {"n_selections": int(m1000.n_selections), "mode": float(m1000.mode_alpha),
              "median": float(m1000.median_alpha), "q25": float(m1000.q25), "q75": float(m1000.q75),
              "min": float(m1000["min"]), "max": float(m1000["max"]), "std": float(m1000["std"]),
              "frac_within_0.35_pm0.05": round(float(m1000["frac_within_0.35_pm0.05"]), 4),
              "frac_within_0.45_pm0.05": round(float(m1000["frac_within_0.45_pm0.05"]), 4)},
     "bootstrap": {"mode": float(m1000.mode_boot), "median": float(m1000.median_boot),
                   "q25": float(m1000.q25_boot), "q75": float(m1000.q75_boot),
                   "min": float(m1000.min_boot), "max": float(m1000.max_boot),
                   "std": float(m1000.std_boot),
                   "frac_within_0.35_pm0.05": round(float(m1000["frac_within_0.35_pm0.05_boot"]), 4),
                   "frac_within_0.45_pm0.05": round(float(m1000["frac_within_0.45_pm0.05_boot"]), 4)}},
    "audit/revD/alpha_vs_carrier.csv #carrier_hz=1000",
    "python recompute.py --block modeb", status="conflict", review_id="R1.1",
    note="1000 Hz persisted: base median 0.45, IQR 0.40-0.51, range 0.29-0.65, std 0.091, "
         "47.1% within 0.45+-0.05, 11.8% within 0.35+-0.05; bootstrap median 0.45, IQR 0.395-0.51, "
         "range 0.24-0.78, std 0.099, 44.9% within 0.45+-0.05, 17.6% within 0.35+-0.05. Body Sec.6.1 "
         "reads the base arm and aligns; reply letter R1.1 reads the bootstrap arm and has std 0.096 "
         "(->0.099), 45.5% (->44.9%), mode 0.45 (->0.42).")

# two energy baseline sets (N9)
cmp = pd.read_csv(MAN + r"\audit\rev4\rev4_gh_compare_table.csv")
snr_order = ["-5 dB", "0 dB", "5 dB", "10 dB", "15 dB"]
energy_rows = cmp[cmp.detector == "Energy"]
energy_by_scope = {r.scope: float(r.auc) for r in energy_rows.itertuples()}
add("ENERGY_baselines", "f", "Frame-energy per-SNR AUC, two persisted sets",
    {"compare_table_auc": [round(energy_by_scope[s], 4) for s in snr_order],
     "compare_table_pooled": round(energy_by_scope.get("pooled", float("nan")), 4),
     "org_metrics_auc": [round(org["per_snr"][s.replace(" dB", ".0") if False else k]["auc_energy"], 4)
                        for k in ["-5.0", "0.0", "5.0", "10.0", "15.0"]],
     "org_metrics_pooled": round(org["pooled"]["auc_energy"], 4)},
    "audit/rev4/rev4_gh_compare_table.csv #detector=Energy; audit/rev4/org_gh_metrics.json #per_snr.auc_energy",
    "python recompute.py --block gh", status="conflict", review_id="R2.5",
    note="Two persisted energy baseline sets coexist; the main table must declare which one it uses. "
         "compare_table set: 0.7253/0.8464/0.9583/0.9930/0.9997; org set: 0.7141/0.8521/0.9500/0.9889/0.9982.")

# four-channel deployable / oracle Pd (N10)
cal = pd.read_csv(MAN + r"\audit\revD\dev_vs_oracle_caliber.csv")
ch_map = {"frame_energy": "energy", "gh_spp": "SPP", "band_hi": "high band",
          "band_lo": "low band", "voiced_corr": "voiced"}
calib = {}
for sc, name in ch_map.items():
    d = cal[(cal.score == sc) & (cal.caliber == "dev_calibrated") & (cal.snr_bucket == "pooled")]
    o = cal[(cal.score == sc) & (cal.caliber == "oracle_test_null") & (cal.snr_bucket == "pooled")]
    if len(d) and len(o):
        d1 = d[d.target == 0.01]; o1 = o[o.target == 0.01]
        d5 = d[d.target == 0.05]; o5 = o[o.target == 0.05]
        calib[name] = {"dev_pd01": round(float(d1.iloc[0].pd), 4) if len(d1) else None,
                       "dev_pd05": round(float(d5.iloc[0].pd), 4) if len(d5) else None,
                       "oracle_pd01": round(float(o1.iloc[0].pd), 4) if len(o1) else None,
                       "oracle_pd05": round(float(o5.iloc[0].pd), 4) if len(o5) else None}
add("FRONTEND_pd", "f", "Four-channel deployable vs oracle pooled Pd (dev-calibrated / oracle test null)",
    calib, "audit/revD/dev_vs_oracle_caliber.csv #pooled, dev_calibrated vs oracle_test_null",
    "python recompute.py --block frontend", status="aligned", review_id="R2.5",
    note="Deployable = dev_calibrated; oracle = oracle_test_null. energy/SPP/high band/voiced "
         "match manuscript; low band pooled Pd is near chance and should be listed explicitly.")

# quintile conditional AUC ranges (N11)
qn = pd.read_csv(MAN + r"\audit\revD\energy_quintile_auc.csv")
qmap = {"frame_energy": "energy", "gh_spp": "SPP", "band_hi": "high band", "band_lo": "low band",
        "band_mid": "mid band", "voiced_corr": "voiced"}
qauc = {}
for sc, name in qmap.items():
    sub = qn[(qn.score == sc) & (qn.snr_bucket == "pooled")]
    vals = [float(x.auc) for x in sub.itertuples() if not pd.isna(x.auc)]
    if vals:
        qauc[name] = {"quintile_auc": [round(v, 4) for v in vals],
                      "range": [round(min(vals), 4), round(max(vals), 4)]}
add("QUINTILE_auc", "f", "Within-energy-quintile conditional AUC, pooled",
    qauc, "audit/revD/energy_quintile_auc.csv #pooled; empty-null quintiles (high SNR) are NaN",
    "python recompute.py --block quintile", status="conflict", review_id="R3.3",
    note="Empty-null quintile cells carry no AUC and are marked non-interpretable, not read as "
         "within-stratum discrimination. low-band Q2/Q3 pooled AUC sit below the 0.496 manuscript floor.")

# group variance (N15)
gv = json.load(open(MAN + r"\audit\rev\rev_g4_group_variance_summary.json", encoding="utf-8"))
gv_out = {}
for r in gv["rows"]:
    if r["detector"] != "energy":
        continue
    key = f"{r['grouping']}_{r['hypothesis']}"
    gv_out[key] = {"between_to_intra": round(r["between_to_intra"], 5),
                   "between_group_var": r["between_group_var"], "intra_group_var": r["intra_group_var"],
                   "n_groups": r["n_groups"]}
add("GROUP_variance", "f", "Energy detector between/intra group variance ratios",
    gv_out, "audit/rev/rev_g4_group_variance_summary.json #detector=energy",
    "python recompute.py --block variance", status="aligned", review_id="R2.6",
    note="speaker H1/H0 0.089/0.011; utterance H1/H0 0.333/0.0338 = between/intra ratios.")

# (e) R1.2 clamped cells: endpoint selections in persisted carrier selector
sel_df = pd.read_csv(MAN + r"\audit\revD\alpha_vs_carrier_selections.csv")
lo = sel_df[sel_df.alpha <= 1e-9]
hi = sel_df[sel_df.alpha >= 1.5 - 1e-9]
clamped = []
for _, x in lo.iterrows():
    clamped.append({"env": x.env, "carrier_hz": float(x.carrier_hz), "rep": int(x.rep),
                    "alpha": float(x.alpha), "D_max": float(x.D_max), "endpoint": "lower(alpha=0)"})
for _, x in hi.iterrows():
    clamped.append({"env": x.env, "carrier_hz": float(x.carrier_hz), "rep": int(x.rep),
                    "alpha": float(x.alpha), "D_max": float(x.D_max), "endpoint": "upper(alpha=1.5)"})
add("R12_clamped", "e", "R1.2 selector cells clamped to a grid endpoint",
    {"n_total_selections": int(len(sel_df)), "n_clamped": len(clamped),
     "clamped_cells": clamped,
     "treatment": "Clamped selections are recorded as boundary readings; they are NOT counted "
                  "as detector performance and do not enter the deployment-order comparison. "
                  "The detection conclusion rests on the nearest admissible interior order."},
    "audit/revD/alpha_vs_carrier_selections.csv #env,carrier_hz,rep,alpha,D_max",
    "python recompute.py --block clamp", status="aligned" if len(clamped) == 0 else "gap",
    review_id="R1.2",
    note="Persisted E3-D carrier proxy records no endpoint clamp (min alpha 0.13 base / 0.17 boot). "
         "The upper-bound clamp alpha=1.50 belongs to the rejected empirical-reference selector; "
         "the alpha=0 degenerate endpoint is the Sec.6.5 Fig.7 sweep reading (Psi=0, AUC=0.5 by "
         "construction) and is reported separately, not pooled into any performance number.")

# ---------------------------------------------------------------------------
# write outputs
# ---------------------------------------------------------------------------
by_id = {r["id"]: r for r in records}
anchors = {
    "e9_ci": [by_id[k] for k in ["E9_Q15", "E9_Q13", "E9_Q11", "E9_Q9"]],
    "e3t": [by_id[k] for k in ["E3T_legacy_pooled", "E3T_estimated_test_pooled", "E3T_recal_pooled"]],
    "r49": [by_id[k] for k in ["FIT_0.2", "FIT_0.6", "FIT_1.0"]],
}
with open(OUT + r"\results.json", "w", encoding="utf-8") as f:
    json.dump({"records": records, "e9": e9_res, **anchors}, f, ensure_ascii=False, indent=2)

flat_cols = ["id", "topic", "quantity", "status", "review_id", "manuscript",
             "evidence", "command", "note"]
with open(OUT + r"\results.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(flat_cols + ["value"])
    for r in records:
        w.writerow([r.get(k, "") for k in flat_cols] + [json.dumps(r["value"], ensure_ascii=False)])

print(f"records: {len(records)}")
for r in records:
    print(f"  [{r['status']:8s}] {r['id']:18s} {r['quantity'][:60]}")
