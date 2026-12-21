"""Build backend/specs/rfp_checklists.json from MoRTH's "DPR Checklist Feb-19.docx" (Appendix of the standard RFP).

Usage:
    python tools/build_checklists.py "<path to DPR Checklist Feb-19.docx>"

Each report's last section ("Report fulfils project objectives and scope as per RFP") shows the
checklist for its stage, with blank YES/NO/NA columns for the reviewer to complete.
"""
import json
import re
import sys
from pathlib import Path

import docx
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

OUT = Path(__file__).resolve().parent.parent / "backend" / "specs" / "rfp_checklists.json"


def cells(row):
    out, prev = [], None
    for c in row.cells:
        if c._tc is prev:
            continue
        prev = c._tc
        out.append(re.sub(r"\s+", " ", c.text.replace("\u2610", "")).strip())
    return out


def main(src):
    d = docx.Document(src)
    last, by_stage = "", {}
    for el in d.element.body.iterchildren():
        if el.tag == qn("w:p"):
            t = Paragraph(el, d).text.strip()
            if t:
                last = t
            continue
        if el.tag != qn("w:tbl"):
            continue
        rows = [cells(r) for r in Table(el, d).rows]
        if not rows or "SECTION OF THE REPORT" not in " ".join(rows[0]).upper():
            continue
        m = re.search(r"Stage\s*(\d)", last)
        if not m:
            continue
        part = "Structures" if "Structure" in last else "Pavements"
        items = by_stage.setdefault(m.group(1), [])
        for r in rows[1:]:
            if len(r) >= 2 and r[1] and r[1].upper() != "SECTION OF THE REPORT":
                items.append([part, r[0], r[1]])
    OUT.write_text(json.dumps(by_stage, indent=1, ensure_ascii=False), encoding="utf-8")
    print({k: len(v) for k, v in by_stage.items()}, "->", OUT)


if __name__ == "__main__":
    main(sys.argv[1])
