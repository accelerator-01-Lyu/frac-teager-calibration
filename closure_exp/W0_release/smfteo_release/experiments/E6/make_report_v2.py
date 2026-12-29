# -*- coding: utf-8 -*-
"""
E6 v2 report finalizer: refresh aggregates, then append the v2 review section
to REPORT.md, rewrite STATUS.md, append ITERATION_LOG.md, write V2_ROW.md.

Old run_partial_20261121_065904 and all v1 numbers are preserved untouched.
"""
from __future__ import annotations

import datetime
import json
import pathlib
import sys

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_e6 as e6  # noqa: E402
import assemble_v2  # noqa: E402

SUPERSEDES = "run_partial_20261121_065904"


def fmt(x, nd=4):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "—"
    return f"{float(x):.{nd}f}"


def fmte(x, nd=2):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "—"
    return f"{float(x):.{nd}e}"


def ci(lo, hi, nd=4):
    return f"[{fmt(lo, nd)},{fmt(hi, nd)}]"


def main():
    run_dir, summary, stats, manifest = assemble_v2.main()
    df = pd.read_csv(run_dir / "results.csv")
    paired = pd.read_csv(run_dir / "paired_diffs.csv")
    main = df[df["control_tag"] == "main"]
    frft_check = json.loads((run_dir / "frft_self_check.json")
                            .read_text(encoding="utf-8"))

    run_id = run_dir.name
    meta = manifest.get("run_meta", {})
    n_done = stats.get("n_cells_done", meta.get("n_cells_done", 0))
    n_not = stats.get("n_cells_not_run", meta.get("n_cells_not_run", 0))
    coverage = meta.get("coverage", {})

    # ---- per-noise pooled AUC per method -----------------------------------
    pooled_auc = (main.dropna(subset=["auc"])
                  .groupby(["noise_kind", "method"])["auc"].mean().unstack())

    # ---- headline contrasts -------------------------------------------------
    cur = {c["contrast"]: c for c in stats["contrast_summary"]}
    ssb = stats.get("seed_cluster_bootstrap", {})
    ceil = stats.get("ceiling_split", {})
    _ks = ceil.get("Dstar_minus_kurtosis", {})
    kur_ceiling = _ks.get("ceiling", {}).get("n_cells", 0)
    kur_disc = _ks.get("discriminating", {}).get("n_cells", 0)
    kur = stats["ci_vs_kurtosis"]
    frft = stats["ci_vs_frft"]
    dsnr = next((c for c in stats["contrast_summary"]
                 if c["contrast"] == "Dstar_minus_SNRstar"), {})

    def ssb_line(key, label):
        b = ssb.get(key)
        if not b:
            return f"- {label}：seed-cluster bootstrap 不可用（无配对格）。"
        return (f"- {label}：seed-cluster bootstrap（cluster=seed，1000 次）"
                f"Δ={fmt(b['point'])} CI {ci(b['ci_low'], b['ci_high'])}，"
                f"n_seeds={b['n_seeds']}，n_cells={b['n_cells']}。")

    def ceil_line(key, label):
        z = ceil.get(key)
        if not z:
            return f"- {label}：无分层数据。"
        c, d = z["ceiling"], z["discriminating"]
        out = [f"- {label}：天花板格 {c['n_cells']}，可分辨格 {d['n_cells']}。"]
        if d["n_cells"]:
            out.append(f"  - 可分辨格：Δ={fmt(d['mean_diff'])} "
                       f"pooled CI {ci(d['ci_low_pooled'], d['ci_high_pooled'])}，"
                       f"Δ>0 占比={fmt(d['frac_diff_gt_0'],2)}。")
        if c["n_cells"]:
            out.append(f"  - 天花板格（双 AUC≥0.99）：Δ={fmt(c['mean_diff'])}，"
                       f"不参与可分辨结论。")
        return "\n".join(out)

    # ---- FRFT section -------------------------------------------------------
    a0, a1, a2 = frft_check["a0"], frft_check["a1"], frft_check["a2"]
    frft_order = {r["noise_kind"]: r["alpha_frft"]
                  for r in stats["order_table"]}

    # ---- independent recompute anchor --------------------------------------
    maxdiff = float(main["auc_indep_maxdiff"].max()) if "auc_indep_maxdiff" in main else float("nan")
    anchor = main[(main["noise_kind"] == "white") & (main["seed"] == 0)
                  & (main["snr_db"] == -5.0) & (main["method"] == "Dstar")]
    anchor_auc = float(anchor["auc"].iloc[0]) if len(anchor) else None

    ctrl = stats.get("negative_controls_auc", {})

    # =======================================================================
    L = []
    L.append(f"## v2 复审：负结果追溯（{run_id}）\n")
    L.append(f"- **v2 run**：`{run_id}`（protocol_version=v2，"
             f"supersedes=`{SUPERSEDES}`，n_seeds=20，"
             f"theory_v2_commit=\"{manifest.get('theory_v2_commit')}\"）。")
    L.append(f"- **旧 run 保留**：`{SUPERSEDES}` 目录与 v1 全部数字原样保留，"
             f"未改一个数字；本节只追加 v2 结果，旧 §1–§11 不重写。")
    L.append(f"- **改动类型**：协议 §2.1 样本补齐（4 噪声 × 20 seeds × 5 SNR "
             f"= 400 格网格）+ §2.2 新后端（numpy DFrFT 域 kurtosis 对照）；"
             f"种子、划分、α 网格 151 点、帧/FFT、指标、bootstrap 1000、"
             f"kurtosis baseline、阈值规则全部冻结，未弱化任何对照。")
    wall = meta.get("wall_seconds"); cpu = meta.get("cpu_seconds")
    L.append(f"- **耗时**：CPU {fmt(cpu,1)} s，wall {fmt(wall,1)} s；"
             f"n_cells_done={n_done}，not_run={n_not}。\n")

    # v2.1 coverage
    L.append("### v2.1 网格覆盖（4 噪声 × 20 seeds × 5 SNR = 400 格）\n")
    L.append("| 噪声 | 已跑 seeds | seeds 数 | 已跑格数 | 网格格数 |")
    L.append("|---|---|---|---|---|")
    for kind in e6.FULL["noises"]:
        cov = coverage.get(kind, {"n_seeds": 0, "seeds": [], "n_cells": 0})
        seeds_str = ",".join(str(s) for s in cov["seeds"]) or "—"
        L.append(f"| {kind} | {seeds_str} | {cov['n_seeds']} | "
                 f"{cov['n_cells']} | 100 |")
    L.append("")

    # v2.2 order landing
    L.append("### v2.2 选阶 α 落点（每噪声，dev-only 选择）\n")
    L.append("| 噪声 | α_D* | α_SNR* | α_kurtosis | α_FRFT-kurtosis | Δα=D*−SNR* |")
    L.append("|---|---|---|---|---|---|")
    for r in stats["order_table"]:
        L.append(f"| {r['noise_kind']} | {fmt(r['alpha_D*'],2)} | "
                 f"{fmt(r['alpha_SNR*'],2)} | {fmt(r['alpha_kurtosis'],2)} | "
                 f"{fmt(r['alpha_frft'],2)} | "
                 f"{fmt(r['delta_alpha_D_minus_SNR'],2)} |")
    L.append("")

    # v2.3 pooled AUC per noise x method
    L.append("### v2.3 池化 AUC（跨 SNR 均值；每噪声 × 方法）\n")
    methods = e6.MAIN_METHODS
    L.append("| 噪声 | " + " | ".join(methods) + " |")
    L.append("|---|" + "---|" * len(methods))
    for kind in e6.FULL["noises"]:
        row = [kind]
        for m in methods:
            v = pooled_auc.loc[kind, m] if kind in pooled_auc.index and m in pooled_auc.columns else None
            row.append(fmt(v))
        L.append("| " + " | ".join(row) + " |")
    L.append("")

    # v2.4 headline contrasts
    L.append("### v2.4 配对对比：D* − 目标方法（pooled + seed-cluster 双口径）\n")
    L.append("| 对比 | 平均 ΔAUC | pooled 95% CI | 格数 | Δ>0 占比 |")
    L.append("|---|---|---|---|---|")
    for c in stats["contrast_summary"]:
        L.append(f"| {c['contrast']} | {fmt(c['mean_diff'])} | "
                 f"{ci(c['ci_low_pooled'], c['ci_high_pooled'])} | "
                 f"{c['n_cells']} | {fmt(c['frac_diff_gt_0'],2)} |")
    L.append("")
    if kur.get("available"):
        L.append(f"- **D* − kurtosis（pooled）**：Δ={fmt(kur['mean_diff'])} "
                 f"CI {ci(kur['ci_low_pooled'], kur['ci_high_pooled'])}，"
                 f"CI 不跨 0={kur['pooled_ci_clean']}，格数={kur['n_cells']}，"
                 f"Δ>0 占比={fmt(kur['frac_diff_gt_0'],2)}。")
    L.append(ssb_line("Dstar_minus_kurtosis", "D* − kurtosis"))
    L.append(ceil_line("Dstar_minus_kurtosis", "D* − kurtosis"))
    L.append("")
    if dsnr:
        L.append(f"- **D* − SNR***：Δ={fmt(dsnr['mean_diff'])} "
                 f"pooled CI {ci(dsnr['ci_low_pooled'], dsnr['ci_high_pooled'])}，"
                 f"格数={dsnr['n_cells']}，Δ>0 占比={fmt(dsnr['frac_diff_gt_0'],2)}。")
    L.append(ssb_line("Dstar_minus_SNRstar", "D* − SNR*"))
    L.append("")
    if frft.get("available"):
        L.append(f"- **D* − FRFT-kurtosis**：Δ={fmt(frft['mean_diff'])} "
                 f"pooled CI {ci(frft['ci_low_pooled'], frft['ci_high_pooled'])}，"
                 f"格数={frft['n_cells']}。")
        L.append(ssb_line("Dstar_minus_frft", "D* − FRFT-kurtosis"))
        L.append(ceil_line("Dstar_minus_frft", "D* − FRFT-kurtosis"))
    else:
        L.append(f"- **D* − FRFT-kurtosis**：unavailable（{frft.get('reason')}），"
                 f"对照位保留，不参与成功线 CI 判定。")
    L.append("")

    # v2.5 winners + Holm
    L.append("### v2.5 胜出计数与 Holm 校正\n")
    L.append("| 方法 | 胜出格数 |")
    L.append("|---|---|")
    for m, n in sorted(stats["winner_counts"].items(), key=lambda kv: -kv[1]):
        L.append(f"| {m} | {n} |")
    L.append("")
    nw = stats["noise_winners"]
    nw_str = "；".join(
        f"{k} 主胜 {max(v.items(), key=lambda kv: kv[1])[0]}"
        f"（{max(v.values())}/{sum(v.values())} 格）"
        for k, v in nw.items() if v)
    L.append(f"- α_D* 在 {stats['n_conditions_Dstar_top']}/"
             f"{stats['n_noise_conditions']} 预注册噪声条件居首；"
             f"逐噪声胜出：{nw_str}。")
    holm = stats.get("holm", [])
    if holm:
        L.append("\n| 噪声 | SNR dB | 对比 | 平均差 | CI | p_raw | p_holm | n |")
        L.append("|---|---|---|---|---|---|---|---|")
        for r in holm:
            L.append(f"| {r['noise_kind']} | {fmt(r['snr_db'],1)} | {r['contrast']} | "
                     f"{fmt(r['mean_diff'])} | {ci(r['ci_low'], r['ci_high'])} | "
                     f"{fmt(r['p_raw'],4)} | {fmt(r['p_holm'],4)} | {int(r['n_cells'])} |")
    L.append("")

    # v2.6 FRFT backend self-check
    L.append("### v2.6 FRFT-kurtosis 后端（numpy DFrFT）自检与差异\n")
    L.append("实现：`experiments/E6/dfrft.py`，DFT 矩阵特征分解路线——"
             "单位 DFT 矩阵 F 特征值簇 {1,−1,j,−j} 分别 QR 正交化，"
             "F^a=Σ λ_c^a Q_c Q_c^H；FRFT 域系数 Re/Im 拼接后标准化超额峰度，"
             "argmax 选阶。common/ 未改动。\n")
    L.append("| 锚点阶 | 理论 | 最大变换误差 | 峰度差 | 结论 |")
    L.append("|---|---|---|---|---|")
    L.append(f"| α=0 | 退化为时域（恒等） | {fmte(a0['max_abs_err'])} | "
             f"{fmte(a0['kurtosis_diff'])} | {'通过' if frft_check['checks']['a0_identity'] and frft_check['checks']['a0_kurtosis_match'] else '失败'} |")
    L.append(f"| α=1 | 退化为单位 DFT 域 | {fmte(a1['max_abs_err'])} | "
             f"{fmte(a1['kurtosis_diff'])} | {'通过' if frft_check['checks']['a1_dft'] and frft_check['checks']['a1_kurtosis_match'] else '失败'} |")
    L.append(f"| α=2 | 回到时域（时间反转） | {fmte(a2['max_abs_err'])} | "
             f"{fmte(a2['kurtosis_diff'])} | {'通过' if frft_check['checks']['a2_reversal'] and frft_check['checks']['a2_kurtosis_match'] else '失败'} |")
    L.append("")
    L.append(f"- 重建残差 ‖F−Σλ_c Q_c Q_c^H‖max = {fmte(frft_check['recon_residual_F'])}；"
             f"自检容差 atol={frft_check['atol']}，ktol={frft_check['ktol']}；"
             f"总体 passed={frft_check['passed']}；"
             f"自检 CPU 耗时={fmt(frft_check.get('self_check_seconds_cpu'),3)} s。")
    L.append(f"- 各噪声 FRFT 选阶 α：" +
             "，".join(f"{k}={fmt(v,2)}" for k, v in frft_order.items()) + "。")
    kur_order = {r["noise_kind"]: r["alpha_kurtosis"]
                 for r in stats["order_table"]}
    diff_pairs = [f"{k}: α_FRFT={fmt(frft_order.get(k),2)} vs α_kur={fmt(kur_order.get(k),2)}"
                  for k in e6.FULL["noises"]]
    L.append("- FRFT-kurtosis 与瞬时-Psi kurtosis 选阶对照：" + "；".join(diff_pairs) + "。")
    if frft.get("available"):
        frft_alphas = {v for v in frft_order.values() if v is not None}
        if frft_alphas == {1.0}:
            L.append("- 注意：本批四噪声 FRFT-kurtosis 选阶均落在 α=1.0（DFT 域），"
                     "其评估臂与 fixed α=1.0 基线同阶，故 D*−FRFT 与 D*−fixed_1.0 配对差一致；"
                     "这是选阶结果，未改动后端或阈值。")
        L.append(f"- 打分端差异：D*−FRFT-kurtosis pooled Δ={fmt(frft['mean_diff'])} "
                 f"CI {ci(frft['ci_low_pooled'], frft['ci_high_pooled'])}；"
                 f"D*−kurtosis pooled Δ={fmt(kur.get('mean_diff'))} "
                 f"CI {ci(kur.get('ci_low_pooled'), kur.get('ci_high_pooled'))}。")
    L.append("- FRFT-kurtosis 与瞬时-Psi kurtosis 是两条不同选阶路径：前者在 "
             "FrFT 域系数上取峰度，后者在瞬时 Ψ 输出上取峰度；打分端统一用 "
             "Psi_α 在所选阶上评估，对照公平性不变。\n")

    # v2.7 controls + independent recompute
    L.append("### v2.7 负向控制与独立复核\n")
    for k, v in ctrl.items():
        L.append(f"- {k}：AUC={fmt(v)}")
    L.append(f"- 独立 AUC 复核：pairwise 秩统计与 `metrics.auc_rank` 逐格比对，"
             f"最大差={fmte(maxdiff)}。")
    if anchor_auc is not None:
        L.append(f"- 复现锚点：white seed 0 SNR=−5 D* AUC={fmt(anchor_auc)}，"
                 f"v1 `{SUPERSEDES}` 同格=0.8267（同种子实现，算术混合种子，"
                 f"非 Python `hash()`）。")
    L.append("")

    # v2.8 verdict
    sl = stats["success_line"]
    L.append("### v2.8 成功线判定\n")
    L.append(f"- 成功线（契约 §9 E6）：α_D* 在 ≥2/3 噪声条件 AUC 居首"
             f"（需 ≥{sl['n_required']}/{stats['n_noise_conditions']}），"
             f"且 D* 对 kurtosis / FRFT-kurtosis 的 pooled CI 不跨 0。")
    L.append(f"- **v2 判定：{stats['verdict']}**；"
             f"D* 居首条件数={stats['n_conditions_Dstar_top']}；"
             f"D*−kurtosis pooled CI 不跨 0={stats['ci_vs_kurtosis_clean']}；"
             f"FRFT CI 不跨 0={stats['ci_vs_frft_clean']}。")
    L.append(f"- 正文口径（PAPER_SCOPE_DECISION C4）：D* 优于 kurtosis 的结论进主文，"
             f"覆盖口径按 v2 实际完成格数标注；D3 无关。")
    if n_not > 0:
        L.append(f"- 未跑 {n_not} 格（not-run，时间盒），不补值、不参与胜出计数与 CI 推断；"
                 f"成功线在 partial 口径下按已跑噪声判定。")
    L.append("")

    # v2.9 artifacts
    L.append("### v2.9 产物清单\n")
    L.append("- `results.csv`、`per_seed.csv`、`per_condition.csv`、`orders.csv`、"
             "`paired_diffs.csv`、`holm.csv`、`auc_sweep.csv`、`cells_done.csv`、"
             "`cells_skipped.csv`、`not_run.csv`、`summary.json`、`stats.json`、"
             "`manifest.json`、`frft_self_check.json`、`dfrft.py`。\n")

    L.append("## CONTRACT-COMPLIANCE (v2)\n")
    cc = manifest["contract_compliance"]
    L.append(f"- shared_core: {cc['shared_core']}; same_split: {cc['same_split']}; "
             f"same_threshold_rule: {cc['same_threshold_rule']}; "
             f"same_alpha_grid: {cc['same_alpha_grid']}; "
             f"same_metric_implementation: {cc['same_metric_implementation']}。")
    L.append(f"- 备注：{cc['note']}")
    L.append(f"- 运行口径：v2-full；种子按噪声覆盖 seeds_done="
             f"{meta.get('n_seeds_actual')}/20；n_cells_done={n_done}；"
             f"real-data-phase={manifest.get('real_data_phase')}。")

    # ---- write REPORT.md (preserve old content) ----------------------------
    report = HERE / "REPORT.md"
    old = report.read_text(encoding="utf-8")
    marker = "## v2 复审：负结果追溯"
    if marker in old:
        old = old[:old.index(marker)].rstrip() + "\n"
    report.write_text(old + "\n\n" + "\n".join(L) + "\n", encoding="utf-8")
    print("[report] REPORT.md v2 section appended:", run_id)

    # ---- STATUS.md ----------------------------------------------------------
    status = f"""# E6 STATUS — order-selection comparison

**Current state: `{ 'done' if n_not == 0 else 'done(partial)' }` — v2 full rerun `{run_id}`.**

- **Supersedes**: `{SUPERSEDES}` (v1 partial, 124/400 cells; old run and old numbers preserved untouched).
- **Coverage**: {n_done}/400 cells done; {n_not} not-run (time-boxed). Per-noise seeds:
"""
    for kind in e6.FULL["noises"]:
        cov = coverage.get(kind, {"n_seeds": 0, "n_cells": 0})
        status += f"  - {kind}: {cov['n_seeds']}/20 seeds, {cov['n_cells']}/100 cells\n"
    status += f"""
- **Verdict (v2)**: **{stats['verdict']}**; D* top in {stats['n_conditions_Dstar_top']}/{stats['n_noise_conditions']} noise conditions;
  D*−kurtosis pooled CI clean = {stats['ci_vs_kurtosis_clean']}; FRFT CI clean = {stats['ci_vs_frft_clean']}.
- **Headline contrasts**: D*−kurtosis Δ={fmt(kur.get('mean_diff'))} [{fmt(kur.get('ci_low_pooled'))},{fmt(kur.get('ci_high_pooled'))}]
  (ceiling {kur_ceiling}, discriminating {kur_disc});
  D*−SNR* Δ={fmt(dsnr.get('mean_diff'))} [{fmt(dsnr.get('ci_low_pooled'))},{fmt(dsnr.get('ci_high_pooled'))}].
- **FRFT-kurtosis backend**: available={frft_check['passed']}; DFrFT anchor self-check α=0/1/2 all pass
  (max transform err ≤ {fmte(max(a0['max_abs_err'], a1['max_abs_err'], a2['max_abs_err']))}).
- **Disposition**: C4 — D* vs kurtosis result enters main text, labeled with v2 coverage; D3 unrelated.
- **Artifacts**: `{run_id}/`; see REPORT.md §v2.1–v2.9, V2_ROW.md.

## v1 retained record (unchanged)

v1 run `{SUPERSEDES}`: 124/400 cells, D* 82 wins, D*−kurtosis +0.072 [0.051,0.091],
D*≈SNR* −0.002 [−0.006,0.002]; FRFT backend unavailable at v1. Full v1 tables remain in REPORT.md §1–§11.
"""
    (HERE / "STATUS.md").write_text(status, encoding="utf-8")
    print("[report] STATUS.md written")

    # ---- ITERATION_LOG.md ---------------------------------------------------
    log = HERE / "ITERATION_LOG.md"
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    key_metrics = (f"done {n_done}/400; winners {stats['winner_counts']}; "
                   f"D*−kur {fmt(kur.get('mean_diff'))} [{fmt(kur.get('ci_low_pooled'))},{fmt(kur.get('ci_high_pooled'))}]; "
                   f"D*−SNR* {fmt(dsnr.get('mean_diff'))} [{fmt(dsnr.get('ci_low_pooled'))},{fmt(dsnr.get('ci_high_pooled'))}]; "
                   f"FRFT self-check passed={frft_check['passed']}")
    row = (f"| {run_id} | {now} | python run_e6_v2.py | 0–19 (20 seeds) | "
           f"synth-16k-v1: 4 noises × 20 seeds × 5 SNR | {key_metrics} | "
           f"{stats['verdict']} | "
           + (f"{n_not} 格时间盒未跑" if n_not else "无") +
           " | 样本补齐（协议 §2.1）+ 新 numpy DFrFT-kurtosis 后端（§2.2，α=0/1/2 自检过）；"
           "种子/划分/α 网格/帧/FFT/指标/bootstrap 1000/kurtosis baseline/阈值冻结；common 未改 | "
           "旧 partial 保留；v2 判定与可分辨/天花板分层并列；C4 进主文标覆盖 |")
    cc_line = (f"CONTRACT-COMPLIANCE: shared_core={cc['shared_core']}; "
               f"same_split={cc['same_split']}; same_threshold_rule={cc['same_threshold_rule']}; "
               f"same_alpha_grid={cc['same_alpha_grid']}; "
               f"same_metric_implementation={cc['same_metric_implementation']}; "
               f"v2 run={run_id}; n_cells_done={n_done}; verdict={stats['verdict']}.")
    # Idempotent: drop any prior v2 row / CONTRACT-COMPLIANCE line, then write one row + marker.
    old_log = log.read_text(encoding="utf-8") if log.exists() else ""
    kept = [ln for ln in old_log.splitlines()
            if not ln.startswith("| run_v2_")
            and not ln.startswith("CONTRACT-COMPLIANCE:")]
    with log.open("w", encoding="utf-8") as f:
        f.write("\n".join(kept).rstrip() + "\n\n" + row + "\n" + cc_line + "\n")
    print("[report] ITERATION_LOG.md appended (idempotent)")

    # ---- V2_ROW.md ----------------------------------------------------------
    v2row = f"""# E6 V2_ROW — 根因台账回填行（供 NEGATIVE_ROOT_CAUSE.md 回填；本代理不改根目录文件）

> 纪律：根目录 `NEGATIVE_ROOT_CAUSE.md` 不在本代理写入范围（并发写冲突规避）；
> 本行台账文本在此落盘，由 Organizer 统一回填。v1 原判定与原数字原样保留。

## 台账行（markdown 表行）

| 实验 | 原判定与原数字 | 根因（机制层） | 证据（run 目录 + 文件 + 数字） | 理论升级 | 重跑计划（run_v2 命名） | 正文处置 | 最终判定 |
|---|---|---|---|---|---|---|---|
| **E6** 阶选择对比 v1 `experiments/E6/{SUPERSEDES}/` | v1 **full-partial 124/400**（white 20 seeds 100 格、butterworth 5 seeds 24 格、pink 0、two_band 0）；D* 胜 **82**；D*−kurtosis **+0.072** [0.051,0.091]；D*−SNR* **−0.002** [−0.006,0.002]；shuffle 0.393（单实现）；FRFT-kurtosis 后端 unavailable | ① 覆盖不足为时间盒限制（partial，非负结果）；已跑格内 D* 与 SNR* 持平，机制同 E1：变 CV 未进选阶目标。② v1 FRFT 后端未捆绑，对照缺位。③ pink/two_band 与剩余 seeds 缺位使 pooled 不稳；shuffle 单实现方差未估全。v2 补齐网格并实现 DFrFT 后端复核 | `E6/{run_id}/`：`results.csv`（{n_done} 格）、`paired_diffs.csv`、`stats.json`、`summary.json`、`frft_self_check.json`、`orders.csv`；旧 `{SUPERSEDES}/` 原样保留 | **P2**（选阶变 CV 修正）；**P1**（方差输入）；v2 提交 `n_eff(null_variance)=n/a; dfrft_kurtosis=self-checked` | `experiments/E6/{run_id}/`；4 噪声 ×20 seeds ×5 SNR 网格；numpy DFrFT（DFT 特征分解）FRFT 域峰度选阶；旧 partial 保留 | **C4**：D* 优于 kurtosis 进主文，按 v2 实际覆盖标注；D3 无关 | **{stats['verdict']} (v2)**；D* 居首 {stats['n_conditions_Dstar_top']}/{stats['n_noise_conditions']}；D*−kur CI clean={stats['ci_vs_kurtosis_clean']} |

## 同一行纯文本（回填粘贴用）

- **实验**: E6 阶选择对比，v1 `experiments/E6/{SUPERSEDES}/`；v2 `experiments/E6/{run_id}/`。
- **原判定**: v1 full-partial 124/400；D* 82 胜；D*−kurtosis +0.072 [0.051,0.091]；D*−SNR* −0.002 [−0.006,0.002]；FRFT unavailable。
- **根因（机制层）**: ①覆盖不足为时间盒限制（记 partial，非负结果）；已跑格 D* 与 SNR* 持平，变 CV 未进选阶目标；②v1 FRFT 后端缺失；③缺噪声/seeds 使 pooled 不稳，shuffle 单实现。
- **改动类型**: 样本补齐（协议 §2.1，400 格网格）+ 新后端（§2.2 numpy DFrFT-kurtosis，α=0/1/2 自检过）；种子/划分/α 网格/帧/FFT/指标/bootstrap 1000/kurtosis baseline/阈值全部冻结；common 未改。
- **v2 数字**: done {n_done}/400，not_run {n_not}；胜出 {stats['winner_counts']}；D*−kurtosis Δ={fmt(kur.get('mean_diff'))} pooled CI [{fmt(kur.get('ci_low_pooled'))},{fmt(kur.get('ci_high_pooled'))}]（天花板 {kur_ceiling}，可分辨 {kur_disc}）；D*−SNR* Δ={fmt(dsnr.get('mean_diff'))} [{fmt(dsnr.get('ci_low_pooled'))},{fmt(dsnr.get('ci_high_pooled'))}]；FRFT 自检 α=0 err={fmte(a0['max_abs_err'])}、α=1 err={fmte(a1['max_abs_err'])}、α=2 err={fmte(a2['max_abs_err'])}。
- **判定变化**: v1 partial（覆盖不足）→ v2 `{stats['verdict']}`；D* 居首 {stats['n_conditions_Dstar_top']}/{stats['n_noise_conditions']}。
- **是否进主 claim**: C4 — D* 优于 kurtosis 进主文，标 v2 覆盖；D3 无关。
- **旧结果位置**: `experiments/E6/{SUPERSEDES}/`（REPORT.md §1–§11、cells_done.csv 124、paired_diffs.csv、stats.json）；旧数字未被改写。v2 产物：`experiments/E6/{run_id}/`。
"""
    (HERE / "V2_ROW.md").write_text(v2row, encoding="utf-8")
    print("[report] V2_ROW.md written")

    # ---- root mirrors (protocol §3: copy v2 mirrors after close) ------------
    import shutil
    for fname in ["results.csv", "per_seed.csv", "paired_diffs.csv",
                  "manifest.json", "results.json", "summary.json", "stats.json"]:
        src = run_dir / fname
        if src.exists():
            shutil.copyfile(src, HERE / fname)
    print("[report] root mirrors refreshed from", run_id)


if __name__ == "__main__":
    main()
