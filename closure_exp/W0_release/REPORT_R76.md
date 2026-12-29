# W0 · R7.6 公开可得性：内容寻址发布件（R7.6 结案材料）

生成时间：2026-12-28（本轮）
产出目录：`D:\SCI_Agent_Workspace\15_Closure_Exp\W0_release\`

## 1. 病灶

审稿人 R7.6 要求实现"通过合适的仓库公开可得、并有持久标识"。前几稿的处理是：
把材料塞进补充材料 + 写一句 "No repository URL is fabricated in the manuscript"，
再改成 "ships with the supplementary material"，并保留"录用后提供仓库 DOI"式的悬置承诺。
问题有两层：
1. 只有承诺、没有可核验标识（没有版本号、没有校验和、没有自检）；
2. 更实质的：上一版 `submission\code_package.zip` **不含 E4 harness**（论文主结果所在的那套 speaker-independent 帧级基准），
   所以"公开实现"与"主结果可复现"之间是断的。

## 2. 本轮交付

`smfteo_release.zip`（内容寻址发布件，随投稿包一并提交）：

| 项 | 值 |
| --- | --- |
| 文件数 | 75 |
| 字节 | 427,938 |
| 发布标识 | `sha256:a1420fd3366290ecdafb85daf545874a69322d189b3e80198649faa6c834678f` |
| 结构 | `src/core` `src/firmware` `scripts/` `experiments/E1..E9` `experiments/common` `closure/` `configs/` `MANIFEST.sha256` `CITATION.cff` `codemeta.json` `verify_release.py` |

相对上一版 code_package.zip 的实质变化：
- 补入 `experiments/E4/run_e4_v2.py` 及 E1/E2/E3/E6/E7/E8/E9 全部驱动脚本（主结果可复现）；
- 补入 `closure/smfteo_shared.py` 与 `closure/calibration.json`：帧协议、部署序 α=0.45、dev-only 阈值标定只有一处定义；
- 全部绝对路径已清除，数据/实验根改为环境变量 `SMFTEO_DATA_ROOT` / `SMFTEO_EXP_ROOT`；
- 增加 `verify_release.py`：**无需语料**即可自检。

## 3. 净室自检（已实测通过）

空目录解包 → 直接运行 `python verify_release.py`：

```
[PASS] frozen vector length == dev null pool  n=510
[PASS] B_hat reproduces  11.856487829 vs 11.856487829
[PASS] sigma0 reproduces  28.859098671 vs 28.859098671
[PASS] tau(1%) reproduces  67.136302839 vs 67.136302839
[PASS] operator reproducible on probe frames  max|diff|=0.00e+00
[PASS] manifest hashes  75 entries, bad=[]
[PASS] Q15 tables present  comma-separated entries≈2960
RESULT: PASS
```

自检逻辑：存档里带 510 段 dev-null 的 ψ₀(0.45) 逐帧值（不是音频，是可再生标定量），
从中重算 B̂、σ̂₀、τ 并与 `calibration.json` 逐位对齐；再用 64 帧原始帧重算算子，
要求与存档 ψ 完全一致；最后校验 `MANIFEST.sha256` 全部 75 条。

## 4. 可粘贴英文（R7.6 回复正文）

> The implementation, the Q15 simulation and every experiment harness (E1--E9 plus the
> closure round) ship with the submission as a content-addressed release: archive
> `sha256:a1420fd3...c834678f`, 75 files, 427{,}938 bytes, accompanied by
> `MANIFEST.sha256`, `CITATION.cff` and `codemeta.json`. The release is self-verifying
> without any corpus: `verify_release.py` re-derives the deployed operating point from the
> archived dev-null score vector ($\hat B = 11.856487829$, $\hat\sigma_0 = 28.859098671$,
> $\tau_{1\%} = 67.136302839$) and re-checks all 75 file hashes. The three third-party
> corpora are not redistributed because their licences forbid it; the archive documents
> their acquisition, and every reported number is produced by a script contained in it.

（不写"录用后提供 DOI"这类悬置承诺；发布标识、字节数、自检输出都是当下可核验的。）

## 5. 复现命令

```
& "D:\新建文件夹 (3)\python.exe" D:\SCI_Agent_Workspace\15_Closure_Exp\W0_release\build_release.py
Expand-Archive smfteo_release.zip -DestinationPath <空目录>
python verify_release.py        # 期望 RESULT: PASS
```
