# -*- coding: utf-8 -*-
"""W5 manuscript audit: scan live TeX for subjective-quality/naturalness/intelligibility
wording. Produces audit_claims.csv with file:line, original sentence, class, disposition.
"""
from __future__ import annotations

import csv
import pathlib
import re

ROOT = pathlib.Path(r"D:\SCI_Agent_Workspace\13_SMFTEO_Manuscript")
LIVE = [
    *sorted((ROOT / "sections").glob("*.tex")),
    ROOT / "frontmatter.tex",
    ROOT / "appendix" / "appA_proofs.tex",
    ROOT / "SM" / "sm_rev4.tex",
    ROOT / "SM" / "sm_sa_proofs.tex",
    ROOT / "SM" / "sm_sb_figures.tex",
    ROOT / "SM" / "sm_sc_protocol.tex",
    ROOT / "SM" / "sm_sd_tables.tex",
    ROOT / "SM" / "sm_se_resources.tex",
    ROOT / "SM" / "sm_sf_repro.tex",
    ROOT / "submission" / "response_letter.tex",
]

KW = re.compile(
    r"quality|naturalness|pleasant|perceptual|listening|listener|\bMOS\b|"
    r"intelligib|subjective|auditory|clearness|clarity", re.I)

# words that make a match a neutral technical false positive (checked first)
NEUTRAL_PATTERNS = [
    re.compile(r"inequality", re.I),
    re.compile(r"\bmost\b", re.I),
    re.compile(r"\bat most\b", re.I),
    re.compile(r"auditory\s+(front[- ]?end|Teager|model|cortical)", re.I),
]

# Strong subjective-quality lexicon: a hit on these inside a sentence about the
# proposed system/output is treated as a claim-level mention.
STRONG = re.compile(r"naturalness|pleasant|\bMOS\b|intelligib|subjective|listening|listener", re.I)


def classify(sentence: str, kw: str) -> str:
    for pat in NEUTRAL_PATTERNS:
        if pat.search(sentence):
            return "neutral"
    if STRONG.search(sentence):
        # denial/decline wording -> keep, backed by experiment
        if re.search(r"no|not|denies|rather than|does not|makes no", sentence, re.I):
            return "denial_of_claim"
        return "subjective_claim"
    if re.search(r"quality", sentence, re.I):
        if re.search(r"no|not|rather than|makes no|rather", sentence, re.I):
            return "denial_of_claim"
        return "quality_mention"
    return "neutral"


def main():
    rows = []
    for f in LIVE:
        if not f.exists():
            continue
        lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        # sentence-level: split the line on sentence punctuation, keep token-bearing
        for i, line in enumerate(lines, start=1):
            if not KW.search(line):
                continue
            parts = re.split(r"(?<=[.!?])\s+", line)
            for sent in parts:
                m = KW.search(sent)
                if not m:
                    continue
                cls = classify(sent, m.group(0))
                rel = f.relative_to(ROOT)
                disposition = {
                    "subjective_claim": "FLAG: subjective property asserted about the proposed system/output; remove or replace with the W5 objective degradation result.",
                    "denial_of_claim": "Keep: the manuscript declines subjective claims; W5 supplies the degradation-spectrum evidence behind this boundary.",
                    "quality_mention": "Review: mentions speech quality in a scope/comparison context; confirm it does not assert a quality level of the proposed output.",
                    "neutral": "No action: technical usage (inequality, most, auditory front-end citation).",
                }[cls]
                rows.append({
                    "file": str(rel), "line": i, "keyword": m.group(0),
                    "class": cls, "sentence": " ".join(sent.split()),
                    "disposition": disposition,
                })
    with open(ROOT.parent / "15_Closure_Exp" / "W5_quality" / "audit_claims.csv",
              "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "line", "keyword", "class", "sentence", "disposition"])
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['file']}:{r['line']} [{r['class']}] {r['keyword']}")
    print(f"[audit] {len(rows)} matches -> audit_claims.csv")


if __name__ == "__main__":
    main()
