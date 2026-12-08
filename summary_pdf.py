from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

def make_pdf(report):
    out = BytesIO()
    styles = getSampleStyleSheet()
    story = [Paragraph("FeasibilityAI Oman | Project summary", styles["Title"])]
    def emit(value, prefix=""):
        if isinstance(value, dict):
            for k,v in value.items():
                if k not in ("text","quote","articles","sources","source_ids"):
                    emit(v, prefix + str(k).replace("_"," ") + " / ")
        elif isinstance(value, (list,tuple)):
            for i,v in enumerate(value):
                emit(v, prefix + str(i+1) + " / ")
        elif value is not None:
            story.append(Paragraph(escape(prefix.rstrip(" / ") + ": " + str(value)), styles["BodyText"]))
    for key in ("project","project_definition","capacity","unit","site","route","selected_market","engineering_assessment","assumptions","metrics","verdict","limitations"):
        story.append(Paragraph(escape(key.replace("_"," ").title()),styles["Heading2"]))
        emit(report.get(key))
        story.append(Spacer(1,6))
    SimpleDocTemplate(out).build(story)
    return out.getvalue()
