import os
import tempfile

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

LOGO_PATH = os.path.join(os.path.dirname(__file__), "logo.png")

PRIMARY = colors.HexColor("#1a1a1a")
GRAY_BG = colors.HexColor("#EFEFEF")
LIGHT_GRAY = colors.HexColor("#CCCCCC")


def pesos(amount):
    return f"$ {int(amount):,}".replace(",", ".")


def generate_pdf(data: dict) -> str:
    tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    tmp.close()

    doc = SimpleDocTemplate(
        tmp.name,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=1.5 * cm,
        bottomMargin=2 * cm,
    )

    story = []
    styles = getSampleStyleSheet()

    # ── Estilos ──────────────────────────────────────────────────────────────

    s_company = ParagraphStyle(
        "company",
        fontSize=22,
        fontName="Helvetica-Bold",
        textColor=PRIMARY,
        spaceAfter=2,
    )
    s_subtitle = ParagraphStyle(
        "subtitle",
        fontSize=10,
        fontName="Helvetica",
        textColor=colors.HexColor("#555555"),
        spaceAfter=0,
        leading=13,
    )
    s_contact = ParagraphStyle(
        "contact",
        fontSize=9,
        fontName="Helvetica",
        alignment=TA_RIGHT,
        textColor=PRIMARY,
        leading=14,
    )
    s_label = ParagraphStyle(
        "label",
        fontSize=10,
        fontName="Helvetica-Bold",
        textColor=PRIMARY,
        spaceAfter=2,
    )
    s_ref_title = ParagraphStyle(
        "ref_title",
        fontSize=11,
        fontName="Helvetica-Bold",
        textColor=PRIMARY,
        spaceAfter=6,
        underline=True,
    )
    s_work_item = ParagraphStyle(
        "work_item",
        fontSize=10,
        fontName="Helvetica-Bold",
        textColor=PRIMARY,
        leading=16,
        spaceAfter=2,
    )
    s_cost_label = ParagraphStyle(
        "cost_label",
        fontSize=10,
        fontName="Helvetica",
        textColor=PRIMARY,
    )
    s_cost_value = ParagraphStyle(
        "cost_value",
        fontSize=10,
        fontName="Helvetica",
        alignment=TA_RIGHT,
        textColor=PRIMARY,
    )
    s_total_label = ParagraphStyle(
        "total_label",
        fontSize=14,
        fontName="Helvetica-Bold",
        textColor=PRIMARY,
    )
    s_total_value = ParagraphStyle(
        "total_value",
        fontSize=14,
        fontName="Helvetica-Bold",
        alignment=TA_RIGHT,
        textColor=PRIMARY,
    )

    # ── Header ───────────────────────────────────────────────────────────────

    left_col_width = 10 * cm
    right_col_width = 7 * cm

    if os.path.exists(LOGO_PATH):
        logo = Image(LOGO_PATH, width=5 * cm, height=2 * cm, kind="proportional")
        left_header = logo
    else:
        left_header = [
            Paragraph("NADA IMPOSIBLE S.A", s_company),
            Paragraph("TALLER METALÚRGICO", s_subtitle),
        ]

    contact_paragraph = Paragraph(
        "nadaimposiblesa@gmail.com<br/>"
        "Barrancas del Paraná 1951<br/>"
        "2477- 592988<br/>"
        "Pergamino - Buenos Aires",
        s_contact,
    )

    if isinstance(left_header, list):
        header_data = [[left_header, contact_paragraph]]
    else:
        header_data = [[left_header, contact_paragraph]]

    header_table = Table(header_data, colWidths=[left_col_width, right_col_width])
    header_table.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ])
    )
    story.append(header_table)
    story.append(Spacer(1, 0.3 * cm))
    story.append(HRFlowable(width="100%", thickness=1.2, color=PRIMARY, spaceAfter=6))

    # ── Número y fecha ────────────────────────────────────────────────────────

    s_num = ParagraphStyle("num", fontSize=10, fontName="Helvetica-Bold", textColor=PRIMARY)
    s_date = ParagraphStyle("date", fontSize=10, fontName="Helvetica", alignment=TA_RIGHT, textColor=PRIMARY)

    num_date = Table(
        [[
            Paragraph(f"PRESUPUESTO N°{data['budget_number']:03d}", s_num),
            Paragraph(data["date"], s_date),
        ]],
        colWidths=[left_col_width, right_col_width],
    )
    num_date.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), GRAY_BG),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(num_date)
    story.append(Spacer(1, 0.5 * cm))

    # ── Cliente ───────────────────────────────────────────────────────────────

    story.append(Paragraph(f"Sres.: {data['client']}", s_label))
    if data.get("attention"):
        story.append(Spacer(1, 0.15 * cm))
        story.append(Paragraph(f"ATTO: {data['attention']}", s_label))

    story.append(Spacer(1, 0.4 * cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=LIGHT_GRAY, spaceAfter=10))

    # ── Descripción del trabajo ───────────────────────────────────────────────

    story.append(Paragraph("REFERIDO:", s_ref_title))
    story.append(Spacer(1, 0.2 * cm))

    for line in data["description"].split("\n"):
        line = line.strip()
        if line:
            story.append(Paragraph(line, s_work_item))

    story.append(Spacer(1, 0.8 * cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=LIGHT_GRAY, spaceAfter=8))

    # ── Desglose de costos ────────────────────────────────────────────────────

    cost_rows = [
        [Paragraph("Materiales", s_cost_label), Paragraph(pesos(data["materials"]), s_cost_value)],
        [Paragraph("Mano de obra", s_cost_label), Paragraph(pesos(data["labor"]), s_cost_value)],
        [Paragraph("Ganancia", s_cost_label), Paragraph(pesos(data["profit"]), s_cost_value)],
    ]

    cost_table = Table(cost_rows, colWidths=[left_col_width, right_col_width])
    cost_table.setStyle(
        TableStyle([
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("LINEBELOW", (0, -1), (-1, -1), 0.8, PRIMARY),
        ])
    )
    story.append(cost_table)
    story.append(Spacer(1, 0.3 * cm))

    # ── Total ─────────────────────────────────────────────────────────────────

    total_table = Table(
        [[
            Paragraph("MANO DE OBRA Y MATERIALES", s_total_label),
            Paragraph(pesos(data["total"]), s_total_value),
        ]],
        colWidths=[left_col_width, right_col_width],
    )
    total_table.setStyle(
        TableStyle([
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("LEFTPADDING", (0, 0), (-1, -1), 0),
            ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ])
    )
    story.append(total_table)

    doc.build(story)
    return tmp.name
