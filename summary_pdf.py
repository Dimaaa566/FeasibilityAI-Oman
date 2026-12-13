from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

def make_pdf(report):
    out = BytesIO()
    styles = getSampleStyleSheet()
    story = [Paragraph("FeasibilityAI Oman | Project summary", styles["Title"])]
    route=(report.get("engineering_assessment") or {}).get("selected_route",{})
    stages=route.get("stage_table",[])
    if stages:
        from reportlab.platypus import Table, TableStyle
        from reportlab.lib import colors
        story.append(Paragraph("Block flow diagram · main production stages",styles["Heading2"]))
        blocks=[]
        for stage in stages:
            if blocks:
                blocks.append([Paragraph("&#8595;",styles["BodyText"])])
            caption=escape(str(stage["Stage"]))+" · "+escape(str(stage["Technology"]))
            blocks.append([Paragraph(caption,styles["BodyText"])])
        diagram=Table(blocks,colWidths=[390])
        diagram.setStyle(TableStyle([("BACKGROUND",(0,i),(0,i),colors.HexColor("#dcefed"))
                                     for i in range(0,len(blocks),2)]))
        story.append(diagram)
    def emit(value, prefix=""):
        if isinstance(value, dict):
            for k,v in value.items():
                if k not in ("text","quote","articles","source_ids","bfd","research"):
                    emit(v, prefix + str(k).replace("_"," ") + " / ")
        elif isinstance(value, (list,tuple)):
            for i,v in enumerate(value):
                emit(v, prefix + str(i+1) + " / ")
        elif value is not None:
            story.append(Paragraph(escape(prefix.rstrip(" / ") + ": " + str(value)), styles["BodyText"]))
    for key in ("project","project_definition","capacity","unit","site","route","selected_market","engineering_assessment","assumptions","metrics","scenarios","sensitivity","verdict","limitations"):
        story.append(Paragraph(escape(key.replace("_"," ").title()),styles["Heading2"]))
        emit(report.get(key))
        story.append(Spacer(1,6))
    SimpleDocTemplate(out).build(story)
    return out.getvalue()
