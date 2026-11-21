#!/usr/bin/env python3
"""Verify candidate papers against real bibliographic databases and build the bibliography.

Adapted from PaperOrchestra (google-research/paper-orchestra, Apache-2.0): the
literature agent proposes candidate papers (title + year) found by web search,
and only papers that resolve to a real record in Semantic Scholar (falling back
to OpenAlex) are kept. Every BibTeX entry and abstract comes from the database,
never from the model, so the paper cannot cite a hallucinated reference.

Usage:
  python verify_citations.py CANDIDATES.json --out-dir DIR [--cutoff YYYY-MM]

CANDIDATES.json: a list of objects
  {"title": str, "year": int|null, "section": str, "reason": str,
   "hint": str (optional, the outline citation hint this resolves),
   "targeted": bool (optional, true for a specific dataset/model/metric paper)}

Writes into DIR (merging with any earlier run in the same DIR):
  citation_map.json   key -> {title, authors, venue, year, abstract, ...}
  references.bib      BibTeX for every verified paper
  verify_report.json  what was kept, rejected and why
Only the Python standard library is used. Set SEMANTIC_SCHOLAR_API_KEY for a
higher Semantic Scholar rate limit (optional).
"""
import argparse
import difflib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "paper-orchestra-claude/0.1 (citation verifier)"
S2_KEY = os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
S2_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
S2_FIELDS = "title,authors,venue,year,abstract,citationCount,journal,publicationDate,externalIds"
OA_URL = "https://api.openalex.org/works"
STOP = {"the", "a", "an", "in", "on", "at", "for", "to", "of", "and", "is", "are", "with", "by", "study"}
_last_s2 = [0.0]


def clean_name(n):
    """'Last, First' -> 'First Last'; collapse whitespace."""
    n = " ".join((n or "").split())
    if n.count(",") == 1:
        last, first = (x.strip() for x in n.split(","))
        if last and first:
            n = f"{first} {last}"
    return n


def norm_title(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


def similarity(a, b):
    return 100.0 * difflib.SequenceMatcher(None, (a or "").lower(), (b or "").lower()).ratio()


def http_json(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def before_cutoff(pub_date, year, cutoff):
    """True when the paper was published before the first day of the cutoff month."""
    if not cutoff:
        return True
    cy, cm = (int(x) for x in cutoff.split("-")[:2])
    if pub_date:
        try:
            py, pm = (int(x) for x in str(pub_date).split("-")[:2])
            return (py, pm) < (cy, cm)
        except ValueError:
            pass
    if year:
        return int(year) < cy or (int(year) == cy and cm > 1)
    return True


def s2_search(title):
    headers = {"x-api-key": S2_KEY} if S2_KEY else {}
    url = S2_URL + "?" + urllib.parse.urlencode({"query": title, "limit": 5, "fields": S2_FIELDS})
    for attempt in range(3 if S2_KEY else 2):
        wait = (0.35 if S2_KEY else 1.1) - (time.time() - _last_s2[0])
        if wait > 0:
            time.sleep(wait)
        _last_s2[0] = time.time()
        try:
            return http_json(url, headers).get("data") or []
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(1.5 * (attempt + 1))
                continue
            return None
        except Exception:
            return None
    return None


def oa_abstract(inv):
    if not inv:
        return ""
    pos = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))


def oa_search(title):
    url = OA_URL + "?" + urllib.parse.urlencode({"search": title, "per-page": 5})
    try:
        res = http_json(url).get("results") or []
    except Exception:
        return None
    out = []
    for w in res:
        src = ((w.get("primary_location") or {}).get("source") or {})
        out.append({
            "title": w.get("display_name") or w.get("title"),
            "authors": [{"name": (a.get("author") or {}).get("display_name", "")} for a in w.get("authorships", [])],
            "venue": src.get("display_name") or "",
            "year": w.get("publication_year"),
            "publicationDate": w.get("publication_date"),
            "abstract": oa_abstract(w.get("abstract_inverted_index")),
            "citationCount": w.get("cited_by_count") or 0,
            "journal": None,
            "externalIds": {"DOI": (w.get("doi") or "").replace("https://doi.org/", "") or None},
        })
    return out


def best_match(title, year, results, cutoff):
    best, best_score, skipped_date = None, 0.0, False
    for r in results or []:
        if not r.get("title"):
            continue
        score = similarity(title, r["title"]) + (10 if year and r.get("year") == year else 0)
        if score <= 70:
            continue
        if not before_cutoff(r.get("publicationDate"), r.get("year"), cutoff):
            skipped_date = True
            continue
        if score > best_score:
            best, best_score = r, score
    return best, best_score, skipped_date


def make_key(authors, year, title, taken):
    first = (authors[0] if authors else "Unknown").split()[-1] if authors else "Unknown"
    first = re.sub(r"[^a-zA-Z]", "", first).capitalize() or "Unknown"
    words = [w.capitalize() for w in re.sub(r"[^a-z0-9\s]", "", title.lower()).split() if w not in STOP]
    base = f"{first}{year or 'nd'}{''.join(words[:2]) or 'Paper'}"
    key, n = base, 0
    while key in taken:
        key = base + chr(ord("a") + n)
        n += 1
    return key


def bib_escape(s):
    s = str(s or "")
    for ch in ["&", "%", "#", "_"]:
        s = s.replace(ch, "\\" + ch)
    return s


def to_bibtex(key, p):
    is_article = bool(p.get("journal"))
    lines = [f"@{'article' if is_article else 'inproceedings'}{{{key},",
             f"  title={{{{{bib_escape(p['title'])}}}}},",
             f"  author={{{bib_escape(' and '.join(p['authors'] + (['others'] if p.get('et_al') else [])) or 'Unknown')}}},"]
    if is_article:
        lines.append(f"  journal={{{bib_escape(p['journal'])}}},")
    else:
        lines.append(f"  booktitle={{{bib_escape(p.get('venue') or 'arXiv')}}},")
    if p.get("volume"):
        lines.append(f"  volume={{{bib_escape(p['volume'])}}},")
    if p.get("pages"):
        lines.append(f"  pages={{{bib_escape(p['pages'])}}},")
    if p.get("doi"):
        lines.append(f"  doi={{{p['doi']}}},")
    lines.append(f"  year={{{p.get('year') or ''}}}")
    return "\n".join(lines) + "\n}"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("candidates")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--cutoff", default=None, help="YYYY-MM; papers on or after this month are rejected")
    args = ap.parse_args()

    with open(args.candidates, encoding="utf-8") as f:
        cands = json.load(f)
    if isinstance(cands, dict):
        cands = cands.get("candidates", [])
    os.makedirs(args.out_dir, exist_ok=True)
    map_path = os.path.join(args.out_dir, "citation_map.json")
    rep_path = os.path.join(args.out_dir, "verify_report.json")
    cmap = json.load(open(map_path, encoding="utf-8")) if os.path.exists(map_path) else {}
    report = json.load(open(rep_path, encoding="utf-8")) if os.path.exists(rep_path) else {"kept": [], "rejected": []}
    by_title = {norm_title(v["title"]): k for k, v in cmap.items()}

    for i, c in enumerate(cands, 1):
        title = (c.get("title") or "").strip()
        if not title:
            continue
        year = c.get("year")
        try:
            year = int(year) if year else None
        except (TypeError, ValueError):
            year = None
        nt = norm_title(title)
        if nt in by_title:
            key = by_title[nt]
            ent = cmap[key]
            sec = c.get("section")
            if sec and sec not in ent["sections"]:
                ent["sections"].append(sec)
            if c.get("hint") and c["hint"] not in ent["hints"]:
                ent["hints"].append(c["hint"])
            continue

        # OpenAlex first (fast, no key needed); Semantic Scholar when OpenAlex has no
        # match or no abstract for it.
        source, results = "openalex", oa_search(title)
        match, score, late = best_match(title, year, results, args.cutoff)
        if match is None or not (match.get("abstract") or "").strip():
            m2, s2, late2 = best_match(title, year, s2_search(title), args.cutoff)
            if m2 is not None and (match is None or (m2.get("abstract") or "").strip()):
                source, match, score = "semantic_scholar", m2, s2
            late = late or late2
        if match is None:
            why = "published on or after the cutoff" if late else "no matching record found"
            report["rejected"].append({"title": title, "year": year, "reason": why, "hint": c.get("hint")})
            print(f"[{i}/{len(cands)}] REJECT ({why}): {title}", flush=True)
            continue
        abstract = (match.get("abstract") or "").strip()
        if not abstract and not c.get("targeted"):
            report["rejected"].append({"title": title, "year": year, "reason": "no abstract available", "hint": c.get("hint")})
            print(f"[{i}/{len(cands)}] REJECT (no abstract): {title}", flush=True)
            continue
        if len(abstract) > 1500:
            abstract = abstract[:1500] + "... [truncated]"
        nt2 = norm_title(match["title"])
        if nt2 in by_title:
            by_title[nt] = by_title[nt2]
            continue
        authors = [clean_name(a.get("name", "")) for a in match.get("authors") or [] if a.get("name")]
        many_authors = len(authors) > 10
        authors = authors[:10]
        venue = match.get("venue") or "arXiv"
        if "arxiv" in venue.lower():
            venue = "arXiv preprint"
        j = match.get("journal") or {}
        key = make_key(authors, match.get("year") or year, match["title"], cmap)
        cmap[key] = {
            "citation_key": key,
            "title": match["title"],
            "authors": authors,
            "venue": venue,
            "et_al": many_authors,
            "journal": j.get("name") if isinstance(j, dict) else None,
            "volume": j.get("volume") if isinstance(j, dict) else None,
            "pages": j.get("pages") if isinstance(j, dict) else None,
            "year": match.get("year") or year,
            "publication_date": match.get("publicationDate"),
            "doi": (match.get("externalIds") or {}).get("DOI"),
            "abstract": abstract,
            "citation_count": match.get("citationCount") or 0,
            "sections": [c["section"]] if c.get("section") else [],
            "hints": [c["hint"]] if c.get("hint") else [],
            "reason": c.get("reason", ""),
            "verified_by": source,
            "match_score": round(score, 1),
        }
        by_title[nt] = by_title[nt2] = key
        report["kept"].append({"key": key, "title": match["title"], "source": source})
        print(f"[{i}/{len(cands)}] KEEP {key} ({source}): {match['title']}", flush=True)

    with open(map_path, "w", encoding="utf-8") as f:
        json.dump(cmap, f, indent=2, ensure_ascii=False)
    with open(os.path.join(args.out_dir, "references.bib"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(to_bibtex(k, v) for k, v in cmap.items()) + "\n")
    with open(rep_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"\nVerified papers in library: {len(cmap)}  (rejected so far: {len(report['rejected'])})")
    print(f"Wrote {map_path}, references.bib, verify_report.json")


if __name__ == "__main__":
    sys.exit(main())
