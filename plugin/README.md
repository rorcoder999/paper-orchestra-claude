# PaperOrchestra for Claude Code

A Claude Code plugin that turns your research idea and experiment notes into a LaTeX paper,
using a team of Claude subagents. It is adapted from Google Research's
[PaperOrchestra](https://github.com/google-research/paper-orchestra) (Apache-2.0), which runs
on Gemini/OpenAI. This version runs entirely on Claude and needs no API keys.

## Pipeline

```
idea.md + experimental_log.md + conference template
        │
   outline-agent ──► outline.json (figure plan, literature plan, section plan)
        │
   ┌────┴─────────────────────┐            (in parallel)
literature-agent          plotting-agent
 web search → verify        matplotlib plots & diagrams,
 (OpenAlex / Semantic        each checked by looking at it
 Scholar) → references.bib
 → Introduction + Related Work
   └────┬─────────────────────┘
   section-writer ──► method, experiments + tables, figures, conclusion
        │
   compile (if LaTeX is installed)
        │
   paper-reviewer ⇄ refinement-agent   (up to 3 rounds; a revision is kept only
        │                                if the independent review score doesn't drop)
   final_paper.tex / final_paper.pdf + Overleaf-ready latex/ folder
```

Every reference is checked against a real bibliographic database before it can be cited, and
BibTeX comes from the database, never from the model.

## Install

From a terminal:

```bash
claude plugin marketplace add "C:\Users\you\Documents\claude\paper-orchestra-claude"
claude plugin install paper-orchestra@paper-orchestra-claude
```

## Use

1. `/paper-orchestra:new-paper my-paper/raw_materials` creates `idea.md` and
   `experimental_log.md` templates. Fill them in with your real method and results.
2. `/paper-orchestra:write-paper my-paper/raw_materials --template iclr2025`
   (or `--template cvpr2025`, or a folder with your own `template.tex` + `guidelines.md`).

Options: `--cutoff YYYY-MM` (newest literature allowed), `--out <folder>`, `--rounds N`,
`--no-plots`.

## Requirements

- Python 3 with matplotlib and numpy (for figures). The scripts otherwise use only the standard library.
- Optional: a LaTeX distribution ([MiKTeX](https://miktex.org) or TeX Live, or
  [tectonic](https://tectonic-typesetting.github.io)) to build the PDF and run the layout review.
  Without it you still get the complete `.tex` + `.bib`, ready for Overleaf.
- Optional: `SEMANTIC_SCHOLAR_API_KEY` for a higher Semantic Scholar rate limit.

## Good to know

- A full run makes many model calls and takes roughly 20-60 minutes.
- The output is a draft. Check every claim, number and citation yourself, and follow your
  venue's policy on AI-assisted writing.

## License

Apache-2.0. See `LICENSE` and `NOTICE` for attribution and a summary of changes from the original.
