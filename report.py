"""Word (.docx) report of one teacher's Form 6 results."""
from __future__ import annotations

from datetime import date
from io import BytesIO

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

import form6


def _fmt(mean):
    return "-" if mean is None else f"{mean:.2f}"


def _table(doc, header, rows, widths=None):
    table = doc.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    for i, text in enumerate(header):
        cell = table.rows[0].cells[i]
        cell.text = ""
        run = cell.paragraphs[0].add_run(text)
        run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for i, text in enumerate(row):
            cells[i].text = str(text)
    if widths:
        for row in table.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = w
    return table


def build_report(ev, res) -> bytes:
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)

    for text, size in (("DIOCESE OF BAYOMBONG EDUCATIONAL SYSTEM", 12),
                       ("TPAS Form 6 - Student Evaluation of Teachers", 15)):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        r.bold = True
        r.font.size = Pt(size)

    info = [
        ("Teacher", ev["teacher_name"]),
        ("School", ev["school"]),
        ("Level", ev.get("level") or "-"),
        ("Subject", ev.get("subjects") or "-"),
        ("School year", ev["sy"]),
        ("Number of student respondents (all sections)", res["n"]),
        ("Date generated", date.today().strftime("%B %d, %Y")),
    ]
    for label, value in info:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.add_run(f"{label}: ").bold = True
        p.add_run(str(value))

    doc.add_heading("Summary of ratings", level=2)
    rows = [(f"{s['code']}. {s['title'].title()}", _fmt(s["mean"]), s["interpretation"])
            for s in res["sections"]]
    rows.append(("OVERALL MEAN", _fmt(res["overall_mean"]),
                 res["overall_interpretation"]))
    _table(doc, ["Section", "Mean", "Verbal interpretation"], rows)

    doc.add_heading("Item ratings", level=2)
    for sec in res["sections"]:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.add_run(f"{sec['code']}. {sec['title']}").bold = True
        item_rows = [(it["no"], f"The teacher {it['text']}", _fmt(it["mean"]),
                      it["interpretation"])
                     for it in res["items"] if it["section"] == sec["code"]]
        item_rows.append(("", "Section mean", _fmt(sec["mean"]), sec["interpretation"]))
        _table(doc, ["No.", "Item", "Mean", "Interpretation"], item_rows)

    doc.add_heading(form6.COMMENT_HEADING, level=2)
    for field, label in form6.COMMENT_FIELDS:
        p = doc.add_paragraph()
        p.add_run(f"{label}:").bold = True
        comments = res["comments"][field]
        if not comments:
            doc.add_paragraph("(No comments)")
        for text in comments:
            doc.add_paragraph(text, style="List Bullet")

    doc.add_heading("Rating scale and interpretation", level=2)
    legend = [(f"{v} - {label}", f"{lo:.2f} - {hi:.2f}", label)
              for (v, label), (lo, hi, _l) in zip(form6.SCALE, form6.INTERPRETATION)]
    _table(doc, ["Scale", "Range of mean", "Verbal interpretation"], legend)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    note = p.add_run("Confidential. Ratings are pooled across all sections of the subject. "
                     "Neither the students' identities nor their sections are "
                     "disclosed; comments are reproduced verbatim for professional "
                     "development feedback.")
    note.italic = True
    note.font.size = Pt(9)

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()