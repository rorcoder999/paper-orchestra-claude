---
name: write-paper
description: Write a submission-ready LaTeX research paper from raw materials (idea.md + experimental_log.md) with the PaperOrchestra multi-agent pipeline running on Claude - outline, verified literature review, matplotlib figures, section writing, then reviewer-scored refinement. Use when the user asks to write, draft or generate a research paper / manuscript from their idea and experiment notes.
argument-hint: <materials-folder> [--template iclr2025|cvpr2025|<folder>] [--cutoff YYYY-MM] [--out <folder>] [--rounds N] [--no-plots]
---

# PaperOrchestra on Claude: write a paper

You are the orchestrator. You run the pipeline below by spawning this plugin's subagents, checking each step's files, and keeping the user informed with one short line per step. Subagents cannot see this conversation: give each one every absolute path it needs.

`SKILL_DIR` = the base directory of this skill (shown above as "Base directory for this skill"). `SCRIPTS` = `SKILL_DIR/scripts`, `TEMPLATES` = `SKILL_DIR/templates`. Run Python with `python -I` (use `python3` if `python` is missing).

Subagent types (plugin agents; use the name exactly as it appears in your list of available agents, normally prefixed `paper-orchestra:`): `outline-agent`, `literature-agent`, `plotting-agent`, `section-writer`, `paper-reviewer`, `refinement-agent`. If one is unavailable, use `general-purpose` and tell it to first Read the agent's definition file at `SKILL_DIR/../../agents/<name>.md` and follow it.

## 0. Parse arguments and set up

Arguments: `$ARGUMENTS`
- materials folder (required). If none is given, ask for it. If it lacks the idea or the log, offer `/paper-orchestra:new-paper` to scaffold them and stop.
- `--template`: `iclr2025` (default, one column, 10 pages), `cvpr2025` (two columns, 8 pages), or a path to a custom template folder that contains `template.tex` and `guidelines.md`.
- `--cutoff YYYY-MM`: latest month of literature allowed (default: current month).
- `--out`: output folder (default: `<materials folder>/../paper_<template>_<YYYYMMDD-HHMM>`).
- `--rounds N`: max review/refine rounds (default 3).
- `--no-plots`: skip the plotting agent.

Find the inputs in the materials folder: `idea.md` (or the single file matching `*idea*.md`) and `experimental_log.md` (or `*log*.md` / `*results*.md`). Note every other file (CSVs, tables, notes, images): agents get the folder path and may read them. Read both main files yourself; if either is nearly empty, tell the user what is missing and stop.

Create `OUT` with:
```
OUT/latex/            <- copy of the template folder; then copy latex/template.tex to latex/paper.tex
OUT/latex/figures/
OUT/literature/
OUT/plots_src/
OUT/refinement/
```
Check for a LaTeX engine: `python -I SCRIPTS/compile_latex.py OUT/latex template` exits 2 when none is installed. If none, tell the user once: the pipeline still writes the full `.tex` and bibliography, review uses the `.tex` source, and installing MiKTeX (or TeX Live / tectonic) enables the PDF and layout checks. Delete any `template.pdf`/aux files that test created.

Tell the user the plan in one line, and that a full run makes many model calls and takes a while (roughly 20-60 minutes).

## 1. Outline

Spawn `outline-agent` with: paths of idea.md, experimental_log.md, the materials folder, `OUT/latex/template.tex`, `OUT/latex/guidelines.md`, the cutoff, and output `OUT/outline.json`. Then load `OUT/outline.json` with Python to confirm it parses and has `plotting_plan`, `intro_related_work_plan`, `section_plan`. Retry the agent once with the error if not.

## 2. Literature review and plotting, in parallel

Spawn both in ONE message so they run at the same time (skip plotting when `--no-plots` or the plan is empty):

- `literature-agent`: outline `OUT/outline.json`, idea.md, experimental_log.md, guidelines `OUT/latex/guidelines.md`, paper `OUT/latex/paper.tex`, `LIT=OUT/literature`, `LATEX=OUT/latex`, `SCRIPTS`, `CUTOFF`. Remind it: only verified keys, write `LIT/outline_v1.json`, copy `references.bib` into `OUT/latex/`.
- `plotting-agent`: outline `OUT/outline.json`, the materials folder, `FIGS=OUT/latex/figures`, `PLOTSRC=OUT/plots_src`, results `OUT/plotting_results.json`, and whether the template is one- or two-column.

When both finish, check: `OUT/literature/citation_map.json` and `OUT/latex/references.bib` exist and are non-empty; `OUT/literature/outline_v1.json` parses; Introduction and Related Work in paper.tex no longer hold the template placeholder; every image in `plotting_results.json` exists. If no plotting ran, write `[]` to `OUT/plotting_results.json`. Report: verified papers, unverified hints, figures made.

## 3. Section writing

Spawn `section-writer` with: `OUT/latex/paper.tex`, `OUT/literature/outline_v1.json`, idea.md, experimental_log.md, the materials folder, `OUT/literature/citation_map.json`, `OUT/latex/guidelines.md`, `OUT/plotting_results.json`, `SCRIPTS`.

Then run `python -I SCRIPTS/check_paper.py OUT/latex/paper.tex OUT/literature/citation_map.json --figures-dir OUT/latex/figures`. If it exits 1, send the section writer back (or fix small issues yourself) until clean.

## 4. Compile

If a LaTeX engine exists: `python -I SCRIPTS/compile_latex.py OUT/latex paper --out OUT/refinement/paper_v0.pdf`, saving its JSON to `OUT/refinement/compile_v0.json`. If it fails, give the errors to `refinement-agent` (round label `fix_compile_v0`, no review) and compile again; up to 3 attempts. Copy `OUT/latex/paper.tex` to `OUT/refinement/paper_v0.tex`.

## 5. Review and refine loop (keep a revision only if it is not worse)

`current = v0`. Spawn `paper-reviewer` on `OUT/refinement/paper_<current>.pdf` (or `OUT/latex/paper.tex` without LaTeX), with guidelines, writing `OUT/refinement/review_v0.json`.

For round i = 1..rounds:
1. Spawn `refinement-agent` with: `OUT/latex/paper.tex`, the current review, the current PDF and compile JSON if any, guidelines, experimental_log.md, citation_map.json, `OUT/refinement/worklog.json`, `SCRIPTS`, round label `v<i>`.
2. Run check_paper.py (must be clean) and compile to `OUT/refinement/paper_v<i>.pdf` when LaTeX exists (fix compile errors as in step 4). Copy paper.tex to `OUT/refinement/paper_v<i>.tex`.
3. Spawn a NEW `paper-reviewer` (fresh, independent) on version i, writing `review_v<i>.json`.
4. Compare with the current review, using Overall and the sub-scores Soundness, Presentation, Contribution, Originality, Quality, Clarity, Significance:
   - Overall higher → ACCEPT, `current = v<i>`, continue.
   - Overall lower → REJECT: copy `paper_<current>.tex` back to `OUT/latex/paper.tex`, stop.
   - Overall equal → sum sub-score gains and drops; drops > gains → REJECT and stop as above; otherwise ACCEPT and continue.
   Record each round's scores and outcome in `OUT/refinement/score_history.json`.
5. Also stop early if the review has no actionable weaknesses and no formatting issues.

## 6. Finish

1. Make sure `OUT/latex/paper.tex` is the accepted version; run check_paper.py once more.
2. If LaTeX exists, compile the final version to `OUT/final_paper.pdf`.
3. Copy `OUT/latex/paper.tex` to `OUT/final_paper.tex`.
4. Tell the user: where the paper is (`final_paper.pdf` / `.tex`, the `latex/` folder is a ready-to-upload Overleaf project), title, page count if known, verified references cited, figures, the review score at v0 and at the end, and anything to check by hand: unverified citation hints, skipped figures, no-LaTeX mode. Remind them it is a draft: they must check every claim, number and citation before submitting, and follow the venue's policy on AI-assisted writing.

Never invent results, references or numbers anywhere in the pipeline; if something is missing from the materials, say so instead.
