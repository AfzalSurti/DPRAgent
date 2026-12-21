"""Assemble the .docx from the section drafts, in GDRPL's master template.

The master template (private_assets/<report>_base.docx) is GDRPL's own report with the body
removed: page setup, styles, heading numbering and the header stay, so the output looks like
their reports. Without it, a plain document with the same structure is produced.
"""
from datetime import date
from pathlib import Path

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from sqlalchemy.orm import Session

from ..config import PRIVATE_DIR, STORAGE_DIR
from ..models import Photo, Project, Report, SectionDraft
from .facts import fmt_km
from .inception import load_spec
from .reports_registry import report_title, template_path


def _style(doc, name, fallback="Normal"):
    try:
        doc.styles[name]
        return name
    except KeyError:
        return fallback


def _replace_header(doc, project_name, report_title=""):
    """Fill {{PROJECT_NAME}} and {{REPORT_TITLE}} in every header and footer of the template."""
    for s in doc.sections:
        for hdr in (s.header, s.first_page_header, s.even_page_header, s.footer, s.first_page_footer, s.even_page_footer):
            if hdr.is_linked_to_previous:
                continue
            paras = list(hdr.paragraphs) + [p for t in hdr.tables for r in t.rows for c in r.cells for p in c.paragraphs]
            for p in paras:
                for r in p.runs:
                    if "{{PROJECT_NAME}}" in r.text:
                        r.text = r.text.replace("{{PROJECT_NAME}}", project_name)
                    if "{{REPORT_TITLE}}" in r.text:
                        r.text = r.text.replace("{{REPORT_TITLE}}", report_title)


def _add_toc(doc):
    p = doc.add_paragraph()
    run = p.add_run("TABLE OF CONTENTS")
    run.bold = True
    p = doc.add_paragraph()
    r = p.add_run()
    for tag, text in (("begin", None), (None, 'TOC \\o "1-3" \\h \\z \\u'), ("separate", None), (None, None), ("end", None)):
        if tag:
            fc = OxmlElement("w:fldChar")
            fc.set(qn("w:fldCharType"), tag)
            r._r.append(fc)
        elif text:
            it = OxmlElement("w:instrText")
            it.set(qn("xml:space"), "preserve")
            it.text = text
            r._r.append(it)
        else:
            t = OxmlElement("w:t")
            t.text = "Right-click and choose Update Field to build the table of contents."
            r._r.append(t)
    # ask Word to refresh fields when the file is opened
    settings = doc.settings.element
    upd = OxmlElement("w:updateFields")
    upd.set(qn("w:val"), "true")
    settings.append(upd)
    doc.add_page_break()


def _shade(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tcPr.append(shd)


def _table(doc, columns, rows):
    ncol = max([len(columns)] + [len(r) for r in rows]) if (columns or rows) else 1
    t = doc.add_table(rows=1, cols=ncol)
    t.style = _style(doc, "Table Grid", None) or t.style
    for i in range(ncol):
        c = t.rows[0].cells[i]
        c.text = str(columns[i]) if i < len(columns) else ""
        for p in c.paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.size = Pt(9)
        _shade(c, "D9E2F3")
    for row in rows:
        cells = t.add_row().cells
        for i in range(ncol):
            cells[i].text = "" if i >= len(row) or row[i] is None else str(row[i])
            for p in cells[i].paragraphs:
                for r in p.runs:
                    r.font.size = Pt(9)
    doc.add_paragraph()
    return t


def build(db: Session, report: Report) -> str:
    project = db.get(Project, report.project_id)
    base = template_path(report.report_type)
    doc = docx.Document(str(base)) if base else docx.Document()
    _replace_header(doc, project.name or "", report_title(report.report_type))

    # --- cover ---
    body = doc.element.body
    cover_break = None
    for el in body.iterchildren():
        if el.tag == qn("w:p") and el.find(qn("w:pPr")) is not None and el.find(qn("w:pPr")).find(qn("w:sectPr")) is not None:
            cover_break = el
            break
    cover = []

    def cover_line(text, size=12, bold=False, space=6, color=None):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(space)
        r = p.add_run(text)
        r.bold, r.font.size = bold, Pt(size)
        if color:
            r.font.color.rgb = RGBColor.from_string(color)
        cover.append(p)

    for _ in range(4):
        cover_line("")
    cover_line(project.name or "", 16, True, 18, "1F3864")
    if project.road_no:
        cover_line(f"({project.road_no}{', ' + fmt_km(project.start_ch) + ' to ' + fmt_km(project.end_ch) if project.start_ch is not None else ''})", 12)
    cover_line("")
    cover_line(report_title(report.report_type).upper(), 22, True, 6, "C00000")
    cover_line(f"Revision {report.revision}  ·  {date.today().strftime('%B %Y')}", 11, False, 30)
    cover_line("CLIENT :", 11, True, 2)
    cover_line(project.client or "", 12, False, 2)
    if project.client_office:
        cover_line(project.client_office, 11, False, 24)
    cover_line("CONSULTANT :", 11, True, 2)
    cover_line("GEO DESIGNS AND RESEARCH PVT. LTD.", 13, True, 2, "1F3864")
    if cover_break is not None:
        for p in cover:
            cover_break.addprevious(p._p)
    else:
        doc.add_page_break()

    _add_toc(doc)

    # --- sections ---
    spec = {s["key"]: s for s in load_spec(report.report_type)["sections"]}
    drafts = db.query(SectionDraft).filter(SectionDraft.report_id == report.id).order_by(SectionDraft.sort).all()
    photos = db.query(Photo).filter(Photo.project_id == project.id).order_by(Photo.chainage).all()
    chapter, tcount, fcount = 0, 0, 0
    for dr in drafts:
        sec = spec.get(dr.section_key, {"level": 2})
        level = sec.get("level", 2)
        if level == 1:
            chapter += 1
            tcount = fcount = 0
            if chapter > 1:
                doc.add_page_break()
        doc.add_paragraph(dr.title, style=_style(doc, f"Heading {level}"))
        for para in [x for x in (dr.text or "").split("\n\n") if x.strip()]:
            p = doc.add_paragraph(para.strip(), style=_style(doc, "Normal"))
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        for b in dr.tables or []:
            t = b.get("type")
            if t == "h":
                doc.add_paragraph(b["text"], style=_style(doc, f"Heading {min(int(b.get('level', 3)), 4)}"))
            elif t == "li":
                doc.add_paragraph(b["text"], style=_style(doc, "List Paragraph"))
            elif t == "p":
                p = doc.add_paragraph(b["text"], style=_style(doc, "Normal"))
                p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            elif t == "caption":
                continue   # template captions carry old numbering; tables get new captions below
            elif t == "table":
                tcount += 1
                if b.get("caption"):
                    doc.add_paragraph(f"Table {chapter}-{tcount}: {b['caption']}", style=_style(doc, "Caption"))
                _table(doc, b.get("columns") or [], b.get("rows") or [])
            elif t == "photos":
                pics = [ph for ph in photos if ph.topic == b.get("topic") and Path(ph.path).exists()][:6]
                if not pics:
                    continue
                grid = doc.add_table(rows=(len(pics) + 1) // 2, cols=2)
                for i, ph in enumerate(pics):
                    cell = grid.rows[i // 2].cells[i % 2]
                    try:
                        cell.paragraphs[0].add_run().add_picture(ph.path, width=Inches(2.9))
                    except Exception:
                        cell.paragraphs[0].add_run(f"[photo {ph.filename}]")
                    cap = ph.caption or (f"Ch. {fmt_km(ph.chainage)} {ph.side}".strip() if ph.chainage is not None else ph.filename)
                    cell.add_paragraph(cap).alignment = WD_ALIGN_PARAGRAPH.CENTER
                fcount += 1
                doc.add_paragraph(f"Figure {chapter}-{fcount}: Site photographs - {dr.title}", style=_style(doc, "Caption"))

    out_dir = STORAGE_DIR / "projects" / str(project.id) / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    safe = "".join(c for c in (project.short_name or project.road_no or f"P{project.id}") if c.isalnum() or c in "-_") or f"P{project.id}"
    path = out_dir / f"{safe}_{report.report_type}_{report.revision}_{report.id}.docx"
    doc.save(str(path))
    return str(path)
