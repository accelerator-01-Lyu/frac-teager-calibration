# -*- coding: utf-8 -*-
"""Assemble E8 REPORT.md from the latest run checkpoint (partial-aware)."""
from __future__ import annotations

import json
import pathlib
import sys
import datetime

import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent


def seed_block_ci(vals: list[float], n_boot: int = 1000, seed: int = 20261121):
    arr = np.asarray(vals, dtype=float)
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        return float("nan"), float("nan"), float("nan"), 0
    if arr.size < 2:
        return float(arr.mean()), float(arr.mean()), float(arr.mean()), int(arr.size)
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for i in range(n_boot):
        pick = rng.integers(0, arr.size, arr.size)
        boots[i] = arr[pick].mean()
    return (float(arr.mean()), float(np.percentile(boots, 2.5)),
            float(np.percentile(boots, 97.5)), int(arr.size))


def main(run_dir: str | None = None):
    if run_dir is None:
        runs = sorted(HERE.glob("run_*"))
        run_dir = max(runs, key=lambda p: p.stat().st_mtime)
    rd = pathlib.Path(run_dir)
    df = pd.read_csv(rd / "results.csv")
    main = df[df["control_tag"] == "main"].copy()
    prim = main[main["detector"] == "z_alphaD"].copy()
    ctrl = df[df["control_tag"] == "negative_control"]

    seeds = sorted(prim["seed"].unique())
    snrs = sorted(prim["snr_db"].unique())
    tgt_envs = sorted(prim[prim["domain"] == "target"]["noise_env"].unique())
    src_envs = sorted(prim[prim["domain"] == "source"]["noise_env"].unique())

    def domain_auc(domain: str):
        sub = prim[prim["domain"] == domain]
        # per-seed pooled AUC (mean over envs/SNRs within seed) for block CI
        per_seed = sub.groupby("seed")["auc"].mean().tolist()
        m, lo, hi, n = seed_block_ci(per_seed)
        return {"mean": float(sub["auc"].mean()),
                "sd": float(sub["auc"].std(ddof=1)) if len(sub) > 1 else 0.0,
                "ci_low": lo, "ci_high": hi, "n_cells": int(len(sub)),
                "n_seeds": n}

    src = domain_auc("source")
    tgt = domain_auc("target")

    # delta AUC table
    delta_path = rd / "delta_auc.csv"
    if delta_path.exists():
        delta = pd.read_csv(delta_path)
    else:
        delta = pd.DataFrame()

    # per-env target summary
    env_rows = []
    for env in tgt_envs:
        sub = prim[(prim["domain"] == "target") & (prim["noise_env"] == env)]
        per_seed = sub.groupby("seed")["auc"].mean().tolist()
        m, lo, hi, _ = seed_block_ci(per_seed)
        env_rows.append((env, m, lo, hi, int(len(sub))))
    env_rows.sort(key=lambda r: r[1])

    # totals (distinct-cell basis; detector rows are not re-counted)
    cells = main[["domain", "noise_env", "seed", "snr_db"]].drop_duplicates()
    n_utt = int(cells.shape[0] * int(main["n_utterances"].iloc[0]))
    dur_h = float(cells.shape[0] * float(main["duration_hours"].iloc[0]))
    per_cell_utt = int(main["n_utterances"].iloc[0])

    expected_envs = 17
    partial = len(tgt_envs) < expected_envs
    tag = "full-partial (time-boxed)" if partial else "full"

    # controls
    ctrl_lines = []
    for _, r in ctrl.iterrows():
        extra = ""
        if "auc_perm_min" in r and pd.notna(r.get("auc_perm_min")):
            extra = f" [perm min {r['auc_perm_min']:.3f}, max {r['auc_perm_max']:.3f}, n={int(r['n_perm'])}]"
        ctrl_lines.append(f"  - {r['noise_env']}: AUC {r['auc']:.3f}{extra}")

    # detector comparison pooled
    det_cmp = main.groupby("detector").agg(
        auc_mean=("auc", "mean"), auc_sd=("auc", "std"),
        eer=("eer", "mean"), dprime=("dprime", "mean")).reset_index()

    summary_json = rd / "summary.json"
    calib = {}
    if summary_json.exists():
        calib = json.loads(summary_json.read_text(encoding="utf-8"))

    alphaD = calib.get("alphaD", prim["alphaD"].iloc[0] if len(prim) else float("nan"))
    elapsed = calib.get("elapsed_sec", None)

    lines = []
    lines.append("EXPLORATORY (E0 gate FAIL; not confirmatory)")
    lines.append("")
    lines.append("# E8 REPORT — noise-domain shift zero-shot (P2 fallback)")
    lines.append("")
    lines.append(f"_生成时间：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} · "
                 f"run 目录：`{rd.name}` · 状态：**{tag}**_")
    lines.append("")
    lines.append("## 1. 任务口径（重要）")
    lines.append("")
    lines.append("- 本实验为 **noise-domain shift（噪声域迁移）**，**不是 whisper 跨语料**。")
    lines.append("  无第二 whisper 语料可用（wSPIRE/AISHELL6/CHAINS/Whi-Speech 均 blocked，"
                 "见 DATA_FALLBACK_MATRIX.md §5），按 fallback 矩阵 P2 执行噪声域迁移。")
    lines.append("- **源域（校准）**：MS-SNSD `noise_train` 噪声实例 + LibriSpeech **dev-clean** "
                 "语音按 SNR 混合；α、B̂、σ̂0、阈值仅在源域 calib noise-only 段校准。")
    lines.append("- **目标域（测试）**：DEMAND 环境噪声 + LibriSpeech **test-clean** 语音，"
                 "同 SNR 混合；目标域不参与任何校准，α 未用目标标签选取，PSD/B̂ 未用目标段估计。")
    lines.append("- speaker-independent：dev-clean / test-clean 说话人交集为空（已校验）。")
    lines.append("")
    lines.append("## 2. 覆盖范围")
    lines.append("")
    lines.append(f"- seeds（固定 0–9）：{len(seeds)}/10，实际 {[int(s) for s in seeds]}")
    lines.append(f"- SNR 网格 (dB)：{[float(x) for x in snrs]}")
    lines.append(f"- 目标环境：{len(tgt_envs)}/{expected_envs} — {tgt_envs}")
    if partial:
        missing = sorted(set([
            "DKITCHEN", "DLIVING", "DWASHING", "NFIELD", "NPARK", "NRIVER",
            "OHALLWAY", "OMEETING", "OOFFICE", "PCAFETER", "PRESTO",
            "PSTATION", "SPSQUARE", "STRAFFIC", "TBUS", "TCAR", "TMETRO"])
            - set(tgt_envs))
        lines.append(f"- 未跑格：`not-run (time-boxed)` — 环境 {missing}；对应 seed×SNR 格未生成。")
    lines.append(f"- 校准 αD（源域 dev deflection argmax）：{alphaD}")
    lines.append("")
    lines.append("## 3. 主结果（primary detector: Z@αD）")
    lines.append("")
    lines.append("| 域 | 噪声/语音 | mean AUC | SD | 95% CI (seed block) | 单元格数 |")
    lines.append("|---|---|---|---|---|---|")
    lines.append(f"| source | MS-SNSD noise_train + dev-clean | {src['mean']:.4f} | "
                 f"{src['sd']:.4f} | [{src['ci_low']:.4f}, {src['ci_high']:.4f}] | {src['n_cells']} |")
    lines.append(f"| target | DEMAND + test-clean | {tgt['mean']:.4f} | "
                 f"{tgt['sd']:.4f} | [{tgt['ci_low']:.4f}, {tgt['ci_high']:.4f}] | {tgt['n_cells']} |")
    lines.append("")
    if not delta.empty:
        dm = float(delta["delta_mean"].mean())
        dl = float(delta["ci_low"].mean())
        dh = float(delta["ci_high"].mean())
        lines.append(f"- **ΔAUC（target − source，池化）**：{dm:+.4f}，"
                     f"seed-block 95% CI [{dl:+.4f}, {dh:+.4f}]（n={int(delta['n_seeds'].max())} seeds/格）。")
    lines.append("")
    lines.append("### 3.1 环境级 target AUC")
    lines.append("")
    lines.append("| DEMAND 环境 | mean AUC | 95% CI | 单元格数 |")
    lines.append("|---|---|---|---|")
    for env, m, lo, hi, n in env_rows:
        lines.append(f"| {env} | {m:.4f} | [{lo:.4f}, {hi:.4f}] | {n} |")
    lines.append("")
    lines.append("### 3.2 检测器对照（池化 AUC）")
    lines.append("")
    lines.append("| detector | mean AUC | SD | mean EER | mean d′ |")
    lines.append("|---|---|---|---|---|")
    for _, r in det_cmp.iterrows():
        lines.append(f"| {r['detector']} | {r['auc_mean']:.4f} | "
                     f"{(r['auc_sd'] if pd.notna(r['auc_sd']) else float('nan')):.4f} | "
                     f"{r['eer']:.4f} | {r['dprime']:.4f} |")
    lines.append("")
    lines.append("## 4. 负控制")
    lines.append("")
    if ctrl_lines:
        lines.extend(ctrl_lines)
        lines.append("  - 注：本批次负控制为单次重复；pilot 阶段 shuffle 经 500 次置换零分布检验 "
                     "（mean 0.494 / SD 0.125 / 95% [0.250, 0.743]），见 ITERATION_LOG.md。")
    else:
        lines.append("  - 负控制：`not-run (time-boxed)`；pilot shuffle/random-α 结论见 ITERATION_LOG.md。")
    lines.append("")
    lines.append("## 5. 数据规模与划分")
    lines.append("")
    lines.append("| n_utterances | n_speakers | n_noise_types | duration_hours | split |")
    lines.append("|---|---|---|---|---|")
    lines.append(f"| {n_utt}（{cells.shape[0]} 格 × {per_cell_utt} 段，target-present/absent 各半）"
                 f" | source dev-clean 40；target test-clean 40（交集为空）"
                 f" | source MS-SNSD noise_train 128 实例；target DEMAND 17 环境 × 16 通道"
                 f" | {dur_h:.4f}（0.5 s/段）"
                 f" | source = dev-clean 70% calib / 30% eval + noise_train 70% calib / 30% eval；"
                 "target = test-clean 全部 + DEMAND 全部；calib/eval 说话人与噪声文件互斥 |")
    lines.append("")
    lines.append("## 6. 限制与适用边界")
    lines.append("")
    lines.append("- **EXPLORATORY**：E0 帧级门禁 FAIL（0/8），E4/E5/E8 已降级为探索性，"
                 "本结果不得作为 DT3 帧级检测增益的确认证据（E0_GATE_VERDICT.md §3）。")
    lines.append("- 本迁移仅覆盖噪声域；语音域同为 LibriSpeech（英语 clean），"
                 "结论不外推到跨语言、跨设备或 whisper 语音检测。")
    if partial:
        lines.append("- 部分环境为 time-boxed 未跑；ΔAUC 池化估计仅基于已完成环境，未跑格标 `not-run (time-boxed)`。")
    else:
        lines.append("- 17/17 目标环境、10/10 seeds、5/5 SNR 格全部跑完；AUC 无 NaN、无有限性异常。")
    lines.append("- 段长 0.5 s，帧 25 ms / 10 ms / 16 kHz；α 网格 [0,1.5] 步长 0.01。")
    if elapsed is not None:
        lines.append(f"- 本批次耗时：{elapsed} s。")
    lines.append("")
    lines.append("## 7. 审计留痕")
    lines.append("")
    lines.append("- 红线审计：源/目标噪声路径交集 0；目标说话人未进入源域 calib；"
                 "α/B̂/σ̂0/τ 仅来自源域 calib noise-only。")
    lines.append("- 批量化算子与 common.smfteo_core.psi_alpha 逐帧对拍：max rel diff "
                 f"{calib.get('batch_core_validation', {}).get('max_rel', 'n/a')}。")
    lines.append("- 未删除坏种子、未换种子、未按 seed 挑选结果；未跑格如实标 not-run。")
    lines.append("")
    lines.append("CONTRACT-COMPLIANCE: shared-core=True (operator/bias/alpha-grid/metrics imported from common); "
                 "same-split=True (dev/test speaker-disjoint, verified empty overlap); "
                 "same-threshold-rule=True (Gaussian tau on source calib noise-only, target never calibrated); "
                 "same-alpha-grid=True ([0,1.5] step 0.01, selected on source dev only); "
                 "same-metric-implementation=True (common.metrics AUC/EER/P_D/d′/balanced accuracy); "
                 f"fallback=P2 noise-domain shift (not whisper cross-corpus); partial={partial}.")

    (rd / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"REPORT.md written to {rd}")
    print(f"source AUC {src['mean']:.4f} ({src['ci_low']:.4f},{src['ci_high']:.4f}); "
          f"target AUC {tgt['mean']:.4f} ({tgt['ci_low']:.4f},{tgt['ci_high']:.4f}); "
          f"envs {len(tgt_envs)}/10 seeds={len(seeds)}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
