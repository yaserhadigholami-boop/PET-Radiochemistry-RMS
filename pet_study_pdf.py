"""Meeting-ready project-level study plan and progress summary."""
import io
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,KeepTogether
from pet_science_core import STUDY_STAGES

NAVY=colors.HexColor('#17324C');TEAL=colors.HexColor('#087F85');INK=colors.HexColor('#243E55');MUTED=colors.HexColor('#566B7F');LINE=colors.HexColor('#DDE7ED')


def build_study_summary(project,plan,steps,batches):
    buffer=io.BytesIO()
    doc=SimpleDocTemplate(buffer,pagesize=A4,leftMargin=19*mm,rightMargin=19*mm,topMargin=19*mm,bottomMargin=19*mm,title='PET-RMS | Study Design and Progress Summary')
    styles={
      'title':ParagraphStyle('T',fontName='Helvetica-Bold',fontSize=21,leading=26,textColor=NAVY,spaceAfter=10),
      'meta':ParagraphStyle('M',fontName='Helvetica',fontSize=9.5,leading=15,textColor=MUTED,spaceAfter=9),
      'sec':ParagraphStyle('S',fontName='Helvetica-Bold',fontSize=12,leading=16,textColor=NAVY,spaceBefore=12,spaceAfter=6),
      'body':ParagraphStyle('B',fontName='Helvetica',fontSize=10.2,leading=15,textColor=INK,spaceAfter=6),
      'small':ParagraphStyle('SM',fontName='Helvetica',fontSize=8.5,leading=12,textColor=INK),
      'note':ParagraphStyle('N',fontName='Helvetica',fontSize=8,leading=11,textColor=MUTED),
    }
    def p(v,style='body'):
        return Paragraph(escape(str(v)).replace('\n','<br/>'),styles[style])
    story=[p('Study design & progress summary','title'),p(project['title'],'sec'),
           p('PI: '+(project.get('principal_investigator') or 'Not specified')+'     •     Status: '+(project.get('status') or 'Not specified'),'meta')]
    stage_map={x['stage']:x for x in steps}
    done=sum(bool(stage_map.get(stage,{}).get('completed')) for stage in STUDY_STAGES)
    t=Table([[p(f'{done}/{len(STUDY_STAGES)} stages complete','body'),p('Radiochemistry batches: '+str(len(batches)),'body')]],colWidths=[85*mm,85*mm])
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#E7F4F3')),('TOPPADDING',(0,0),(-1,-1),12),('BOTTOMPADDING',(0,0),(-1,-1),9),('LEFTPADDING',(0,0),(-1,-1),12)]))
    story.append(t)
    sections=[('Objective & hypothesis',[('Objective','objective'),('Hypothesis','hypothesis')]),
             ('Experimental design',[('Study model','model'),('Groups / controls','groups'),('Tracer','tracer'),('Activity plan','activity_plan'),('Scan schedule','scan_schedule')]),
             ('Methods & approvals',[('Imaging protocol','imaging_protocol'),('Reconstruction protocol','reconstruction_protocol'),('Analysis plan','analysis_plan'),('Outcome measures','outcome_measures'),('Ethics','ethics_reference'),('Radiation approval','radiation_reference')]),
             ('Summary & next steps',[('Current findings','current_summary'),('Next steps','next_steps'),('Issues / risks','risks'),('Data root','data_root')])]
    for heading,fields in sections:
        supplied=[(label,plan.get(key)) for label,key in fields if plan.get(key)]
        if not supplied:continue
        story.append(p(heading,'sec'))
        for label,value in supplied:
            story.append(KeepTogether([p(label,'small'),p(value)]))
    story.append(p('Experimental completion checklist','sec'))
    check=[]
    for stage in STUDY_STAGES:
        saved=stage_map.get(stage,{})
        check.append([p('DONE' if saved.get('completed') else 'OPEN','small'),p(stage,'small'),p(saved.get('owner') or '—','small'),p(saved.get('completed_on') or '—','small')])
    tb=Table([[p('STATUS','small'),p('WORKFLOW STAGE','small'),p('OWNER','small'),p('DATE','small')]]+check,colWidths=[19*mm,91*mm,39*mm,21*mm],repeatRows=1)
    tb.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#DDEBEF')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F3F7FA')]),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,-1),.25,LINE),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
    story.append(tb)
    have_evidence=[(stage,stage_map[stage]) for stage in STUDY_STAGES if stage in stage_map and (stage_map[stage].get('data_location') or stage_map[stage].get('evidence'))]
    if have_evidence:
        story.append(p('Data and evidence locations','sec'))
        for stage,rec in have_evidence:
            story.append(p(stage,'small'))
            if rec.get('evidence'):story.append(p('Evidence: '+rec['evidence'],'note'))
            if rec.get('data_location'):story.append(p('Location: '+rec['data_location'],'note'))
    if batches:
        story.append(p('Linked Radiochemistry batches','sec'))
        for batch in batches:
            story.append(p(f"{batch['batch_code']} • {batch.get('tracer') or 'Tracer not specified'} • {batch.get('status') or 'Unknown'} • QC: {batch.get('qc_status') or 'Not assessed'}",'small'))
    def footer(c,d):
        c.saveState();w,h=A4
        c.setStrokeColor(LINE);c.line(19*mm,14*mm,w-19*mm,14*mm)
        c.setFillColor(MUTED);c.setFont('Helvetica',8)
        c.drawString(19*mm,9*mm,'PET-RMS | Tracking only; not a regulatory or QC approval')
        c.drawRightString(w-19*mm,9*mm,f'Page {d.page}');c.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return buffer.getvalue()
