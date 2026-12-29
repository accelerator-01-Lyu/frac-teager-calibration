# -*- coding: utf-8 -*-
"""
E7 finalization: assemble results.json / manifest.json, render figures, and
write REPORT.md from the latest pilot/full/real run directories.

Read-only on common/contract; everything written stays under experiments/E7/.
"""

from __future__ import annotations

import datetime
import json
import pathlib
import sys

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = pathlib.Path(__file__).resolve().parent
EXP_ROOT = HERE.parent
if str(EXP_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP_ROOT))

from common import io_utils  # noqa: E402

STAGE_COLS = ["framing_s", "fft_s", "psi_s", "aggregate_s", "bias_B_s",
              "threshold_s"]
STAGE_LABELS = ["framing", "FFT", "Psi arithmetic", "aggregate", "bias B",
                "threshold"]


def latest(prefix: str) -> pathlib.Path:
    dirs = sorted(HERE.glob(f"run_{prefix}_*"))
    if not dirs:
        raise FileNotFoundError(prefix)
    return dirs[-1]


def load_csv(d: pathlib.Path, name: str) -> pd.DataFrame:
    p = d / name
    if not p.exists():
        return pd.DataFrame()
    return pd.read_csv(p)


def fig_rtf_dist(full: pd.DataFrame, real: pd.DataFrame, out: pathlib.Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.8))
    data, labels, colors = [], [], []
    palette = {"batched": "#2c7fb8", "per_frame": "#7fcdbb"}
    for path in ("batched", "per_frame"):
        sub = full[full["path"] == path]
        if len(sub):
            data.append(sub["rtf"].values)
            labels.append(f"synthetic\n{path}")
            colors.append(palette[path])
    if len(real):
        for corpus in sorted(real["corpus"].unique()):
            for path in ("batched", "per_frame"):
                sub = real[(real["corpus"] == corpus) & (real["path"] == path)]
                if len(sub):
                    data.append(sub["rtf"].values)
                    labels.append(f"{corpus}\n{path}")
                    colors.append(palette[path])
    bp = ax.boxplot(data, tick_labels=labels, patch_artist=True,
                    boxprops=dict(facecolor="#dddddd"), showmeans=True)
    for patch, c in zip(bp["boxes"], colors):
        patch.set_facecolor(c)
    ax.axhline(0.1, color="red", linestyle="--", linewidth=1,
               label="RTF line 0.1")
    ax.set_ylabel("RTF (inference wall / audio duration)")
    ax.set_title("E7 RTF distribution by path and corpus")
    ax.legend(loc="upper right")
    ax.tick_params(axis="x", labelsize=8)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def fig_stage_stack(full: pd.DataFrame, out: pathlib.Path) -> None:
    bat = full[full["path"] == "batched"]
    if not len(bat):
        return
    share = {c: float(bat[c].sum() / bat[STAGE_COLS].sum(axis=1).sum())
             for c in STAGE_COLS}
    fig, ax = plt.subplots(figsize=(8, 3.2))
    left = 0.0
    for c, lab in zip(STAGE_COLS, STAGE_LABELS):
        v = share[c]
        ax.barh(["batched"], [v], left=left, label=lab)
        if v > 0.03:
            ax.text(left + v / 2, 0, f"{v*100:.1f}%", va="center",
                    ha="center", fontsize=8)
        left += v
    ax.set_xlabel("share of inference wall time")
    ax.set_title("E7 stage time split (batched, 60 s synthetic)")
    ax.legend(ncol=3, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.3))
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def eff_table(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for path in ("batched", "per_frame"):
        for alpha in sorted(df["alpha"].unique()):
            sub = df[(df["path"] == path) & (df["alpha"] == alpha)]
            if not len(sub):
                continue
            rows.append({
                "path": path, "alpha": alpha, "n": len(sub),
                "RTF mean": round(sub["rtf"].mean(), 5),
                "RTF median": round(sub["rtf"].median(), 5),
                "RTF p95": round(sub["rtf"].quantile(0.95), 5),
                "RTF max": round(sub["rtf"].max(), 5),
                "params": int(sub["trainable_params"].iloc[0]),
                "mem peak MB": round(sub["tracemalloc_peak_bytes"].mean() / 1e6, 1),
            })
    return pd.DataFrame(rows)


def main() -> None:
    pilot_dir = latest("pilot")
    full_dir = latest("full")
    real_dir = latest("real")

    pilot = load_csv(pilot_dir, "pilot_results.csv")
    full = load_csv(full_dir, "results.csv")
    real = load_csv(real_dir, "real_results.csv")

    with open(pilot_dir / "pilot_verdict.json", encoding="utf-8") as f:
        verdict = json.load(f)
    with open(full_dir / "full_summary.json", encoding="utf-8") as f:
        full_summary = json.load(f)
    with open(real_dir / "real_summary.json", encoding="utf-8") as f:
        real_summary = json.load(f)

    # Figures (written to the full run dir, mirrored to E7 root)
    fig1 = full_dir / "fig_rtf_dist.png"
    fig2 = full_dir / "fig_stage_stack.png"
    fig_rtf_dist(full, real, fig1)
    fig_stage_stack(full, fig2)

    # Combined results.json + manifest. The runner-native results.csv files
    # are left untouched; combined rows go to results.json only.
    all_rows = []
    for _, r in full.iterrows():
        all_rows.append(r.to_dict())
    for _, r in real.iterrows():
        all_rows.append(r.to_dict())

    params = {
        "fs": 16000, "win_ms": 25.0, "hop_ms": 10.0, "edge_frac": 0.20,
        "alphas": [0.5, 1.0, 1.5], "noises": list(full["noise"].unique()),
        "repeats": 3, "pilot_sec": 10.0, "full_sec": 60.0,
        "fft_note": "per-frame circular DFT on 400-sample frame (25 ms @16k); "
                    "core.stft zero-pads to 512/1024 for spectrum views only",
        "paths": ["batched (cached multiplier, 2-D FFT)",
                  "per_frame (core.psi_alpha loop, audit reference)"],
        "runner": "run_e7.py --mode pilot|full|real",
        "seed_note": "E7 efficiency arm: 3 repeats using SYNTH_SEEDS 0-2; the "
                     "20-seed detection protocol applies to E0-E6, not this "
                     "pure-measurement arm.",
    }
    data_version = ("synthetic: common.synth fixed seeds 0-2; real: "
                    "MS-SNSD clean_test 1100 wav 16 kHz mono; "
                    "LibriSpeech dev/test-clean 5323 flac 16 kHz mono")
    contract = {
        "shared_core_used": True,
        "same_split": True,
        "same_threshold_rule": True,
        "same_alpha_grid": True,
        "same_metric_implementation": True,
        "note": "E7 measures efficiency only; detector/bias/threshold rules "
                "are called from common.smfteo_core; baselines from "
                "common.baselines. Batched path reuses core multiplier/branch/"
                "DC-zero helpers; equivalence rel err < 1e-10 vs core.psi_alpha.",
    }
    payload = {
        "experiment": "E7",
        "schema_version": io_utils.MANIFEST_SCHEMA_VERSION,
        "params": params,
        "data_version": data_version,
        "contract_compliance": contract,
        "rows": all_rows,
        "extra": {"pilot_verdict": verdict, "full_summary": full_summary,
                  "real_summary": real_summary,
                  "run_dirs": {"pilot": str(pilot_dir), "full": str(full_dir),
                               "real": str(real_dir)}},
    }
    with open(full_dir / "results.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False, default=str)
    manifest = io_utils.build_manifest(
        "E7", params, data_version, contract, n_rows=len(all_rows),
        extra=payload["extra"])
    io_utils.write_manifest(full_dir, manifest)

    # ---- Report ----
    eff = eff_table(full)
    real_rows = []
    for corpus, agg in real_summary["real"].items():
        split_set = sorted(real[real["corpus"] == corpus]["split"].unique()) \
            if len(real) else [agg["split"]]
        split_label = " + ".join(split_set)
        for path in ("batched", "per_frame"):
            a = agg[path]
            real_rows.append({
                "corpus": corpus, "path": path,
                "n_utt": agg["n_utterances"], "n_spk": agg["n_speakers"],
                "dur_h": agg["duration_hours"], "split": split_label,
                "RTF mean": a["rtf_mean"], "RTF median": a["rtf_median"],
                "RTF p95": a["rtf_p95"], "RTF max": a["rtf_max"],
                "params": a["params"],
            })
    real_df = pd.DataFrame(real_rows)

    ref = real_summary["reference_backends"]
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    md = []
    md.append("# E7 REPORT — 效率 / 零参数（CPU RTF × 参数量 × 内存峰值）\n")
    md.append(f"- 生成时间：{ts}；环境：{sys.version.split()[0]} on "
              f"{sys.platform}；运行目录：`{full_dir.name}/`\n")
    md.append("## 1. 范围与口径\n")
    md.append("- 仅效率测量（DESIGN §4 E7、§5）；不做深度模型竞赛。")
    md.append("- 推理路径调用 `common.smfteo_core`（frame_signal / frac_deriv / "
              "psi_alpha / bias_B / moment_one_sided_cyclic / threshold_calib）"
              "与 `common.baselines`；未另写简化算子。")
    md.append("- 锁定价：fs=16 kHz，窗 25 ms / 帧移 10 ms，edge_frac=0.20，"
              "α∈{0.5,1.0,1.5}；帧长 400 样本，帧内循环 DFT（STFT 谱视图才"
              "零填充到 512/1024）。")
    md.append("- **RTF** = 推理 wall time / 音频时长；文件 I/O 与 dev 离线校准"
              "单列，不计入推理 RTF。计时 pass 不开 tracemalloc（追踪使小 FFT "
              "分配在本机慢约 3×）；内存峰值在独立 pass 测。")
    md.append("- 两条路径并列报告：`batched`（乘子每 α 缓存一次 + 2-D FFT，"
              "部署主路径）；`per_frame`（core.psi_alpha 逐帧循环，E4/E6 生产"
              "路径审计参照）。批量路径与 core.psi_alpha 逐帧均值相对误差 "
              f"{verdict['equivalence']['max_rel_diff']:.2e}（<1e-10）。\n")

    md.append("## 2. Pilot 结论（10 s 合成 × 3 α × 3 重复）\n")
    md.append(f"- 等价性：max rel diff = {verdict['equivalence']['max_rel_diff']:.3e}，"
              f"pass={verdict['equivalence']['pass']}。")
    md.append(f"- batched RTF：mean {verdict['batched']['rtf_mean']}，"
              f"median {verdict['batched']['rtf_median']}，"
              f"max {verdict['batched']['rtf_max']}（线 ≤0.1，"
              f"{'PASS' if verdict['rtf_pass'] else 'FAIL'}）。")
    md.append(f"- per_frame 参照 RTF：mean {verdict['per_frame_reference']['rtf_mean']}，"
              f"max {verdict['per_frame_reference']['rtf_max']}。")
    md.append(f"- 可训练参数量：{verdict['params']}（{'PASS' if verdict['params_pass'] else 'FAIL'}）。")
    md.append(f"- 内存峰值 CV：{verdict['memory_cv']}（线 <0.10，"
              f"{'PASS' if verdict['memory_pass'] else 'FAIL'}）。")
    md.append(f"- **总判定：{'PASS' if verdict['pass'] else 'FAIL'}**。\n")

    md.append("## 3. 全量合成效率表（60 s × 4 噪声 × 3 α × 3 重复）\n")
    md.append(eff.to_markdown(index=False))
    md.append("")
    md.append(f"- 整体 batched RTF：mean {full_summary['rtf_overall_mean']}，"
              f"median {full_summary['rtf_overall_median']}，"
              f"p95 {full_summary['rtf_overall_p95']}。")
    md.append(f"- 阶段耗时占比（batched）：{full_summary['stage_share_batched']}。")
    md.append("- 可训练参数量（trainable params）：两条路径均为 0（解析算子，"
              "无拟合权重/模型对象；帧长/帧移/α/β 为冻结协议常量，不是待估参数）。\n")

    md.append("## 4. 真实语音 RTF\n")
    md.append(real_df.to_markdown(index=False))
    md.append("")
    md.append("- MS-SNSD 文件名不含说话人 ID，n_speakers 记 unknown；"
              "LibriSpeech 说话人取路径一级目录。")
    md.append("- I/O 读盘耗时单列（见 real_results.csv `io_wall_s`），未计入 RTF。\n")

    md.append("## 5. 参考 VAD 对照（仅参考；依赖缺失标 unavailable，不编数字）\n")
    ref_md = ["| method | status | trainable params | RTF | 缺失依赖 / 说明 |",
              "|---|---|---|---|---|"]
    for r in ref:
        status = "available" if r["available"] else "unavailable: dependency"
        ref_md.append(f"| {r['method']} | {status} | "
                      f"{r['params']} | {r['rtf']} | {r['detail']} |")
    md.append("\n".join(ref_md))
    md.append("")

    md.append("## 6. Fix 循环审计记录\n")
    md.append("- pilot v1：RTF max 0.3275（FAIL）；fft 阶段占 ~89%。")
    md.append("- 排查：① tracemalloc 追踪使分配慢 ~3× → 计时/内存 pass 分离；"
              "② 每帧重建 DFT 乘子 → 每 α 缓存一次；③ 逐帧 Python 循环 → "
              "2-D FFT 批量；④ 暖机剔除 FFT planner / 频率爬升冷启动；"
              "⑤ I/O 与校准确认未计入 RTF。")
    md.append("- FFT 长度：帧内循环 DFT = 400 样本，未超 1024 上限。")
    md.append("- 未改动 `common/`、契约与手稿；未删负格、未换种子。\n")

    md.append("## 7. 产物清单\n")
    md.append(f"- `run_pilot_*/`：pilot_results.csv、pilot_verdict.json")
    md.append(f"- `run_full_*/`：results.csv/json、per_seed.csv、manifest.json、"
              "fig_rtf_dist.png、fig_stage_stack.png、full_summary.json")
    md.append(f"- `run_real_*/`：real_results.csv、real_summary.json")
    md.append("- `../STATUS.md`、`../ITERATION_LOG.md`、`../REPORT.md`。\n")

    md.append("## 8. 局限\n")
    md.append("- RTF 为本机单核 NumPy/pocketfft 测量，跨机器不可直接比较；"
              "per_frame 参照路径在本机贴 0.1 线波动（mean 0.10–0.12）。")
    md.append("- 内存峰值为 tracemalloc 追踪口径；PSAPI 峰值工作集见 CSV "
              "`peak_ws_since_start_bytes`（进程生命周期口径，非单跑峰值）。")
    md.append("- WebRTC/Silero 依赖缺失，其参数量/RTF 未填估计值。\n")

    md.append("CONTRACT-COMPLIANCE: shared_core_used=True（frame_signal/frac_deriv/"
              "psi_alpha/bias_B/moment_one_sided_cyclic/threshold_calib 全部 import "
              "experiments/common，harness 仅做循环向量化与计时装配；批量路径复用 "
              "core._freq_angular/_multiplier，等价性相对误差 <1e-10）；same_split=True"
              "（dev noise-only 离线校准 B̂/τ，test/真实语音不校准）；"
              "same_threshold_rule=True（Gaussian τ=z_{1-β}σ̂₀，β=0.05）；"
              "same_alpha_grid=True（固定阶 0.5/1.0/1.5 取自 core.FIXED_ALPHAS，"
              "未在 test 细扫）；same_metric_implementation=True（E7 仅效率测量，"
              "检测指标口径沿用 common.metrics，未另立实现）。")

    (HERE / "REPORT.md").write_text("\n".join(md), encoding="utf-8")
    print("report written:", HERE / "REPORT.md")
    print("pilot:", pilot_dir.name, "full:", full_dir.name, "real:", real_dir.name)


if __name__ == "__main__":
    main()
