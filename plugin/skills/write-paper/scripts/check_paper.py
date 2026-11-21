#!/usr/bin/env python3
"""Static checks on a LaTeX paper that do not need a LaTeX install.

Usage: python check_paper.py PAPER.tex CITATION_MAP.json [--figures-dir DIR]

Reports, as JSON:
  unknown_cite_keys   \\cite keys that are not in citation_map.json (must be fixed)
  uncited_keys        verified papers never cited (informational)
  missing_figures     \\includegraphics files that do not exist
  unused_figures      figure files in DIR never included
  env_mismatches      \\begin{x} closed by \\end{y}, or left open
  undefined_labels    \\ref / \\cref targets with no \\label
  placeholder_text    template filler left behind ("Abstract here." etc.)
  word_count          rough count of prose words
Exit code 1 when anything that breaks the paper is found.
"""
import argparse
import json
import os
import re
import sys

PLACEHOLDERS = ["Abstract here.", "Introduction here.", "Related work here.", "Methodology here.",
                "Experimental setup, results, and analysis here.", "Conclusion here.", "My Title"]


def strip_comments(tex):
    return re.sub(r"(?<!\\)%.*", "", tex)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("tex")
    ap.add_argument("citation_map")
    ap.add_argument("--figures-dir", default=None)
    a = ap.parse_args()
    raw = open(a.tex, encoding="utf-8").read()
    tex = strip_comments(raw)
    cmap = json.load(open(a.citation_map, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(a.tex))

    cited = []
    for m in re.finditer(r"\\[a-zA-Z]*cite[a-zA-Z]*\*?(?:\[[^\]]*\]){0,2}\{([^}]*)\}", tex):
        cited += [k.strip() for k in m.group(1).split(",") if k.strip()]
    unknown = sorted(set(k for k in cited if k not in cmap))
    uncited = sorted(set(cmap) - set(cited))

    graphics = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}", tex)
    missing = [g for g in graphics if not any(os.path.exists(os.path.join(base, g + ext)) for ext in ("", ".png", ".pdf", ".jpg"))]
    unused = []
    if a.figures_dir and os.path.isdir(a.figures_dir):
        used = {os.path.basename(g) for g in graphics} | {os.path.splitext(os.path.basename(g))[0] for g in graphics}
        unused = [f for f in os.listdir(a.figures_dir) if f.lower().endswith((".png", ".pdf", ".jpg"))
                  and f not in used and os.path.splitext(f)[0] not in used]

    stack, mism = [], []
    for m in re.finditer(r"\\(begin|end)\{([^}]+)\}", tex):
        kind, env = m.groups()
        line = tex.count("\n", 0, m.start()) + 1
        if kind == "begin":
            stack.append((env, line))
        elif not stack:
            mism.append(f"line {line}: \\end{{{env}}} with no matching \\begin")
        else:
            top, l0 = stack.pop()
            if top != env:
                mism.append(f"line {line}: \\end{{{env}}} closes \\begin{{{top}}} from line {l0}")
    mism += [f"line {l}: \\begin{{{e}}} never closed" for e, l in stack]

    labels = set(re.findall(r"\\label\{([^}]*)\}", tex))
    refs = []
    for m in re.finditer(r"\\(?:[cC]ref|ref|autoref|eqref)\{([^}]*)\}", tex):
        refs += [r.strip() for r in m.group(1).split(",")]
    undefined = sorted(set(r for r in refs if r and r not in labels))

    doc = tex.split("\\begin{document}", 1)[-1]
    prose = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?(\{[^}]*\})?", " ", doc)
    words = len(re.findall(r"[A-Za-z]{2,}", prose))
    placeholders = [p for p in PLACEHOLDERS if p in doc or (p == "My Title" and r"\title{My Title}" in tex)]

    result = {"unknown_cite_keys": unknown, "uncited_keys": uncited, "cited_unique": len(set(cited)),
              "library_size": len(cmap), "missing_figures": missing, "unused_figures": unused,
              "env_mismatches": mism, "undefined_labels": undefined, "placeholder_text": placeholders,
              "word_count": words}
    print(json.dumps(result, indent=2))
    return 1 if (unknown or missing or mism or placeholders) else 0


if __name__ == "__main__":
    sys.exit(main())
