"""Make the clean master template and the fixed-text library from GDRPL's Inception Report.

Usage:
    python tools/extract_inception_template.py "<path to Inception Report.docx>" [<path to Quality Assurance Plan.docx>]

Writes (into backend/private_assets/, which is NOT in git because these are GDRPL documents):
    inception_base.docx   the original document with the whole body removed, keeping page setup,
                          styles, numbering and the header (whose project name becomes {{PROJECT_NAME}})
    inception_fixed.json  every heading of the original with the paragraphs and tables under it,
                          old-project names replaced by placeholders such as {client} and {state}.
                          Blocks that still mention the old project are marked needs_edit.
    qap_base.docx / qap_fixed.json  the same for the QAP, if its path is given.

Page/style templates only (no text reused), for the stage 2-8 reports:
    python tools/extract_inception_template.py --base-only la1 "<LA & Clearance-I Report R1.docx>"
    (prefixes used by specs/reports.yaml: alignment, feasibility, la1, la2, dpr)
"""
import copy
import json
import re
import sys
from pathlib import Path

import docx
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

OUT = Path(__file__).resolve().parent.parent / "backend" / "private_assets"

# Words from the old projects inside GDRPL's templates. Text that still has one after the
# replacements below is flagged, and the agent's validator refuses any draft that contains one.
BANNED = ["Nagaland", "Mokokchung", "Mokakchung", "Zunheboto", "Chozuba", "Phek", "Losami", "Meluri",
          "Chakabama", "Kohima", "Guwahati", "702A", "Kezotown", "NHIDCL", "Haryana", "Neelambur",
          "Madukkarai", "Bible Hill", "Japfü", "Tuensang"]

REPLACE = [
    (r"Regional [Oo]ffice\s*\((?:[Cc]ivil|CIVIL)\),?\s*(?:Guwahati,?)?\s*(?:Ministry of Road Transportation & Highway|MoRT&H)?(?:,\s*Guwahati)?", "{client}"),
    (r"CE \(NH\) PWD,? Nagaland,? Kohima", "{client_office}"),
    (r"PWD\s*\(?NH\)?\s*(?:DIVISION|division|Division)", "{client_office}"),
    (r"Executive Engineer, Ministry of Road Transportation & Highway, Guwahati", "the Executive Engineer, {client_office}"),
    (r"(?:2|two|Two)[\s-]*lan(?:e|ing)\s*(?:\(?with paved shoulders?\)?|with paved shoulder)", "{configuration}"),
    (r"Nagaland", "{state}"),
]


def clean(text: str):
    out = text
    for pat, rep in REPLACE:
        out = re.sub(pat, rep, out)
    out = re.sub(r"“[^”]{40,}”", "“{project_name}”", out)
    flags = [w for w in BANNED if w.lower() in out.lower()]
    return out, flags


def walk(document):
    body = document.element.body
    for el in body.iterchildren():
        if el.tag == qn("w:p"):
            yield Paragraph(el, document)
        elif el.tag == qn("w:tbl"):
            yield Table(el, document)


def table_rows(tb: Table):
    rows = []
    for r in tb.rows:
        cells = []
        prev = None
        for c in r.cells:
            if prev is not None and c._tc is prev:   # merged cells repeat; keep one
                continue
            prev = c._tc
            cells.append(c.text.strip())
        rows.append(cells)
    return rows


def extract_fixed(document):
    sections, path = [], [""] * 9
    current = None
    for block in walk(document):
        if isinstance(block, Paragraph):
            style = block.style.name if block.style is not None else ""
            text = block.text.strip()
            m = re.match(r"Heading (\d)", style)
            if m and text:
                lvl = int(m.group(1)) - 1
                path[lvl] = text
                for i in range(lvl + 1, 9):
                    path[i] = ""
                current = {"path": [p for p in path if p], "blocks": []}
                sections.append(current)
                continue
            if current is None or not text or style.lower().startswith(("toc", "table of figures")):
                continue
            txt, flags = clean(text)
            kind = "caption" if style == "Caption" else ("li" if "List" in style else "p")
            current["blocks"].append({"type": kind, "text": txt, **({"needs_edit": flags} if flags else {})})
        else:
            if current is None:
                continue
            rows = []
            flagged = set()
            for r in table_rows(block):
                cr = []
                for c in r:
                    t, f = clean(c)
                    flagged.update(f)
                    cr.append(t)
                rows.append(cr)
            current["blocks"].append({"type": "table", "rows": rows, **({"needs_edit": sorted(flagged)} if flagged else {})})
    return sections


def make_base(document, header_placeholder="{{PROJECT_NAME}}"):
    body = document.element.body
    final_sectpr = body.find(qn("w:sectPr"))
    keep_first_break = None
    for el in list(body.iterchildren()):
        if el is final_sectpr:
            continue
        if el.tag == qn("w:p") and el.find(qn("w:pPr")) is not None and el.find(qn("w:pPr")).find(qn("w:sectPr")) is not None \
                and keep_first_break is None:
            # the cover page section break: keep the break, drop its text
            keep_first_break = el
            for child in list(el):
                if child.tag != qn("w:pPr"):
                    el.remove(child)
            continue
        body.remove(el)
    # header: the project name sits in a table cell; replace with a placeholder
    for s in document.sections:
        for hdr in (s.header, s.first_page_header, s.even_page_header):
            if hdr.is_linked_to_previous:
                continue
            for tb in hdr.tables:
                for row in tb.rows:
                    for cell in row.cells:
                        if len(cell.text.strip()) > 30:
                            for p in cell.paragraphs[1:]:
                                p._element.getparent().remove(p._element)
                            p = cell.paragraphs[0]
                            for r in p.runs[1:]:
                                r._element.getparent().remove(r._element)
                            if p.runs:
                                p.runs[0].text = header_placeholder
                            else:
                                p.add_run(header_placeholder)
            for p in hdr.paragraphs:
                if len(p.text.strip()) > 30:
                    for r in p.runs[1:]:
                        r._element.getparent().remove(r._element)
                    if p.runs:
                        p.runs[0].text = header_placeholder
    return document


def slim(document):
    """Drop images (and other media) that the emptied body no longer refers to.
    Without this the base keeps every picture of the old report (the inception base went from 19.5 MB to well under 1 MB)."""
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    xml = document.part.element.xml
    for rid, rel in list(document.part.rels.items()):
        if rel.reltype in (RT.IMAGE, RT.OLE_OBJECT, RT.PACKAGE, RT.CHART, RT.DIAGRAM_DATA) and f'"{rid}"' not in xml:
            document.part.drop_rel(rid)
            if rid in document.part.rels:      # drop_rel keeps rels still counted as referenced
                del document.part.rels[rid]
    return document


def base_only(src: Path, prefix: str):
    """Only the page setup / styles / header template, e.g. for the LA or DPR reports (their text is not reused)."""
    base = slim(make_base(docx.Document(str(src))))
    OUT.mkdir(parents=True, exist_ok=True)
    base.save(str(OUT / f"{prefix}_base.docx"))
    print(f"{prefix}_base.docx: {(OUT / f'{prefix}_base.docx').stat().st_size // 1024} kB -> {OUT}")


def process(src: Path, prefix: str):
    d = docx.Document(str(src))
    fixed = extract_fixed(d)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{prefix}_fixed.json").write_text(json.dumps(fixed, indent=1, ensure_ascii=False), encoding="utf-8")
    base = slim(make_base(docx.Document(str(src))))
    base.save(str(OUT / f"{prefix}_base.docx"))
    flagged = sum(1 for s in fixed for b in s["blocks"] if b.get("needs_edit"))
    print(f"{prefix}: {len(fixed)} headings, {flagged} blocks still mention the old project -> {OUT}")


if __name__ == "__main__":
    if sys.argv[1] == "--base-only":       # python tools/extract_inception_template.py --base-only la1 "<LA report.docx>"
        base_only(Path(sys.argv[3]), sys.argv[2])
        sys.exit()
    process(Path(sys.argv[1]), "inception")
    if len(sys.argv) > 2:
        process(Path(sys.argv[2]), "qap")
