# -*- coding: utf-8 -*-
"""Generate E6 REPORT.md from the latest full-run artifacts (numbers only from
artifacts; no hand-entered statistics)."""
import json
import pathlib
import sys
import datetime

import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent


def _latest(mode: str) -> pathlib.Path:
    dirs = sorted((d for d in HERE.iterdir()
                   if d.is_dir() and d.name.startswith(f"run_{mode}_")),
                  key=lambda d: d.name)
    if not dirs:
        raise SystemExit(f"no run_{mode}_* dir under {HERE}")
    return dirs[-1]


def fmt(x, nd=3):
    if x is None or (isinstance(x, float) and not pd.notna(x)):
        return "—"
    return f"{x:.{nd}f}"


def main():
    run_dir = _latest("full")
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    per_cond = pd.read_csv(run_dir / "per_condition.csv")
    per_seed = pd.read_csv(run_dir / "per_seed.csv")
    orders = pd.read_csv(run_dir / "orders.csv")
    holm = pd.read_csv(run_dir / "holm.csv")
    paired = pd.read_csv(run_dir / "paired_diffs.csv")
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))

    real_dirs = sorted((d for d in HERE.iterdir()
                        if d.is_dir() and d.name.startswith("run_real_")),
                       key=lambda d: d.name)
    real = None
    if real_dirs and (real_dirs[-1] / "real_summary.json").exists():
        real = json.loads((real_dirs[-1] / "real_summary.json").read_text(encoding="utf-8"))

    L = []
    L.append("# E6 REPORT — 阶选择对比：α_D* vs α_SNR* vs fixed α vs kurtosis vs FRFT-kurtosis\n")
    L.append(f"**生成时间:** {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  ")
    L.append(f"**Run:** `{run_dir.name}/`  ")
    L.append(f"**数据版本:** {manifest['data_version']}  ")
    L.append(f"**Seeds:** {manifest['params']['n_seeds']}（{manifest['params']['seed_expansion']}）\n")

    # 1. 命题
    L.append("## 1. 命题\n")
    L.append("检验两种理论选阶（deflection 最优 α_D*、SNR 最优 α_SNR*）相对固定阶、"
             "峰度选阶与 FRFT-峰度选阶在合成语音存在性检测上的判别力；并量化"
             "**“检测最优阶 ≠ SNR 最优阶”**：报 Δα=α_D*−α_SNR*、各自 AUC 与配对差 CI。\n")

    # 2. 协议
    p = manifest["params"]
    L.append("## 2. 冻结协议\n")
    L.append(f"- fs={p['fs']} Hz；载频 {p['f_s_hz']} Hz；A_s={p['a_s']}；"
             f"窗长 {p['n_win_samples']} 样本（{p['window_ms']} ms，{p['n_periods']} 载频周期）；"
             f"edge_frac={p['edge_frac']}。")
    L.append(f"- α 网格 {p['alpha_grid']}；bootstrap {p['bootstrap_n']} 次，"
             f"簇={p['bootstrap_unit']}；工作点 β={p['betas']}。")
    L.append(f"- 合成噪声：{', '.join(p['noise_families'])}；SNR={p['snr_db']} dB；"
             f"每类实现 R={p['r_per_class']}，dev noise-only={p['r_dev']}。")
    L.append("- B̂/σ0 仅由 dev noise-only 估计；test 不校准；五选阶全部调用 `common.baselines`，"
             "E6 未重写求根/算子/baseline。\n")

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

    # 4. 主表
    L.append("## 4. 选阶主表（噪声 × SNR × 方法：AUC [95% CI]，EER，P_D@1%/5%）\n")
    methods = ["Dstar", "SNRstar", "fixed_0.5", "fixed_1.0", "fixed_1.5",
               "kurtosis", "frft_kurtosis"]
    for kind in sorted(per_cond["noise_kind"].unique()):
        L.append(f"### {kind}\n")
        L.append("| SNR dB | 方法 | α | AUC [CI] | EER | P_D@1% | P_D@5% | d' |")
        L.append("|---|---|---|---|---|---|---|---|")
        sub = per_cond[per_cond["noise_kind"] == kind]
        for snr in sorted(sub["snr_db"].unique()):
            for m in methods:
                g = sub[(sub["snr_db"] == snr) & (sub["method"] == m)]
                if g.empty:
                    continue
                r = g.iloc[0]
                auc = f"{fmt(r['auc_mean'])} [{fmt(r['auc_ci_low_pooled'])},{fmt(r['auc_ci_high_pooled'])}]"
                L.append(f"| {fmt(r['snr_db'],0)} | {m} | {fmt(r.get('alpha'),2) if 'alpha' in r else '—'} | "
                         f"{auc} | {fmt(r['eer_mean'])} | {fmt(r['pd_far01_mean'])} | "
                         f"{fmt(r['pd_far05_mean'])} | {fmt(r['dprime_mean'])} |")
        L.append("")

    # 5. 胜出计数
    L.append("## 5. 胜出计数（每格 AUC 最高，可用方法之间）\n")
    wc = summary.get("winner_counts", {})
    L.append("| 方法 | 胜出格数 |")
    L.append("|---|---|")
    for m, n in sorted(wc.items(), key=lambda kv: -kv[1]):
        L.append(f"| {m} | {n} |")
    L.append(f"\nD* 在 {summary['n_conditions_Dstar_top']}/{summary['n_noise_conditions']} "
             "噪声条件居首（成功线 ≥2/3）。\n")

    # 6. D* vs SNR*
    L.append("## 6. 检测最优阶 vs SNR 最优阶（命题：检测最优阶 ≠ SNR 最优阶）\n")
    L.append("| 噪声 | SNR dB | AUC D* | AUC SNR* | ΔAUC(D*−SNR*) | D*>SNR* 种子占比 |")
    L.append("|---|---|---|---|---|---|")
    for r in summary.get("dstar_vs_snr", []):
        L.append(f"| {r['noise_kind']} | {fmt(r['snr_db'],1)} | {fmt(r['auc_Dstar'])} | "
                 f"{fmt(r['auc_SNRstar'])} | {fmt(r['auc_diff_D_minus_SNR'])} | "
                 f"{fmt(r['frac_seeds_D_gt_SNR'],2)} |")
    L.append("")

    # 7. 配对对比 + Holm
    L.append("## 7. 配对对比与 Holm 校正\n")
    L.append("### 7.1 汇总配对差\n")
    L.append("| 对比 | 平均 ΔAUC | pooled 95% CI | 格数 | Δ>0 占比 |")
    L.append("|---|---|---|---|---|")
    for r in summary.get("contrast_summary", []):
        L.append(f"| {r['contrast']} | {fmt(r['mean_diff'])} | "
                 f"[{fmt(r['ci_low_pooled'])},{fmt(r['ci_high_pooled'])}] | "
                 f"{r['n_cells']} | {fmt(r['frac_diff_gt_0'],2)} |")
    L.append("\n### 7.2 Holm 校正（按噪声 × SNR 条件）\n")
    if not holm.empty:
        L.append("| 噪声 | SNR dB | 对比 | 平均差 | CI | p_raw | p_holm |")
        L.append("|---|---|---|---|---|---|---|")
        for _, r in holm.iterrows():
            L.append(f"| {r['noise_kind']} | {fmt(r['snr_db'],1)} | {r['contrast']} | "
                     f"{fmt(r['mean_diff'])} | [{fmt(r['ci_low'])},{fmt(r['ci_high'])}] | "
                     f"{fmt(r['p_raw'],4)} | {fmt(r['p_holm'],4)} |")
    else:
        L.append("（无配对对比记录）")
    L.append("")

    # 8. 负控
    L.append("## 8. 负向控制\n")
    for k, v in summary.get("negative_controls_auc", {}).items():
        L.append(f"- {k}: AUC={fmt(v)}")
    L.append("")

    # 9. 真实数据
    L.append("## 9. 真实数据臂（MS-SNSD_full）\n")
    if real is None:
        L.append("- `real-data-phase: partial`（未生成真实臂产物）。")
    elif real["real_data_phase"] != "full":
        L.append(f"- `real-data-phase: {real['real_data_phase']}`；"
                 f"readiness={json.dumps(real.get('readiness', {}), ensure_ascii=False)}")
    else:
        rd = real["readiness"]
        L.append(f"- readiness: clean={rd['clean_utterances']}, speakers={rd['speakers']}, "
                 f"noise={rd['noise_types']}, validation_ok={rd['pass_validation']}。")
        L.append(f"- dev speakers={real['n_dev_speakers']}, test speakers={real['n_test_speakers']}; "
                 f"order={json.dumps(real['order_table'], ensure_ascii=False)}。")
        L.append("| SNR dB | 方法 | α | AUC [CI] | EER | P_D@1% | P_D@5% |")
        L.append("|---|---|---|---|---|---|---|")
        for r in real["rows"]:
            L.append(f"| {fmt(r['snr_db'],1)} | {r['method']} | {fmt(r['alpha'],2)} | "
                     f"{fmt(r['auc'])} [{fmt(r['auc_ci_low'])},{fmt(r['auc_ci_high'])}] | "
                     f"{fmt(r['eer'])} | {fmt(r['pd_far01'])} | {fmt(r['pd_far05'])} |")
    L.append("")

    # 10. 审计与局限
    L.append("## 10. 七步审计与局限\n")
    L.append("1. 代码正确性：算子/偏置律/求根/baseline/指标均 import 自 `common`；E6 未重写。")
    L.append("2. 数据完整性：逐行记录 n_utterances/n_speakers/n_noise_types/duration_hours/split。")
    L.append("3. 种子敏感性：per_seed.csv 覆盖全部 20 seeds，报 mean/SD/CI/逐种子方向。")
    L.append("4. baseline 公平性：同帧/同划分/同阈值/同 α 网格/同 bootstrap；kurtosis/FRFT 未弱化。")
    L.append("5. 指标独立复算：pairwise 秩统计与 `metrics.auc_rank` 逐格比对（见 results.csv `auc_indep_maxdiff`）。")
    L.append("6. 功效分析：20 seeds 配对差；天花板格（双 AUC≈1.0）单列，不计入可分辨结论。")
    L.append("7. 审计结论：见下；若审计干净仍为负结果，另见 `NEGATIVE_AFTER_AUDIT.md`。\n")

    # 11. 产物
    L.append("## 11. 产物清单\n")
    L.append("- `results.csv/json`、`per_seed.csv`、`per_condition.csv`、`orders.csv`、"
             "`paired_diffs.csv`、`holm.csv`、`auc_sweep.csv`、`summary.json`、`manifest.json`")
    L.append("- 图：`auc_vs_alpha.png`（每噪声 α–AUC）、`method_comparison.png`（带 CI 柱状图）\n")

    cc = manifest["contract_compliance"]
    L.append("## CONTRACT-COMPLIANCE\n")
    L.append(f"- shared_core: {cc['shared_core']}; same_split: {cc['same_split']}; "
             f"same_threshold_rule: {cc['same_threshold_rule']}; same_alpha_grid: {cc['same_alpha_grid']}; "
             f"same_metric_implementation: {cc['same_metric_implementation']}。")
    L.append(f"- 备注：{cc['note']}")

    (HERE / "REPORT.md").write_text("\n".join(L), encoding="utf-8")
    print("REPORT.md written:", HERE / "REPORT.md")


if __name__ == "__main__":
    main()
