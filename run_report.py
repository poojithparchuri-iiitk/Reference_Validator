r"""
Build ONE Word document from a verified results file: for every paper, every reference with its status
(found / check / not found), what it was found as, and for "not found" what it probably is.

    python run_report.py coling_results_validated.json                 -> coling_results_validated_report.docx
    python run_report.py coling_results_validated.json my_report.docx  -> my_report.docx

Needs:  pip install python-docx
No internet needed (it only reads the saved results).
"""
import json
import os
import re
import sys
from collections import Counter

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from refcheck.kinds import reference_kind
from refcheck.labels import found_in, record_kind

STATUS_TEXT = {"found": "Found", "check": "Check", "not_found": "Not found", "error": "Error"}
STATUS_COLOR = {"found": "D9EAD3", "check": "FFF2CC", "not_found": "F4CCCC", "error": "D9D9D9"}
WIDTHS = [Cm(1.0), Cm(8.0), Cm(2.0), Cm(3.6), Cm(10.0)]          # no. | reference | status | found as | detail
HEADERS = ["No.", "Reference (as extracted)", "Status", "Found in / as", "What was found / what it might be"]


BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def clean(text):
    """PDF text can hold control characters that Word files cannot store; drop them."""
    return BAD_XML.sub("", str(text))


def shade(cell, hex_color):
    properties = cell._tc.get_or_add_tcPr()
    element = OxmlElement("w:shd")
    element.set(qn("w:val"), "clear")
    element.set(qn("w:color"), "auto")
    element.set(qn("w:fill"), hex_color)
    properties.append(element)


def set_cell(cell, text, size=7.5, bold=False):
    cell.text = ""
    run = cell.paragraphs[0].add_run(clean(text))
    run.font.size = Pt(size)
    run.bold = bold
    cell.paragraphs[0].paragraph_format.space_after = Pt(0)


def repeat_header(row):
    properties = row._tr.get_or_add_trPr()
    element = OxmlElement("w:tblHeader")
    element.set(qn("w:val"), "true")
    properties.append(element)


def no_split(row):
    properties = row._tr.get_or_add_trPr()
    properties.append(OxmlElement("w:cantSplit"))


def fix_widths(table, widths):
    """Word reads cell widths, LibreOffice reads the column grid: set both."""
    for column, width in zip(table.columns, widths):
        column.width = width
    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            cell.width = width


def describe(r):
    """(found_in_and_as, detail) for one reference."""
    status = r["status"]
    good = status in ("found", "check")
    where = " / ".join(x for x in (found_in(r.get("source")), record_kind(r.get("type"), r.get("source"))) if x) if good else ""
    parts = []
    if status in ("found", "check"):
        if r.get("match_title"):
            parts.append(f"Matched: {r['match_title']}")
        meta = [str(x) for x in (r.get("year"), r.get("venue")) if x]
        if meta:
            parts.append(" · ".join(meta))
        if r.get("doi"):
            parts.append(f"DOI {r['doi']}")
        elif r.get("arxiv_id"):
            parts.append(f"arXiv {r['arxiv_id']}")
        if r.get("title_similarity") is not None:
            parts.append(f"title similarity {r['title_similarity']:.2f}")
        if status == "check" and r.get("note"):
            parts.append(r["note"])
    elif status == "not_found":
        parts.append("Probably: " + (reference_kind(r["text"]) or "a paper that these databases do not index"))
        if r.get("match_title"):
            sim = f", similarity {r['title_similarity']:.2f}" if r.get("title_similarity") is not None else ""
            parts.append(f"Closest record rejected: {r['match_title']}{sim}" + (f" (DOI {r['doi']})" if r.get("doi") else ""))
    else:
        parts.append("Lookup failed: " + str(r.get("error") or r.get("note") or "unknown error") + " (run the validation again)")
    return where, "\n".join(parts)


def summary_counts(refs):
    c = Counter(r["status"] for r in refs)
    return [c.get(k, 0) for k in ("found", "check", "not_found", "error")]


def main(path, out=None):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    papers = data["papers"]
    out = out or os.path.splitext(path)[0] + "_report.docx"

    document = Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Cm(29.7), Cm(21.0)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Cm(1.2))
    document.styles["Normal"].font.size = Pt(9)

    all_refs = [r for p in papers for r in p["references"]]
    total = summary_counts(all_refs)
    document.add_heading("Reference verification report", 0)
    document.add_paragraph(
        f"{len(papers)} papers, {len(all_refs)} references. Found {total[0]}, check {total[1]}, not found {total[2]}"
        + (f", lookup errors {total[3]}" if total[3] else "") + ".")
    document.add_paragraph(
        "Found: a record with a matching title (or an exact arXiv ID / DOI hit). Check: a record was found but the title "
        "only partly matches, so compare by eye. Not found: no matching record in arXiv, CrossRef or DataCite; the "
        "'Probably' line says what the reference most likely is (web page, book, thesis, report, software, or a paper "
        "these databases do not index). Existence is not correctness: this report does not judge whether a cited paper "
        "supports the claim it is cited for.")

    nf = Counter((reference_kind(r["text"]) or "paper (not indexed)") for r in all_refs if r["status"] == "not_found")
    if nf:
        document.add_paragraph("Not found, by probable kind: " + ", ".join(f"{k} {n}" for k, n in nf.most_common()) + ".")

    document.add_heading("Summary per paper", 1)
    table = document.add_table(rows=1, cols=7)
    table.style = "Table Grid"
    table.autofit = False
    for cell, text in zip(table.rows[0].cells, ["Paper", "Title", "Refs", "Found", "Check", "Not found", "Error"]):
        set_cell(cell, text, 8, True)
    repeat_header(table.rows[0])
    for number, paper in enumerate(papers, 1):
        counts = summary_counts(paper["references"])
        row = table.add_row()
        for cell, text in zip(row.cells, [str(number), paper["title"], str(len(paper["references"]))] + [str(c) for c in counts]):
            set_cell(cell, text, 7.5)
    fix_widths(table, [Cm(1.4), Cm(16.0), Cm(1.5), Cm(1.8), Cm(1.8), Cm(2.2), Cm(1.8)])

    for number, paper in enumerate(papers, 1):
        document.add_page_break()
        document.add_heading(clean(f"{number}. {paper['title']}"), 2)
        refs = paper["references"]
        counts = summary_counts(refs)
        line = f"{len(refs)} references: found {counts[0]}, check {counts[1]}, not found {counts[2]}"
        if counts[3]:
            line += f", error {counts[3]}"
        if paper.get("pages"):
            line += f"  |  pages {paper['pages']}"
        document.add_paragraph(line)
        if not refs:
            document.add_paragraph("No reference list was extracted from this paper.")
            continue
        table = document.add_table(rows=1, cols=5)
        table.style = "Table Grid"
        table.autofit = False
        for cell, text in zip(table.rows[0].cells, HEADERS):
            set_cell(cell, text, 8, True)
        repeat_header(table.rows[0])
        for r in refs:
            where, detail = describe(r)
            row = table.add_row()
            no_split(row)
            cells = row.cells
            set_cell(cells[0], str(r["number"]))
            set_cell(cells[1], r["text"])
            set_cell(cells[2], STATUS_TEXT.get(r["status"], r["status"]), bold=True)
            shade(cells[2], STATUS_COLOR.get(r["status"], "FFFFFF"))
            set_cell(cells[3], where)
            set_cell(cells[4], detail)
        fix_widths(table, WIDTHS)
        if number % 50 == 0:
            print(f"  {number}/{len(papers)} papers written", flush=True)

    document.save(out)
    print(f"Saved {out}: {len(papers)} papers, {len(all_refs)} references")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)