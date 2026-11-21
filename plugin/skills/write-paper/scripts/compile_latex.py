#!/usr/bin/env python3
"""Compile a LaTeX paper to PDF and summarise what went wrong.

Usage: python compile_latex.py WORK_DIR TEX_NAME [--out PDF_PATH]

Tries, in order: latexmk, pdflatex + bibtex (x3 passes), tectonic.
Prints a JSON summary: engine, ok, pdf, pages, errors (with line numbers),
undefined citations/references and overfull boxes. Exit code 0 when a PDF
was produced, 1 when compilation failed, 2 when no LaTeX engine is installed.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys


def run(cmd, cwd, timeout=180):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        return -1, f"TIMEOUT after {timeout}s: {' '.join(cmd)}"


def parse_log(text):
    errors, lines = [], text.splitlines()
    for i, ln in enumerate(lines):
        if ln.startswith("! "):
            ctx = " ".join(l.strip() for l in lines[i + 1:i + 4] if l.strip())
            m = re.search(r"l\.(\d+)", ctx)
            errors.append({"message": ln[2:].strip(), "line": int(m.group(1)) if m else None, "context": ctx[:300]})
    undef_cites = sorted(set(re.findall(r"Citation [`']([^']+)' .*undefined", text)))
    undef_refs = sorted(set(re.findall(r"Reference [`']([^']+)' .*undefined", text)))
    overfull = len(re.findall(r"Overfull \\hbox \(([\d.]+)pt too wide\)", text))
    m = re.search(r"Output written on .*?\((\d+) pages?", text)
    return errors[:25], undef_cites, undef_refs, overfull, int(m.group(1)) if m else None


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("work_dir")
    ap.add_argument("tex_name", help="file name without .tex")
    ap.add_argument("--out", default=None, help="copy the PDF here when it compiles")
    a = ap.parse_args()
    wd, name = os.path.abspath(a.work_dir), a.tex_name.removesuffix(".tex")
    pdf = os.path.join(wd, name + ".pdf")
    if os.path.exists(pdf):
        os.remove(pdf)

    engine, out = None, ""
    if shutil.which("latexmk") and shutil.which("pdflatex"):
        engine = "latexmk"
        _, out = run(["latexmk", "-pdf", "-interaction=nonstopmode", "-f", name + ".tex"], wd, 300)
    elif shutil.which("pdflatex"):
        engine = "pdflatex"
        for cmd in (["pdflatex", "-interaction=nonstopmode", name + ".tex"], ["bibtex", name],
                    ["pdflatex", "-interaction=nonstopmode", name + ".tex"],
                    ["pdflatex", "-interaction=nonstopmode", name + ".tex"]):
            if cmd[0] == "bibtex" and not shutil.which("bibtex"):
                continue
            _, o = run(cmd, wd)
            out += o
    elif shutil.which("tectonic"):
        engine = "tectonic"
        _, out = run(["tectonic", "-X", "compile", name + ".tex"], wd, 600)
    else:
        print(json.dumps({"engine": None, "ok": False, "reason":
                          "No LaTeX engine found (latexmk, pdflatex or tectonic). Install MiKTeX "
                          "(https://miktex.org) or TeX Live, or tectonic (https://tectonic-typesetting.github.io)."}, indent=2))
        return 2

    log_path = os.path.join(wd, name + ".log")
    log = open(log_path, encoding="utf-8", errors="replace").read() if os.path.exists(log_path) else out
    errors, ucites, urefs, overfull, pages = parse_log(log + "\n" + out)
    ok = os.path.exists(pdf)
    if ok and a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        shutil.copy(pdf, a.out)
    print(json.dumps({"engine": engine, "ok": ok, "pdf": (a.out or pdf) if ok else None, "pages": pages,
                      "errors": errors, "undefined_citations": ucites, "undefined_references": urefs,
                      "overfull_hboxes": overfull}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
