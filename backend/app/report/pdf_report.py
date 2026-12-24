"""Inspection-Ready Evidence Report PDF generation using ReportLab."""
from __future__ import annotations

import io
from datetime import datetime, timezone
from html import escape
from typing import Optional

from app.schemas import AnalysisReport

STATUS_COLOURS = {
    "DETECTED": "#1a7f37",
    "MISSING": "#cf222e",
    "REVIEW_REQUIRED": "#9a6700",
    "OCR_UNCERTAIN": "#8250df",
    "NOT_APPLICABLE": "#57606a",
}


class PdfUnavailable(RuntimeError):
    pass


def pdf_available() -> bool:
    try:
        import reportlab  # noqa: F401
    except ImportError:
        return False
    return True


def _t(value: object) -> str:
    """Escape for ReportLab Paragraph markup; base-14 fonts have no rupee glyph."""
    return escape(str(value if value is not None else "")).replace("₹", "Rs.")


def build_pdf(report: AnalysisReport, user: Optional[dict] = None) -> bytes:
    if not pdf_available():
        raise PdfUnavailable("reportlab is not installed (pip install reportlab)")

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    class NumberedCanvas(canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_page_states = []

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            num_pages = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self.draw_page_decorations(num_pages)
                super().showPage()
            super().save()

        def draw_page_decorations(self, page_count):
            self.saveState()
            self.setFont("Helvetica-Bold", 7)
            self.setFillColor(colors.HexColor("#57606a"))
            # Header on later pages
            if self._pageNumber > 1:
                self.drawString(14 * mm, 287 * mm, "Legal Metrology Packaged Commodities — Compliance Screening Report")
                self.setFont("Helvetica", 7)
                self.drawRightString(196 * mm, 287 * mm, f"Scan ID: {report.analysis_id}")
                self.setStrokeColor(colors.HexColor("#d0d7de"))
                self.setLineWidth(0.4)
                self.line(14 * mm, 285 * mm, 196 * mm, 285 * mm)

            # Footer on all pages
            self.setStrokeColor(colors.HexColor("#d0d7de"))
            self.setLineWidth(0.4)
            self.line(14 * mm, 14 * mm, 196 * mm, 14 * mm)
            self.setFont("Helvetica", 6.5)
            self.drawString(14 * mm, 10 * mm, "Confidential Preliminary Compliance Screening · Legal Metrology (Packaged Commodities) Rules, 2011")
            self.setFont("Helvetica-Bold", 7)
            self.drawRightString(196 * mm, 10 * mm, f"Page {self._pageNumber} of {page_count}")
            self.restoreState()

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("RptTitle", parent=styles["Title"], fontSize=16, leading=19, textColor=colors.HexColor("#0f172a"), alignment=0)
    sub_title = ParagraphStyle("SubTitle", parent=styles["Normal"], fontSize=8.5, leading=11, textColor=colors.HexColor("#475569"))
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=10.5, leading=13, textColor=colors.HexColor("#1e293b"), spaceBefore=6, spaceAfter=3)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=8, leading=10, textColor=colors.HexColor("#334155"))
    cell = ParagraphStyle("cell", parent=body, fontSize=7.2, leading=9)
    cell_bold = ParagraphStyle("cell_bold", parent=cell, fontName="Helvetica-Bold")
    badge_style = ParagraphStyle("badge", parent=cell, alignment=1)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=15 * mm,
        bottomMargin=18 * mm,
        title=f"Compliance Screening {report.analysis_id}",
    )

    grid = TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f8fafc")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ])

    report_id = f"RPT-2026-{report.analysis_id.upper()}"
    gen_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    scr_type = getattr(report, "screening_type", "standard")
    scr_type_display = {
        "pre_printing": "Pre-Printing Artwork Screening (Pre-Production Proof)",
        "bulk": "Bulk Consignment Product Screening",
        "standard": "Standard Packaged Commodity Screening",
    }.get(scr_type, "Standard Packaged Commodity Screening")

    # User metadata
    user_name = user.get("name", "Authorized Officer / Screener") if user else "Authorized System Screener"
    user_org = user.get("organization_name", "Legal Metrology Enforcement / Registered Business") if user else "Compliance Verification Division"
    user_role = str(user.get("role", "Screener")).capitalize() if user else "Officer"

    # Product details
    prod_name = "Unnamed Packaged Commodity"
    generic_name = "—"
    if report.packet and report.packet.fields:
        if "product_name" in report.packet.fields and report.packet.fields["product_name"].value:
            prod_name = str(report.packet.fields["product_name"].value)
        if "generic_name" in report.packet.fields and report.packet.fields["generic_name"].value:
            generic_name = str(report.packet.fields["generic_name"].value)

    category = report.facts.facts.get("commodity_category", "General Commodity") if report.facts else "General Commodity"

    story: list = []

    # Title Banner
    story.append(Paragraph("Legal Metrology Packaged Commodities Compliance Screening Report", title_style))
    story.append(Spacer(1, 1 * mm))
    story.append(Paragraph(f"<b>Screening Classification:</b> {scr_type_display} · <b>Report Reference:</b> {report_id}", sub_title))
    story.append(Spacer(1, 3 * mm))

    # Inspection Metadata Block
    meta_table_data = [
        [
            Paragraph("<b>Report ID</b>", cell), Paragraph(_t(report_id), cell),
            Paragraph("<b>Scan Identifier</b>", cell), Paragraph(_t(report.analysis_id), cell),
        ],
        [
            Paragraph("<b>Product Name</b>", cell), Paragraph(_t(prod_name), cell_bold),
            Paragraph("<b>Generic / Common Name</b>", cell), Paragraph(_t(generic_name), cell),
        ],
        [
            Paragraph("<b>Commodity Category</b>", cell), Paragraph(_t(str(category).capitalize()), cell),
            Paragraph("<b>Screening Date</b>", cell), Paragraph(_t(report.created_at), cell),
        ],
        [
            Paragraph("<b>Inspected / Verified By</b>", cell), Paragraph(f"{_t(user_name)} ({_t(user_role)})", cell),
            Paragraph("<b>Entity / Organization</b>", cell), Paragraph(_t(user_org), cell),
        ],
        [
            Paragraph("<b>Ruleset Version</b>", cell), Paragraph(_t(report.rules_version), cell),
            Paragraph("<b>Report Generated</b>", cell), Paragraph(_t(gen_time), cell),
        ],
    ]
    if getattr(report, "batch_id", None):
        meta_table_data.append([
            Paragraph("<b>Batch ID</b>", cell), Paragraph(_t(report.batch_id), cell),
            Paragraph("<b>OCR Engine</b>", cell), Paragraph(_t(report.ocr.engine), cell),
        ])
    if getattr(report, "draft_metadata", None):
        dm = report.draft_metadata
        meta_table_data.append([
            Paragraph("<b>Draft Name</b>", cell), Paragraph(_t(dm.get("draft_name", "—")), cell),
            Paragraph("<b>Label Version</b>", cell), Paragraph(_t(dm.get("label_version", "—")), cell),
        ])

    story.append(Table(meta_table_data, colWidths=[32 * mm, 62 * mm, 32 * mm, 62 * mm], style=grid))
    story.append(Spacer(1, 3 * mm))

    # Summary & Score Section
    counts = report.summary.counts
    order = ["MISSING", "REVIEW_REQUIRED", "OCR_UNCERTAIN", "DETECTED", "NOT_APPLICABLE"]
    score = report.summary.compliance_score
    det = counts.get("DETECTED", 0)
    mis = counts.get("MISSING", 0)
    rev = counts.get("REVIEW_REQUIRED", 0)
    unc = counts.get("OCR_UNCERTAIN", 0)
    app = det + mis + rev + unc

    if score is not None:
        score_colour = "#1a7f37" if score >= 80 else "#9a6700" if score >= 50 else "#cf222e"
        score_badge = f"<font color='{score_colour}'><b>{score}%</b></font>"
    else:
        score_badge = "<font color='#57606a'><b>N/A</b></font>"

    summary_headers = [Paragraph(f"<font color='{STATUS_COLOURS[s]}'><b>{s.replace('_', ' ')}</b></font>", badge_style) for s in order]
    summary_headers.append(Paragraph("<b>COMPLIANCE SCORE</b>", badge_style))
    summary_values = [Paragraph(f"<b>{counts.get(s, 0)}</b>", badge_style) for s in order]
    summary_values.append(Paragraph(score_badge, badge_style))

    story.append(Paragraph("Executive Compliance Summary", h2))
    story.append(Table([summary_headers, summary_values], colWidths=[28 * mm, 32 * mm, 30 * mm, 26 * mm, 32 * mm, 40 * mm], style=grid))
    story.append(Spacer(1, 2 * mm))

    # Smart Image Quality Summary
    sq = getattr(report, "smart_quality", None)
    iq = report.image_quality
    q_status = sq.get("overall_status", iq.quality).upper() if sq else iq.quality.upper()
    q_color = "#1a7f37" if q_status == "GOOD" else "#9a6700" if q_status == "FAIR" else "#cf222e"
    q_issues = ", ".join(sq.get("issues", iq.issues)) if (sq and sq.get("issues")) or iq.issues else "None (Optimal clarity)"
    q_action = sq.get("suggested_action", "Image quality is acceptable for OCR processing.") if sq else "Acceptable."

    story.append(Paragraph("Smart Image Quality Evaluation", h2))
    quality_table = [
        [
            Paragraph("<b>Overall Quality</b>", cell), Paragraph(f"<font color='{q_color}'><b>{q_status}</b></font>", cell),
            Paragraph("<b>Resolution</b>", cell), Paragraph(f"{report.image.width} x {report.image.height} px", cell),
        ],
        [
            Paragraph("<b>Sharpness / Blur Score</b>", cell), Paragraph(f"{iq.blur_score:.1f} (Var. Laplacian)", cell),
            Paragraph("<b>Mean Brightness</b>", cell), Paragraph(f"{iq.brightness:.1f} / 255", cell),
        ],
        [
            Paragraph("<b>Specular Glare Share</b>", cell), Paragraph(f"{iq.glare_fraction * 100:.2f}%", cell),
            Paragraph("<b>Print-to-Edge Contrast</b>", cell), Paragraph(f"{iq.contrast:.1f}", cell),
        ],
        [
            Paragraph("<b>Quality Remarks</b>", cell), Paragraph(_t(q_issues), cell),
            Paragraph("<b>Action Recommendation</b>", cell), Paragraph(_t(q_action), cell),
        ],
    ]
    story.append(Table(quality_table, colWidths=[35 * mm, 59 * mm, 35 * mm, 59 * mm], style=grid))
    story.append(Spacer(1, 3 * mm))

    # Rule-by-rule Screening Results
    story.append(Paragraph("Statutory Rule-by-Rule Compliance Findings", h2))
    r_rows = [[
        Paragraph("<b>Rule & Legal Ref.</b>", cell_bold),
        Paragraph("<b>Mandatory Declaration</b>", cell_bold),
        Paragraph("<b>Status</b>", cell_bold),
        Paragraph("<b>Screening Finding & Evidence</b>", cell_bold),
    ]]

    for r in sorted(report.results, key=lambda x: order.index(x.status)):
        finding_text = f"<b>Finding:</b> {_t(r.reason)}"
        if r.evidence:
            ev_snippet = ", ".join(filter(None, [getattr(e, "text", "") for e in r.evidence]))
            if ev_snippet:
                finding_text += f"<br/><font color='#1e40af'><b>Evidence OCR Text:</b> \"{_t(ev_snippet[:140])}\"</font>"
        if r.other_law_note:
            finding_text += f"<br/><font color='#64748b'><i>Note: {_t(r.other_law_note)}</i></font>"

        r_rows.append([
            Paragraph(f"<b>Rule {r.sub_rule}</b><br/><font color='#64748b' size=6.5>{_t(r.chapter)} · {_t(r.rule_id)}</font>", cell),
            Paragraph(f"<b>{_t(r.title)}</b><br/><font color='#64748b' size=6.5>Field: {_t(r.field or 'declaration')}</font>", cell),
            Paragraph(f"<font color='{STATUS_COLOURS[r.status]}'><b>{_t(r.status.replace('_', ' '))}</b></font>", cell),
            Paragraph(finding_text, cell),
        ])

    story.append(Table(r_rows, colWidths=[30 * mm, 44 * mm, 28 * mm, 86 * mm], style=grid, repeatRows=1))
    story.append(Spacer(1, 3 * mm))

    # Extracted Declaration Fields
    story.append(Paragraph("Structured Declaration Extraction", h2))
    f_rows = [[
        Paragraph("<b>Declaration Field</b>", cell_bold),
        Paragraph("<b>Detected Value</b>", cell_bold),
        Paragraph("<b>OCR Confidence</b>", cell_bold),
        Paragraph("<b>Detection State</b>", cell_bold),
        Paragraph("<b>Extraction Source</b>", cell_bold),
    ]]
    for name, f in report.packet.fields.items():
        if f.value in (None, "", [], {}) or str(f.value).strip().lower() in ("not found", "none", "—", "-"):
            continue
        val_str = ", ".join(map(str, f.value)) if isinstance(f.value, list) else str(f.value)
        state_str = getattr(f, "state", "found").upper()
        state_color = "#1a7f37" if state_str == "FOUND" else "#9a6700"
        f_rows.append([
            Paragraph(_t(name.replace("_", " ").title()), cell),
            Paragraph(_t(val_str[:80]), cell),
            Paragraph(f"{f.confidence:.2f}", cell),
            Paragraph(f"<font color='{state_color}'><b>{state_str}</b></font>", cell),
            Paragraph(_t(f.source), cell),
        ])

    if len(f_rows) > 1:
        story.append(Table(f_rows, colWidths=[42 * mm, 78 * mm, 22 * mm, 26 * mm, 20 * mm], style=grid, repeatRows=1))
    else:
        story.append(Paragraph("<i>No structured declarations detected on package panel.</i>", body))
    story.append(Spacer(1, 3 * mm))

    # Evidence Coordinates & Visual Tracing
    evidence_items = []
    for r in report.results:
        if r.evidence:
            for ev in r.evidence:
                box_str = f"[{', '.join(map(str, [round(b, 1) for b in ev.bbox]))}]" if ev.bbox else "Coordinates not bounded"
                conf_str = f"{ev.confidence:.2f}" if ev.confidence is not None else "—"
                evidence_items.append([
                    Paragraph(f"Rule {r.sub_rule}", cell),
                    Paragraph(_t(r.title), cell),
                    Paragraph(f"\"{_t(ev.text[:60])}\"", cell),
                    Paragraph(conf_str, cell),
                    Paragraph(box_str, cell),
                ])

    if evidence_items:
        story.append(Paragraph("Traceable OCR Evidence Coordinates (Pixel Alignment)", h2))
        ev_header = [[
            Paragraph("<b>Rule</b>", cell_bold),
            Paragraph("<b>Requirement</b>", cell_bold),
            Paragraph("<b>Detected OCR Text</b>", cell_bold),
            Paragraph("<b>Conf.</b>", cell_bold),
            Paragraph("<b>Bounding Box [x0, y0, x1, y1]</b>", cell_bold),
        ]]
        story.append(Table(ev_header + evidence_items, colWidths=[24 * mm, 44 * mm, 58 * mm, 16 * mm, 46 * mm], style=grid, repeatRows=1))
        story.append(Spacer(1, 3 * mm))

    # Reviewer Notes / Remarks
    notes = getattr(report, "reviewer_notes", None)
    if notes:
        story.append(Paragraph("Compliance Reviewer & Inspector Remarks", h2))
        story.append(Table([[Paragraph(_t(notes), body)]], colWidths=[188 * mm], style=grid))
        story.append(Spacer(1, 3 * mm))

    # Legal Disclaimer Block
    story.append(Spacer(1, 2 * mm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#cbd5e1"), spaceAfter=2 * mm))
    story.append(Paragraph("<b>Statutory Screening Notice & Legal Limitation:</b>", cell_bold))
    story.append(Paragraph(
        _t(report.disclaimer) + " " +
        "This electronic report is generated automatically by an AI/OCR-assisted compliance screening tool and serves as "
        "preliminary decision-support. A high screening score does not guarantee statutory immunity from enforcement. "
        "Official compliance determinations remain subject to verification by the Legal Metrology Controller / Inspector under the Act.",
        ParagraphStyle("disc", parent=body, fontSize=6.5, leading=8.5, textColor=colors.HexColor("#64748b")),
    ))

    doc.build(story, canvasmaker=NumberedCanvas)
    return buf.getvalue()
