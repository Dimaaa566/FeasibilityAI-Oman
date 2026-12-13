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
        import re
        import json
        dot=route.get("bfd","")
        nodes={}
        blocks=[]
        for line in dot.splitlines():
            node=re.match(r'(\w+) \[label=',line)
            if node:
                nodes[node[1]]=json.JSONDecoder().raw_decode(line[node.end():])[0]
        for line in dot.splitlines():
            edge=re.match(r'(\w+) -> (\w+)',line)
            if not edge:
                continue
            stream=re.search(r'label="([^"]+)"',line)
            flow=[nodes[edge[1]],(stream[1]+" " if stream else "")+"→",nodes[edge[2]]]
            blocks.append([Paragraph(escape(item).replace("\n","<br/>"),styles["BodyText"]) for item in flow])
        if not blocks:
            blocks=[[Paragraph(escape(str(row["Stage"])),styles["BodyText"]),"",
                     Paragraph(escape(str(row["Technology"])),styles["BodyText"])] for row in stages]
        diagram=Table(blocks,colWidths=[155,85,155])
        diagram.setStyle(TableStyle([("BACKGROUND",(i,0),(i,-1),colors.HexColor("#dcefed")) for i in (0,2)]
                                   +[("LINEBELOW",(0,0),(-1,-1),1,colors.white)]))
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
