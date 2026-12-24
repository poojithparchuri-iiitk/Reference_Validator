import json
import re
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Pt, RGBColor

try:
    from refcheck.labels import found_in as _found_in, record_kind as _record_kind
except Exception:
    _found_in = _record_kind = None

DATA = "coling_results_validated.json"
OUT = "COLING_2025_all_references_v2.docx"

LABEL = {
    "found": ("Found", RGBColor(0x1A, 0x7F, 0x37)),
    "check": ("Check", RGBColor(0xB4, 0x6A, 0x00)),
    "not_found": ("Not found", RGBColor(0xC0, 0x1C, 0x28)),
    "error": ("Error", RGBColor(0x80, 0x80, 0x80)),
}

_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")


def clean(x):
    return _BAD.sub("", str(x))


data = json.load(open(DATA, encoding="utf-8"))
papers = data["papers"]


def get(d, key, default=""):
    if not isinstance(d, dict):
        return default
    if d.get(key) not in (None, ""):
        return d[key]
    for sub in ("validation", "result", "check"):
        if isinstance(d.get(sub), dict) and d[sub].get(key) not in (None, ""):
            return d[sub][key]
    return default


def paper_title(p, i):
    for k in ("title", "paper_title", "name", "file"):
        if p.get(k):
            return clean(p[k])
    return f"Paper {i}"


def paper_refs(p):
    for k in ("references", "refs", "reference_results"):
        if isinstance(p.get(k), list):
            return p[k]
    raise SystemExit("No reference list found. Paper keys: " + ", ".join(p.keys()))


def evidence_entry(r):
    ev = r.get("evidence") or []
    for want in ("match", "check"):
        for e in ev:
            if isinstance(e, dict) and e.get("verdict") == want:
                return e
    return {}


def source_of(r):
    return get(r, "source") or evidence_entry(r).get("source", "")


def found_title(r):
    return get(r, "match_title") or evidence_entry(r).get("title", "")


def where_found(r):
    src = source_of(r)
    found = kind = ""
    try:
        found = _found_in(src) if _found_in else ""
    except Exception:
        pass
    try:
        kind = _record_kind(get(r, "type", None), src) if _record_kind else ""
    except Exception:
        pass
    if not found:
        found = str(src)
    if not kind and "arxiv" in str(src).lower() and not get(r, "type"):
        kind = "preprint"
    if not kind:
        kind = str(get(r, "type"))
    return " / ".join(x for x in (found, kind) if x)


counts = {k: 0 for k in LABEL}
total = 0
for p in papers:
    for r in paper_refs(p):
        s = get(r, "status", "error")
        counts[s if s in counts else "error"] += 1
        total += 1

doc = Document()
sec = doc.sections[0]
sec.orientation = WD_ORIENT.LANDSCAPE
sec.page_width, sec.page_height = sec.page_height, sec.page_width
doc.styles["Normal"].font.size = Pt(8)
doc.add_heading("COLING 2025 - all papers and all references", 0)
doc.add_paragraph(f"{len(papers)} papers, {total} references, checked against arXiv, DOI and CrossRef.")
t = doc.add_table(rows=1, cols=3)
t.style = "Light Grid Accent 1"
for c, h in zip(t.rows[0].cells, ("Result", "Count", "Share")):
    c.text = h
for k, (name, _) in LABEL.items():
    row = t.add_row().cells
    row[0].text, row[1].text = name, f"{counts[k]:,}"
    row[2].text = f"{100 * counts[k] / max(total, 1):.1f}%"

HEAD = ("#", "Reference", "Result", "Found paper title", "Found in / kind")
for i, p in enumerate(papers, 1):
    refs = paper_refs(p)
    doc.add_heading(f"{i}. {paper_title(p, i)}", 2)
    doc.add_paragraph(f"{len(refs)} references")
    tbl = doc.add_table(rows=1, cols=5)
    tbl.style = "Table Grid"
    for c, h in zip(tbl.rows[0].cells, HEAD):
        c.text = h
    for n, r in enumerate(refs, 1):
        text = r if isinstance(r, str) else get(r, "text", "")
        st = get(r, "status", "error")
        name, color = LABEL.get(st, LABEL["error"])
        title = extra = ""
        if st == "not_found":
            extra = "probably: " + str(get(r, "probable_kind", ""))
        elif st in ("found", "check"):
            title = found_title(r)
            extra = where_found(r)
        cells = tbl.add_row().cells
        cells[0].text = str(n)
        cells[1].text = clean(text)
        run = cells[2].paragraphs[0].add_run(name)
        run.font.color.rgb = color
        run.bold = True
        cells[3].text = clean(title)
        cells[4].text = clean(extra)
    if i % 50 == 0:
        print(i, "papers done")

doc.save(OUT)
print("saved", OUT)