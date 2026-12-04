from io import BytesIO
import json
from datetime import datetime, timezone
from app.core.time_utils import as_ist

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models.assignment import SurveyAssignment
from app.models.question import QuestionType, SurveyQuestion
from app.models.response import Response, ResponseAnswer
from app.models.survey import Survey


EMERALD_DARK = colors.HexColor("#064e3b")
EMERALD_MID = colors.HexColor("#059669")
EMERALD_LIGHT = colors.HexColor("#ecfdf5")
BORDER_GRAY = colors.HexColor("#d1d5db")


def build_survey_report_pdf(db: Session, survey_id: int) -> bytes:
    """Generate a formatted PDF report for a survey using ReportLab (PDF-only)."""
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise ValueError("Survey not found.")

    assignments = db.query(SurveyAssignment).filter(SurveyAssignment.survey_id == survey_id).all()
    responses = (
        db.query(Response)
        .filter(Response.survey_id == survey_id)
        .order_by(Response.submitted_at.desc())
        .all()
    )
    questions = (
        db.query(SurveyQuestion)
        .filter(SurveyQuestion.survey_id == survey_id)
        .order_by(SurveyQuestion.order_index.asc())
        .all()
    )

    total_resp = len(responses)
    gps_cnt = sum(1 for r in responses if r.visit_latitude is not None and r.visit_longitude is not None)

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Smart Survey Report - {survey.title}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle", parent=styles["Title"], textColor=EMERALD_DARK, fontSize=18, spaceAfter=4
    )
    h2_style = ParagraphStyle(
        "ReportH2", parent=styles["Heading2"], textColor=EMERALD_DARK, fontSize=13, spaceBefore=12, spaceAfter=6
    )
    normal = styles["Normal"]
    small = ParagraphStyle("Small", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#4b5563"))

    story = []
    story.append(Paragraph("Smart Survey & Live Field Survey System", small))
    story.append(Paragraph(f"Survey Report: {survey.title}", title_style))
    story.append(
        Paragraph(
            f"Category: <b>{survey.category}</b> &nbsp;|&nbsp; Target Area: <b>{survey.target_area}</b> "
            f"&nbsp;|&nbsp; Status: <b>{survey.status.value.upper()}</b> &nbsp;|&nbsp; Version: <b>v{survey.version}</b>",
            normal,
        )
    )
    story.append(
        Paragraph(
            f"Generated IST: {as_ist(datetime.now(timezone.utc)).strftime('%Y-%m-%d %H:%M:%S')} &nbsp;|&nbsp; "
            "All respondent data is strictly anonymous.",
            small,
        )
    )
    story.append(Spacer(1, 10))

    # Summary KPIs table
    story.append(Paragraph("1. Executive Summary", h2_style))
    kpi_data = [
        ["Metric", "Value", "Metric", "Value"],
        ["Total Assignments", str(len(assignments)), "Total Responses", str(total_resp)],
        ["GPS-Tagged Visits", str(gps_cnt), "Total Questions", str(len(questions))],
    ]
    kpi_table = Table(kpi_data, colWidths=[45 * mm, 35 * mm, 48 * mm, 35 * mm])
    kpi_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), EMERALD_DARK),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("BACKGROUND", (0, 1), (-1, -1), EMERALD_LIGHT),
            ("GRID", (0, 0), (-1, -1), 0.5, BORDER_GRAY),
            ("PADDING", (0, 0), (-1, -1), 6),
        ])
    )
    story.append(kpi_table)
    story.append(Spacer(1, 10))

    # Question-by-Question Breakdown
    story.append(Paragraph("2. Question Breakdown", h2_style))
    if not questions:
        story.append(Paragraph("No questions configured for this survey.", normal))
    else:
        resp_ids = [r.id for r in responses]
        all_answers = (
            db.query(ResponseAnswer).filter(ResponseAnswer.response_id.in_(resp_ids)).all()
            if resp_ids
            else []
        )

        for idx, q in enumerate(questions, start=1):
            q_answers = [a for a in all_answers if a.question_id == q.id]
            story.append(
                Paragraph(
                    f"<b>Q{idx}. {q.question_text}</b> "
                    f"<font size=8 color='#4b5563'>({q.question_type.value}, {len(q_answers)} answers)</font>",
                    normal,
                )
            )
            if q.question_type in (QuestionType.SINGLE_CHOICE, QuestionType.MULTIPLE_CHOICE, QuestionType.CHECKBOX):
                counts = {opt.id: 0 for opt in q.options}
                for a in q_answers:
                    if a.selected_option_ids:
                        try:
                            sel = json.loads(a.selected_option_ids)
                            for oid in sel:
                                if oid in counts:
                                    counts[oid] += 1
                        except Exception:
                            pass
                opt_rows = [["Option", "Selections"]]
                for opt in q.options:
                    opt_rows.append([opt.option_text, str(counts.get(opt.id, 0))])
                t = Table(opt_rows, colWidths=[130 * mm, 33 * mm])
                t.setStyle(
                    TableStyle([
                        ("BACKGROUND", (0, 0), (-1, 0), EMERALD_MID),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("GRID", (0, 0), (-1, -1), 0.4, BORDER_GRAY),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ])
                )
                story.append(t)
            elif q.question_type == QuestionType.YES_NO:
                yes_c = sum(1 for a in q_answers if a.boolean_value is True)
                no_c = sum(1 for a in q_answers if a.boolean_value is False)
                story.append(Paragraph(f"Yes: <b>{yes_c}</b> &nbsp;|&nbsp; No: <b>{no_c}</b>", small))
            elif q.question_type == QuestionType.NUMBER:
                nums = [a.number_value for a in q_answers if a.number_value is not None]
                avg_n = f"{(sum(nums) / len(nums)):.2f}" if nums else "N/A"
                story.append(Paragraph(f"Responses: {len(nums)} &nbsp;|&nbsp; Average: <b>{avg_n}</b>", small))
            elif q.question_type == QuestionType.RATING:
                rats = [a.rating_value for a in q_answers if a.rating_value is not None]
                avg_r = f"{(sum(rats) / len(rats)):.2f}" if rats else "N/A"
                story.append(Paragraph(f"Responses: {len(rats)} &nbsp;|&nbsp; Average Rating: <b>{avg_r}</b>", small))
            else:
                samples = [a.answer_text for a in q_answers if a.answer_text][:3]
                sample_str = "; ".join(samples) if samples else "No text responses yet."
                story.append(Paragraph(f"Sample anonymous answers: {sample_str}", small))
            story.append(Spacer(1, 6))

    # Recent Anonymous Submissions
    story.append(Paragraph("3. Recent Anonymous Submissions (Latest 15)", h2_style))
    if not responses:
        story.append(Paragraph("No responses recorded yet.", normal))
    else:
        rows = [["Response", "Submitted UTC", "GPS", "Location"]]
        for r in responses[:15]:
            gps_str = (
                f"{r.visit_latitude:.4f}, {r.visit_longitude:.4f}"
                if r.visit_latitude is not None and r.visit_longitude is not None
                else "N/A"
            )
            rows.append([
                f"#{r.response_number}",
                as_ist(r.submitted_at).strftime("%Y-%m-%d %H:%M IST"),
                gps_str,
                (r.location_description or "-")[:50],
            ])
        rt = Table(rows, colWidths=[16 * mm, 38 * mm, 42 * mm, 67 * mm])
        rt.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), EMERALD_DARK),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER_GRAY),
                ("PADDING", (0, 0), (-1, -1), 4),
            ])
        )
        story.append(rt)

    doc.build(story)
    return buf.getvalue()
