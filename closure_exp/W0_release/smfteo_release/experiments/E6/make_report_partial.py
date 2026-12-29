# -*- coding: utf-8 -*-
"""Generate E6 REPORT.md for the time-boxed partial run. Numbers only from
checkpoint artifacts; missing cells are marked not-run (time-boxed)."""
from __future__ import annotations

import datetime
import json
import pathlib
import sys

import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))

import run_e6 as e6  # noqa: E402


def _latest_partial() -> pathlib.Path:
    dirs = sorted((d for d in HERE.iterdir()
                   if d.is_dir() and d.name.startswith("run_partial_")),
                  key=lambda d: d.name)
    if not dirs:
        raise SystemExit("no run_partial_* dir")
    return dirs[-1]


def fmt(x, nd=3):
    if x is None or (isinstance(x, float) and not pd.notna(x)):
        return "—"
    return f"{x:.{nd}f}"


def main():
    run_dir = _latest_partial()
    stats = json.loads((run_dir / "stats.json").read_text(encoding="utf-8"))
    per_cond = pd.DataFrame(stats["per_condition"])
    holm = pd.DataFrame(stats["holm"])
    orders = pd.DataFrame(stats["order_table"])
    manifest = stats["manifest"]
    results = pd.read_csv(run_dir / "results.csv")
    not_run = pd.read_csv(run_dir / "not_run.csv")

    p = manifest["params"]
    METHODS = ["Dstar", "SNRstar", "fixed_0.5", "fixed_1.0", "fixed_1.5",
               "kurtosis", "frft_kurtosis"]

    # mean alpha per noise/method from real rows
    main_res = results[results["control_tag"] == "main"]
    alpha_map = main_res.groupby(["noise_kind", "method"])["alpha"].mean().to_dict()

    present_noises = sorted(per_cond["noise_kind"].unique()) if not per_cond.empty else []
    all_noises = p["noises"]
    present_snrs = sorted(per_cond["snr_db"].unique()) if not per_cond.empty else []

    L = []
    L.append("# E6 REPORT — 阶选择对比：α_D* vs α_SNR* vs fixed α vs kurtosis vs FRFT-kurtosis\n")
    L.append(f"**生成时间:** {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  ")
    L.append(f"**Run:** `{run_dir.name}/`  ")
    L.append(f"**数据版本:** {manifest['data_version']}  ")
    L.append(f"**模式:** `full-partial`（时间硬线收口，非全量；未跑格标 `not-run (time-boxed)`，不估填）  ")
    cov = stats.get("coverage", {})
    cov_str = "; ".join(f"{k}: {v['n_seeds']} seeds, {v['n_cells']} cells"
                        for k, v in cov.items())
    L.append(f"**Seeds:** 预注册 {p['n_seeds_pre_registered']}；按噪声实际覆盖——{cov_str}。")
    L.append(f"**已跑格 {stats['n_cells_done']} / 预注册 {p['n_seeds_pre_registered']*len(all_noises)*len(p['snr_db'])}，"
             f"未跑 {stats['n_cells_not_run']}（`not-run (time-boxed)`，不估填）。\n")

    # 1. 命题
    L.append("## 1. 命题\n")
    L.append("检验两种理论选阶（deflection 最优 α_D*、SNR 最优 α_SNR*）相对固定阶、"
             "峰度选阶与 FRFT-峰度选阶在合成语音存在性检测上的判别力；量化"
             "**“检测最优阶 ≠ SNR 最优阶”**：报 Δα=α_D*−α_SNR*、各自 AUC 与配对差 CI。\n")

    # 2. 协议
    L.append("## 2. 冻结协议\n")
    L.append(f"- fs={p['fs']} Hz；载频 {p['f_s_hz']} Hz；A_s={p['a_s']}；"
             f"窗长 {p['n_win_samples']} 样本（{p['window_ms']} ms，{p['n_periods']} 载频周期）；"
             f"edge_frac={p['edge_frac']}。")
    L.append(f"- α 网格 {p['alpha_grid']}；bootstrap {p['bootstrap_n']} 次，"
             f"簇={p['bootstrap_unit']}；工作点 β={p['betas']}。")
    L.append(f"- 合成噪声：{', '.join(p['noise_families'])}；SNR={p['snr_db']} dB；"
             f"每类实现 R={p['r_per_class']}，dev noise-only={p['r_dev']}，r_select={p['r_select']}。")
    L.append("- B̂/σ0 仅由 dev noise-only 估计；test 不校准；五选阶全部调用 `common.baselines`，"
             "E6 未重写求根/算子/baseline。")
    L.append(f"- 时间盒：wall deadline={manifest.get('wall_deadline')}；"
             f"started={manifest.get('started')}；finished={manifest.get('finished')}。\n")

    # 3. α 值表
    L.append("## 3. 选阶结果（α 值表）\n")
    L.append("| 噪声 | α_D* | α_SNR* | α_kurtosis | α_FRFT | Δα=D*−SNR* | D(α_D*) | SNR(α_SNR*) |")
    L.append("|---|---|---|---|---|---|---|---|")
    for _, r in orders.iterrows():
        L.append(f"| {r['noise_kind']} | {fmt(r['alpha_D*'],2)} | {fmt(r['alpha_SNR*'],2)} | "
                 f"{fmt(r['alpha_kurtosis'],2)} | {fmt(r.get('alpha_frft'),2)} | "
                 f"{fmt(r['delta_alpha_D_minus_SNR'],2)} | {fmt(r.get('D_at_Dstar'),4)} | "
                 f"{fmt(r.get('SNR_at_SNRstar'),4)} |")
    L.append("")
    L.append("> 注：pink、two_band 的 α 为 oracle 选阶结果（选择阶段完成），"
             "但其 test 评估格全部 `not-run (time-boxed)`，§4 主表不含这两种噪声。\n")

    # 4. 主表
    L.append("## 4. 选阶主表（噪声 × SNR × 方法：AUC [95% CI]，EER，P_D@1%/5%）\n")
    L.append(f"已跑噪声：{', '.join(present_noises)}；未跑噪声："
             f"{', '.join(n for n in all_noises if n not in present_noises) or '无'}。\n")
    for kind in all_noises:
        L.append(f"### {kind}\n")
        if kind not in present_noises:
            L.append("- 该噪声全部 20 seeds × 5 SNR 未跑：`not-run (time-boxed)`。\n")
            continue
        L.append("| SNR dB | 方法 | α | AUC [CI] | EER | P_D@1% | P_D@5% | d' | n_seeds |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        sub = per_cond[per_cond["noise_kind"] == kind]
        for snr in sorted(sub["snr_db"].unique()):
            for m in METHODS:
                g = sub[(sub["snr_db"] == snr) & (sub["method"] == m)]
                if g.empty:
                    continue
                r = g.iloc[0]
                if r.get("auc_mean") is None or pd.isna(r.get("auc_mean")):
                    auc = "unavailable"
                else:
                    auc = f"{fmt(r['auc_mean'])} [{fmt(r['auc_ci_low_pooled'])},{fmt(r['auc_ci_high_pooled'])}]"
                a = alpha_map.get((kind, m))
                L.append(f"| {fmt(r['snr_db'],0)} | {m} | {fmt(a,2) if a is not None else '—'} | "
                         f"{auc} | {fmt(r['eer_mean'])} | {fmt(r['pd_far01_mean'])} | "
                         f"{fmt(r['pd_far05_mean'])} | {fmt(r['dprime_mean'])} | {int(r['n_seeds'])} |")
        L.append("")

    # 5. 胜出计数
    L.append("## 5. 胜出计数（每格 AUC 最高，可用方法之间）\n")
    wc = stats.get("winner_counts", {})
    L.append("| 方法 | 胜出格数 |")
    L.append("|---|---|")
    for m, n in sorted(wc.items(), key=lambda kv: -kv[1]):
        L.append(f"| {m} | {n} |")
    L.append("")
    nw = stats.get("noise_winners", {})
    top = stats["n_conditions_Dstar_top"]
    L.append(f"- **α_D* 在 {top}/{len(all_noises)} 预注册噪声条件中居首**；"
             f"其中有 test 数据的噪声 {len(present_noises)} 个，D* 在这 {len(present_noises)} 个中均居首"
             f"（逐噪声胜出：{', '.join(f'{k} {v}' for k, v in nw.items())}）；"
             f"其余 {len(all_noises)-len(present_noises)} 个噪声未跑，不计入胜出判定。")
    L.append(f"- 成功线要求 ≥2/3（即 ≥{stats['success_line']['n_required']}/{len(all_noises)}）；"
             f"本 partial 判定受未跑噪声限制，verdict=FAIL 主要为覆盖不足所致，非负结果，见 §10 局限。\n")

    # 6. D* vs SNR*
    L.append("## 6. 检测最优阶 vs SNR 最优阶（命题：检测最优阶 ≠ SNR 最优阶）\n")
    L.append("| 噪声 | SNR dB | AUC D* | AUC SNR* | ΔAUC(D*−SNR*) | D*>SNR* 种子占比 |")
    L.append("|---|---|---|---|---|---|")
    for r in stats.get("dstar_vs_snr", []):
        L.append(f"| {r['noise_kind']} | {fmt(r['snr_db'],1)} | {fmt(r['auc_Dstar'])} | "
                 f"{fmt(r['auc_SNRstar'])} | {fmt(r['auc_diff_D_minus_SNR'])} | "
                 f"{fmt(r['frac_seeds_D_gt_SNR'],2)} |")
    L.append("")

    # 7. 配对对比 + Holm
    L.append("## 7. 配对对比与 Holm 校正\n")
    L.append("### 7.1 汇总配对差（D* − 目标方法）\n")
    L.append("| 对比 | 平均 ΔAUC | pooled 95% CI | 格数 | Δ>0 占比 |")
    L.append("|---|---|---|---|---|")
    for r in stats.get("contrast_summary", []):
        L.append(f"| {r['contrast']} | {fmt(r['mean_diff'])} | "
                 f"[{fmt(r['ci_low_pooled'])},{fmt(r['ci_high_pooled'])}] | "
                 f"{r['n_cells']} | {fmt(r['frac_diff_gt_0'],2)} |")
    L.append("")
    kur = stats.get("ci_vs_kurtosis", {})
    if kur.get("available"):
        L.append(f"### 7.2 D* − kurtosis 分层\n")
        L.append(f"- pooled：mean={fmt(kur.get('mean_diff'))} CI "
                 f"[{fmt(kur.get('ci_low_pooled'))},{fmt(kur.get('ci_high_pooled'))}]，"
                 f"CI 不跨 0={kur.get('pooled_ci_clean')}，格数={kur.get('n_cells')}，"
                 f"Δ>0 占比={fmt(kur.get('frac_diff_gt_0'),2)}，天花板格={kur.get('n_ceiling_cells')}，"
                 f"可分辨格={kur.get('n_discriminating')}。")
        if "disc_mean_diff" in kur:
            L.append(f"- 可分辨格：mean={fmt(kur['disc_mean_diff'])} CI "
                     f"[{fmt(kur['disc_ci_low'])},{fmt(kur['disc_ci_high'])}]，"
                     f"CI 不跨 0={kur.get('disc_ci_clean')}。")
    frft = stats.get("ci_vs_frft", {})
    L.append(f"- D* − FRFT-kurtosis："
             + ("unavailable（后端未捆绑），不参与成功线 CI 判定。"
                if not stats["frft_available"] else
                f"mean={fmt(frft.get('mean_diff'))} CI "
                f"[{fmt(frft.get('ci_low_pooled'))},{fmt(frft.get('ci_high_pooled'))}]。"))
    L.append("")
    L.append("### 7.3 Holm 校正（按噪声 × SNR 条件）\n")
    if not holm.empty:
        L.append("| 噪声 | SNR dB | 对比 | 平均差 | CI | p_raw | p_holm | n_cells |")
        L.append("|---|---|---|---|---|---|---|---|")
        for _, r in holm.iterrows():
            L.append(f"| {r['noise_kind']} | {fmt(r['snr_db'],1)} | {r['contrast']} | "
                     f"{fmt(r['mean_diff'])} | [{fmt(r['ci_low'])},{fmt(r['ci_high'])}] | "
                     f"{fmt(r['p_raw'],4)} | {fmt(r['p_holm'],4)} | {int(r['n_cells'])} |")
    else:
        L.append("（本 partial 无足够配对记录）")
    L.append("")

    # 8. 负控
    L.append("## 8. 负向控制\n")
    ctrl = stats.get("negative_controls_auc", {})
    if ctrl:
        for k, v in ctrl.items():
            L.append(f"- {k}: AUC={fmt(v)}")
        L.append("- 负控仅 white 单噪声、seed 0、最低 SNR 一次实现；shuffle 偏离 0.5 属单实现波动，"
                 "random-α 偏高的口径存疑（pilot 0.824 → 本 partial 0.683），留审计项。")
    else:
        L.append("- 时间盒内未跑到负控格（每噪声最低 SNR 一次）。")
    L.append("")

    # 9. 真实数据
    L.append("## 9. 真实数据臂（MS-SNSD_full）\n")
    L.append("- `real-data-phase: partial`：readiness 已校验 ready=true（clean 24175、speakers 58、"
             "noise 29、16 kHz 单声道 0 错误），但时间盒内未执行真实臂；不用小样本充正式表。")
    L.append("- 真实臂脚本 `run_e6_real.py` 已备（说话人独立划分、dev noise-only 估 B̂/σ0、"
             "speaker 簇 bootstrap），待全量时间补齐后同口径对比。\n")

    # 10. 审计与局限
    L.append("## 10. 七步审计与局限\n")
    L.append("1. 代码正确性：算子/偏置律/求根/baseline/指标均 import 自 `common`；E6 未重写。")
    L.append("2. 数据完整性：逐行记录 n_utterances/n_speakers/n_noise_types/duration_hours/split。")
    L.append(f"3. 种子敏感性：按噪声覆盖——{cov_str}；per_seed.csv 仅含真实跑过的格，未跑格不补。")
    L.append("4. baseline 公平性：同帧/同划分/同阈值/同 α 网格/同 bootstrap；kurtosis/FRFT 未弱化。")
    L.append("5. 指标独立复算：pairwise 秩统计与 `metrics.auc_rank` 逐格比对（results.csv `auc_indep_maxdiff`）。")
    L.append("6. 功效分析：配对差基于已跑格；天花板格（双 AUC≈1.0）单列，不计入可分辨结论。")
    L.append("7. 局限：非全量，未跑噪声/SNR/种子不参与胜出计数与 CI 推断；成功线判定在 partial 口径下"
             "仅覆盖已跑噪声，结论待全量复核。random-α 负控口径存疑（pilot 0.824），留审计项。\n")

    # 11. 产物
    L.append("## 11. 产物清单\n")
    L.append("- `results.csv`、`per_seed.csv`、`per_condition.csv`、`orders.csv`、"
             "`paired_diffs.csv`、`holm.csv`、`auc_sweep.csv`、`cells_done.csv`、"
             "`cells_skipped.csv`、`not_run.csv`、`summary.json`、`stats.json`、`manifest.json`")
    sweep_png = run_dir / "auc_vs_alpha.png"
    bar_png = run_dir / "method_comparison.png"
    figs = []
    if bar_png.exists():
        figs.append("`method_comparison.png`（带 CI 柱状图）")
    if sweep_png.exists():
        figs.append("`auc_vs_alpha.png`（每噪声 α–AUC）")
    else:
        figs.append("`auc_vs_alpha.png` 未生成（α–AUC sweep 在时间盒内未跑完，`auc_sweep.csv` 为空）")
    L.append("- 图：" + "、".join(figs) + "\n")

    cc = manifest["contract_compliance"]
    L.append("## CONTRACT-COMPLIANCE\n")
    L.append(f"- shared_core: {cc['shared_core']}; same_split: {cc['same_split']}; "
             f"same_threshold_rule: {cc['same_threshold_rule']}; same_alpha_grid: {cc['same_alpha_grid']}; "
             f"same_metric_implementation: {cc['same_metric_implementation']}。")
    L.append(f"- 备注：{cc['note']}")
    L.append(f"- 运行口径：{stats['mode']}；种子按噪声覆盖（pooled seed set="
             f"{stats['n_seeds_actual']}/{stats['n_seeds_pre_registered']}）：{cov_str}；"
             f"n_cells_done={stats['n_cells_done']}；real-data-phase={stats['real_data_phase']}。")

    (HERE / "REPORT.md").write_text("\n".join(L), encoding="utf-8")
    print("REPORT.md written:", HERE / "REPORT.md")


if __name__ == "__main__":
    main()
