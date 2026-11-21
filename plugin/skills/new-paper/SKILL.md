---
name: new-paper
description: Scaffold a PaperOrchestra raw-materials folder (idea.md + experimental_log.md templates) for a new research paper, ready for /paper-orchestra:write-paper. Use when the user wants to start a paper with PaperOrchestra but has no materials folder yet.
argument-hint: <folder-to-create>
---

# Scaffold paper materials

Target folder: `$ARGUMENTS` (if empty, ask the user where to create it; suggest `./my-paper/raw_materials`).

If the folder already contains `idea.md` or `experimental_log.md`, do not overwrite them: say so and stop.

Create the folder with these two files and an empty `data/` subfolder.

`idea.md`:
```markdown
# Idea

## Problem
What problem does this work solve, and for whom? Why do existing approaches fall short?

## Core idea
The method in a few sentences. What is new?

## Method details
Architecture / algorithm step by step. Include equations (LaTeX math is fine), loss functions,
pseudo-code and every design choice with its motivation.

## Contributions
1. ...
2. ...

## Related approaches (optional)
Methods, papers or baselines you know are relevant (names are enough; real references are
found and verified automatically).
```

`experimental_log.md`:
```markdown
# Experimental log

## Setup
Datasets (with sizes and splits), baselines, metrics, hardware, training details
(optimizer, learning rate, batch size, epochs, seeds), implementation framework.

## Main results
| Method | Dataset | Metric 1 | Metric 2 |
|--------|---------|----------|----------|
| Ours   |         |          |          |
| Baseline A |     |          |          |

## Ablations
| Variant | Metric |
|---------|--------|

## Other observations
Qualitative findings, failure cases, runtime / memory costs, anything a reviewer might ask.
```

Then tell the user, in a few lines: fill in both files with real content (the pipeline never invents numbers, so every result must be in the log; put extra CSVs or tables in `data/`), then run `/paper-orchestra:write-paper <folder>` with `--template iclr2025` or `--template cvpr2025`.
