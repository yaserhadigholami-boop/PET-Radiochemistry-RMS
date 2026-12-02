"""PET-RMS Streamlit | portfolio, records, meeting presentation, report exports.
Run: streamlit run pet_rms_streamlit.py
Compatible with original PET-RMS SQLite schema. Never alters original desktop database automatically.
"""
import html
import io
import json
import os
import re
import sqlite3
import uuid
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

from pet_excel_import import load_projects, match_projects, imported_fields, parse_meeting_dates
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from PIL import Image
from pet_science_core import Store
from pet_science_ui import study_page, radiochemistry_page, generator_page, transport_page
from pet_orders_ui import orders_page, transport_archive_page

st.set_page_config(page_title="PET-RMS | PET & Radiochemistry", page_icon=":material/biotech:", layout="wide", initial_sidebar_state="expanded")
BASE=Path(os.environ.get('PET_RMS_STORAGE_DIR', str(Path(__file__).resolve().parent / 'pet_rms_storage'))).expanduser().resolve()
BASE.mkdir(parents=True,exist_ok=True)
DB=Path(os.environ.get('PET_RMS_DB_PATH',str(BASE/'pet_rms_portfolio_v3.sqlite3'))).expanduser().resolve()
DB.parent.mkdir(parents=True,exist_ok=True)
FILES=BASE/'uploads'; FILES.mkdir(parents=True,exist_ok=True)
NAVY='#122846'; TEAL='#0D9488'; BLUE='#4775D1'; PURPLE='#8064C9'; ORANGE='#E7A23B'
STATUS_COLORS={'Active':'#08776F','Pilot':'#315FA6','On Hold':'#975717','Completed':'#6651A4','Cancelled':'#AA3D47','Pending':'#526779','Unknown':'#55697E'}

st.markdown("""<style>
/* High-contrast light-first visual system: readable in dark/light OS settings. */
:root {color-scheme:light;}
[data-testid="stAppViewContainer"], [data-testid="stMain"] {
 background:#F5F8FB !important;color:#21364B !important;
 font-family:Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif !important;
}
[data-testid="stHeader"] {background:rgba(245,248,251,.94)!important;}
[data-testid="stMain"] div[data-testid="stMarkdownContainer"],
[data-testid="stMain"] .stMarkdown,
[data-testid="stMain"] label,
[data-testid="stMain"] [data-testid="stWidgetLabel"],
[data-testid="stMain"] [data-testid="stCaptionContainer"],
[data-testid="stMain"] [data-testid="stText"] {color:#263D54!important;}
[data-testid="stMain"] [data-testid="stCaptionContainer"] {color:#52677C!important;}
[data-testid="stMain"] h1 {font-size:2.15rem!important;line-height:1.2!important;color:#102F4C!important;font-weight:820!important;letter-spacing:-.7px;}
[data-testid="stMain"] h2 {font-size:1.6rem!important;color:#153B55!important;font-weight:780!important;}
[data-testid="stMain"] h3 {font-size:1.22rem!important;color:#1B475C!important;font-weight:750!important;}
[data-testid="stMain"] p, [data-testid="stMain"] li {font-size:1.04rem;line-height:1.52;}
[data-testid="stMain"] label {font-size:.99rem!important;font-weight:620!important;}
[data-testid="stMain"] input, [data-testid="stMain"] textarea,
[data-testid="stMain"] [data-baseweb="select"] > div,
[data-testid="stMain"] [data-baseweb="input"] > div,
[data-testid="stMain"] [data-baseweb="textarea"] > div {background:#FFFFFF!important;color:#1D344B!important;border-color:#CBD7E4!important;}
[data-testid="stMain"] input::placeholder, [data-testid="stMain"] textarea::placeholder {color:#718398!important;opacity:1!important;}
[data-testid="stMain"] [data-baseweb="select"] span, [data-testid="stMain"] [data-baseweb="select"] div,
[data-testid="stMain"] [data-baseweb="input"] input,
[data-testid="stMain"] [data-baseweb="textarea"] textarea {color:#1D344B!important;}
[data-testid="stMain"] [role="tab"] {font-size:1.05rem!important;font-weight:750!important;color:#37546C!important;background:#EAF1F7!important;border-radius:9px 9px 0 0!important;padding:12px 19px!important;}
[data-testid="stMain"] [role="tab"][aria-selected="true"]{color:#075F66!important;background:#D5EEEB!important;border-bottom:3px solid #087F85!important;}
[data-testid="stMain"] [role="tab"] p {color:inherit!important;}
[data-testid="stMain"] [data-testid="stMetric"] {background:#FFF!important;border:1px solid #D8E4EE;border-radius:15px;padding:17px 20px;box-shadow:0 4px 16px #16314D0C;}
[data-testid="stMain"] [data-testid="stMetricValue"] {color:#102F4C!important;font-size:2.05rem!important;font-weight:820!important;}
[data-testid="stMain"] [data-testid="stMetricLabel"] {color:#3D596E!important;font-weight:700!important;}
[data-testid="stMain"] [data-testid="stAlert"] {border-radius:10px;}
[data-testid="stMain"] [data-testid="stDataFrame"], [data-testid="stMain"] [data-testid="stExpander"] {border:1px solid #D9E3EE!important;border-radius:12px!important;background:#FFFFFF!important;}
[data-testid="stMain"] button[kind="primary"]{background:#087F85!important;color:#FFFFFF!important;border:1px solid #087F85!important;}
[data-testid="stMain"] button[kind="secondary"] {background:#FFF!important;color:#173A52!important;border:1px solid #BCD0DD!important;}
[data-testid="stMain"] button[kind="secondary"] p {color:#173A52!important;}
[data-testid="stMain"] button[kind="primary"] p {color:white!important;}
[data-testid="stSidebar"] {background:linear-gradient(165deg,#102A43,#153D55)!important;}
[data-testid="stSidebar"] h1,[data-testid="stSidebar"] h2,[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] p,[data-testid="stSidebar"] small,[data-testid="stSidebar"] label,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {color:#EBF5FA!important;}
[data-testid="stSidebar"] button {width:100%;min-height:46px!important;text-align:left!important;justify-content:flex-start!important;border-radius:10px!important;border:1px solid #4A6681!important;background:#183B54!important;color:#F7FCFF!important;font-size:1rem!important;font-weight:650!important;}
[data-testid="stSidebar"] button[kind="primary"] {background:#D8F3F0!important;border-color:#D8F3F0!important;color:#0C4B54!important;}
[data-testid="stSidebar"] button[kind="primary"] p, [data-testid="stSidebar"] button[kind="primary"] span {color:#0C4B54!important;}
[data-testid="stSidebar"] button[kind="secondary"] p, [data-testid="stSidebar"] button[kind="secondary"] span {color:#F7FCFF!important;}
[data-testid="stSidebar"] button:hover{background:#28516A!important;}
.hero{padding:28px 34px;border-radius:19px;background:linear-gradient(118deg,#102C47 0%,#0C6770 100%);margin:3px 0 22px;box-shadow:0 10px 25px #1E456020;}
.hero h1,.hero h1 * {color:#FFFFFF!important;margin:0 0 8px!important;}
.hero p {color:#E2F6F5!important;}
.projectcard{background:#FFF;border:1px solid #D7E2EC;border-left:5px solid var(--accent,#087F85);border-radius:13px;padding:19px 21px;margin:10px 0;box-shadow:0 4px 14px #1734540B;min-height:157px;}
.projectcard h3 {margin:0 0 8px!important;font-size:1.18rem!important;color:#14364F!important;}
.projectcard p {margin:4px 0!important;color:#40576D!important;font-size:.96rem!important;}
.pill{display:inline-block;border-radius:20px;padding:4px 11px;color:#FFF!important;font-size:.83rem;font-weight:790;margin-top:7px;}
.reportpanel{background:#FFF;border-radius:16px;border:1px solid #D9E4EF;padding:22px;margin:10px 0;box-shadow:0 4px 15px #1734540A;}
.smallnote{font-size:.9rem;color:#52677D;}

/* ==============================================================
   PET-RMS accessibility pass - light and dark OS/browser settings
   Dark text on light surfaces; light text only on dark surfaces.
   Applies to EVERY page because it is loaded before navigation.
   ============================================================== */
html, body, [data-testid="stApp"], [data-testid="stAppViewContainer"],
[data-testid="stMain"], [data-testid="stMainBlockContainer"] {
    color-scheme: light !important;
    background-color: #F5F8FB !important;
    color: #1B3147 !important;
}
[data-testid="stMain"] :is(p,li,label,strong,b,small),
[data-testid="stMain"] [data-testid="stWidgetLabel"] :is(p,span),
[data-testid="stMain"] [data-testid="stMarkdownContainer"] > p {
    color: #1B3147 !important;
}
[data-testid="stMain"] [data-testid="stCaptionContainer"],
[data-testid="stMain"] [data-testid="stCaptionContainer"] p,
[data-testid="stMain"] .stCaption {
    color: #435C72 !important;
}
[data-testid="stMain"] a { color:#075D86!important; text-decoration-thickness:1.5px; }
[data-testid="stMain"] :is(input,textarea),
[data-testid="stMain"] :is(input,textarea):disabled,
[data-testid="stMain"] [data-baseweb="select"] > div,
[data-testid="stMain"] [data-baseweb="input"] > div,
[data-testid="stMain"] [data-baseweb="textarea"] > div,
[data-testid="stMain"] [data-baseweb="datepicker"] input,
[data-testid="stMain"] [data-baseweb="base-input"] {
    background:#FFFFFF!important;
    color:#172F44!important;
    -webkit-text-fill-color:#172F44!important;
    border-color:#9DB4C8!important;
}
[data-testid="stMain"] input::placeholder,
[data-testid="stMain"] textarea::placeholder {color:#566D82!important;-webkit-text-fill-color:#566D82!important;opacity:1!important;}
[data-testid="stMain"] [data-baseweb="select"] :is(span,div),
[data-testid="stMain"] [data-baseweb="input"] :is(span,div),
[data-testid="stMain"] [data-baseweb="textarea"] :is(span,div) {
    color:#172F44!important;
}
[data-testid="stMain"] [data-baseweb="tag"] {background-color:#D8ECEA!important;}
[data-testid="stMain"] [data-baseweb="tag"] span {color:#114D54!important;}
[data-baseweb="popover"], [data-baseweb="popover"] [role="listbox"],
[data-baseweb="popover"] [role="option"], [data-baseweb="menu"],
[role="listbox"], [role="option"] {
    color-scheme:light!important;
    background-color:#FFFFFF!important;
    color:#1C3347!important;
}
[data-baseweb="popover"] [role="option"]:hover,
[data-baseweb="popover"] [aria-selected="true"],
[role="option"][aria-selected="true"] {
    background-color:#DCEEEB!important;
    color:#0E4A53!important;
}
[data-baseweb="popover"] :is(span,div,p),
[role="listbox"] :is(span,div,p) {color:#1C3347!important;}
[data-testid="stMain"] [data-baseweb="tab-list"] [role="tab"],
[data-testid="stMain"] [role="tab"] {
    background:#E3EDF5!important;
    color:#28485D!important;
    border:1px solid #C9DAE7!important;
    border-bottom:3px solid #A3BDCC!important;
    font-weight:750!important;
    line-height:1.3!important;
}
[data-testid="stMain"] [role="tab"][aria-selected="true"] {
    background:#D7F0EE!important;
    color:#07575C!important;
    border-bottom:4px solid #087F85!important;
}
[data-testid="stMain"] [role="tab"] :is(p,span,svg) {color:inherit!important;fill:currentColor;}
[data-testid="stMain"] button[kind="primary"],
[data-testid="stMain"] [data-testid="stBaseButton-primary"] {
    background:#096A70!important;
    color:#FFFFFF!important;
    border:1px solid #075C62!important;
}
[data-testid="stMain"] button[kind="primary"] :is(p,span,svg),
[data-testid="stMain"] [data-testid="stBaseButton-primary"] :is(p,span,svg) {
    color:#FFFFFF!important; fill:currentColor;
}
[data-testid="stMain"] button[kind="secondary"],
[data-testid="stMain"] [data-testid="stBaseButton-secondary"],
[data-testid="stMain"] [data-testid="stDownloadButton"] button[kind="secondary"] {
    background:#FFFFFF!important;
    color:#143C53!important;
    border:1px solid #97B2C5!important;
}
[data-testid="stMain"] button[kind="secondary"] :is(p,span,svg),
[data-testid="stMain"] [data-testid="stBaseButton-secondary"] :is(p,span,svg) {
    color:#143C53!important;fill:currentColor;
}
[data-testid="stMain"] :is(button,input,textarea,[role="combobox"]):focus-visible,
[data-testid="stSidebar"] button:focus-visible {
    outline:3px solid #E18B14!important;
    outline-offset:2px!important;
}
[data-testid="stMain"] [data-testid="stForm"],
[data-testid="stMain"] [data-testid="stExpander"],
[data-testid="stMain"] [data-testid="stDataFrame"],
[data-testid="stMain"] [data-testid="stFileUploader"] {
    background:#FFFFFF!important;
    color:#1A3148!important;
    border-color:#C7D7E4!important;
}
[data-testid="stMain"] [data-testid="stMetric"] :is(p,span,div) {color:#233D52!important;}
[data-testid="stMain"] [data-testid="stMetricValue"] :is(p,span,div) {color:#102F4C!important;}
[data-testid="stMain"] [data-testid="stAlert"] :is(p,span,strong,li) {color:#1B3147!important;}
[data-testid="stMain"] [data-testid="stCodeBlock"],
[data-testid="stMain"] pre {background:#E8F0F7!important;color:#17334C!important;}
[data-testid="stMain"] .hero,
[data-testid="stMain"] .hero :is(h1,h2,h3,p,span,strong,b,small) {
    color:#FFFFFF!important;
}
[data-testid="stMain"] .hero p {color:#E9F9FA!important;}
[data-testid="stMain"] .pill,
[data-testid="stMain"] .pill * {color:#FFFFFF!important;}
[data-testid="stMain"] .projectcard :is(h3,p,span,b,strong),
[data-testid="stMain"] .reportpanel :is(h3,p,span,b,strong) {color:#243D51!important;}
[data-testid="stSidebar"], [data-testid="stSidebar"] > div {
    background:#102A43!important;
    color:#F5FAFE!important;
}
[data-testid="stSidebar"] :is(h1,h2,h3,p,small,label,strong,span),
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] * {color:#F5FAFE!important;}
[data-testid="stSidebar"] button[kind="secondary"],
[data-testid="stSidebar"] button[kind="secondary"] :is(p,span,svg) {
    background:#193E58!important;color:#FFFFFF!important;
    border-color:#66839D!important;
}
[data-testid="stSidebar"] button[kind="primary"],
[data-testid="stSidebar"] button[kind="primary"] :is(p,span,svg) {
    background:#D6F2EF!important;color:#0D4853!important;
    border-color:#B9E6E2!important;
}
[data-testid="stSidebar"] input,
[data-testid="stSidebar"] [data-baseweb="select"] > div {
    background:#FFFFFF!important;color:#172F44!important;
    -webkit-text-fill-color:#172F44!important;
}
[data-testid="stSidebar"] button:disabled,
[data-testid="stMain"] button:disabled {opacity:.72!important;}
</style>""",unsafe_allow_html=True)

SCHEMA='''
CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY,title TEXT NOT NULL,principal_investigator TEXT,affiliation TEXT,disease_condition TEXT,research_question TEXT,molecular_target TEXT,radiotracer TEXT,supplier TEXT,funded TEXT,status TEXT DEFAULT 'Active',notes TEXT,collaborators TEXT,modality TEXT,funding TEXT,progress INTEGER DEFAULT 0,start_date DATE,target_date DATE,description TEXT,created_at DATETIME);
CREATE TABLE IF NOT EXISTS meetings(id INTEGER PRIMARY KEY,meeting_date DATE,meeting_type TEXT,title TEXT NOT NULL,project_id INTEGER,attendees TEXT,notes TEXT,decisions TEXT,action_items TEXT,next_meeting DATE,created_at DATETIME);
CREATE TABLE IF NOT EXISTS progress_updates(id INTEGER PRIMARY KEY,project_id INTEGER,update_date DATE,author TEXT,activity TEXT,results TEXT,issues TEXT,next_steps TEXT);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,project_id INTEGER,title TEXT NOT NULL,assigned_to TEXT,status TEXT,priority TEXT,due_date DATE,notes TEXT);
CREATE TABLE IF NOT EXISTS milestones(id INTEGER PRIMARY KEY,project_id INTEGER,title TEXT NOT NULL,due_date DATE,status TEXT,notes TEXT);
CREATE TABLE IF NOT EXISTS experiments(id INTEGER PRIMARY KEY,project_id INTEGER,title TEXT NOT NULL,experiment_date DATE,modality TEXT,status TEXT,notes TEXT);
CREATE TABLE IF NOT EXISTS collaborators(id INTEGER PRIMARY KEY,name TEXT NOT NULL,organisation TEXT,email TEXT,role TEXT,notes TEXT);
CREATE TABLE IF NOT EXISTS publications(id INTEGER PRIMARY KEY,project_id INTEGER,title TEXT NOT NULL,authors TEXT,journal TEXT,year INTEGER,status TEXT,doi TEXT);
CREATE TABLE IF NOT EXISTS data_links(id INTEGER PRIMARY KEY,project_id INTEGER,title TEXT NOT NULL,data_type TEXT,location TEXT,description TEXT);
CREATE TABLE IF NOT EXISTS archived_documents(id INTEGER PRIMARY KEY,project_id INTEGER,title TEXT NOT NULL,category TEXT NOT NULL,reference_number TEXT,document_date DATE,expiry_date DATE,original_filename TEXT,archive_path TEXT NOT NULL,notes TEXT,uploaded_at DATETIME);
CREATE TABLE IF NOT EXISTS weekly_summaries(id INTEGER PRIMARY KEY,week_start DATE NOT NULL,week_end DATE NOT NULL,title TEXT NOT NULL,content TEXT NOT NULL,created_at DATETIME);
CREATE TABLE IF NOT EXISTS weekly_report_images(id INTEGER PRIMARY KEY,week_start DATE NOT NULL,title TEXT NOT NULL,caption TEXT,original_filename TEXT,image_path TEXT NOT NULL,uploaded_at DATETIME);
'''

def connect():
    c=sqlite3.connect(str(DB),timeout=20)
    c.row_factory=sqlite3.Row
    c.execute('PRAGMA busy_timeout=20000')
    return c

def init_db():
    with connect() as c:
        c.executescript(SCHEMA)
        if c.execute('SELECT count(*) FROM projects').fetchone()[0]==0:
            seed_file=Path(__file__).resolve().parent/'pet_seed_projects.json'
            if seed_file.exists():
                seed=json.loads(seed_file.read_text(encoding='utf-8'))
                for p in seed:
                    c.execute('''INSERT INTO projects(title,principal_investigator,affiliation,disease_condition,research_question,molecular_target,radiotracer,supplier,funded,status,notes,funding,modality,progress,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(
                    p.get('disease') or p['pi'],p['pi'],p.get('aff'),p.get('disease'),p.get('question'),p.get('target'),p.get('tracer'),p.get('supplier'),p.get('funded'),p.get('status'),p.get('notes'),p.get('funded'),'PET',0,datetime.now().isoformat()))
                # Seed historical meetings with dates; never treat these as current-week activities.
                for p in seed:
                    project=c.execute('SELECT id FROM projects WHERE principal_investigator=? AND research_question=? AND disease_condition=?', (p['pi'],p.get('question') or '',p.get('disease') or '')).fetchone()
                    if project:
                        for ds,tm in p.get('meetings',[]):
                            try: dt=datetime.strptime(ds,'%d/%m/%Y').date().isoformat()
                            except ValueError:continue
                            c.execute('INSERT INTO meetings(meeting_date,meeting_type,title,project_id,attendees,notes,created_at) VALUES(?,?,?,?,?,?,?)', (dt,'Project meeting','Project meeting — '+(p.get('disease') or p['pi']),project['id'],p['pi'],'Historical meeting imported. Original time: '+(tm or 'Not specified'),datetime.now().isoformat()))

def rows(table,where='',params=(),order='id DESC'):
    with connect() as c:
        return [dict(r) for r in c.execute(f'SELECT * FROM {table} '+('WHERE '+where if where else '')+f' ORDER BY {order}',params).fetchall()]

def insert(table,values):
    cols=list(values)
    with connect() as c:c.execute(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})",tuple(values.values()))

def update(table,ident,values):
    with connect() as c:c.execute(f"UPDATE {table} SET {','.join(k+'=?' for k in values)} WHERE id=?",tuple(values.values())+(ident,))

def delete(table,ident):
    with connect() as c:c.execute(f'DELETE FROM {table} WHERE id=?',(ident,))

def df(records):
    return pd.DataFrame(records)

def esc(value):return html.escape(str(value or ''))

def select_project(label='Project',key=None,allow_none=False):
    choices=rows('projects',order='title COLLATE NOCASE')
    opts=([('Not linked',None)] if allow_none else [])+[(p['title'],p['id']) for p in choices]
    selected=st.selectbox(label,range(len(opts)),format_func=lambda i:opts[i][0],key=key)
    return opts[selected][1] if opts else None

def project_names():return {p['id']:p['title'] for p in rows('projects')}

def status_chart(ps,compact=False):
    counts=Counter((p.get('status') or 'Unknown') for p in ps)
    labels=[s for s in STATUS_COLORS if counts.get(s)]
    if not labels:return
    fig=go.Figure(go.Pie(labels=labels,values=[counts[s] for s in labels],hole=.7,marker=dict(colors=[STATUS_COLORS[s] for s in labels]),textinfo='label+percent',textposition='outside',sort=False))
    fig.update_layout(height=310 if compact else 380,margin=dict(l=5,r=5,t=5,b=5),showlegend=False,paper_bgcolor='rgba(0,0,0,0)',font=dict(size=13,color='#28445D'),annotations=[dict(text=f'<b>{len(ps)}</b><br>projects',x=.5,y=.5,showarrow=False,font=dict(size=19,color=NAVY))])
    st.plotly_chart(fig,use_container_width=True,config={'displayModeBar':False})

def funding_chart(ps):
    ct=Counter((p.get('funded') or 'Unknown') for p in ps)
    order=sorted(ct,key=lambda x:(-ct[x],x))
    fig=go.Figure(go.Bar(x=[ct[x] for x in order],y=order,orientation='h',marker_color=[TEAL,BLUE,PURPLE,ORANGE,'#91A8BC','#9DA8B6'][:len(order)],text=[ct[x] for x in order],textposition='outside'))
    fig.update_layout(height=340,margin=dict(l=5,r=35,t=10,b=15),xaxis=dict(showgrid=False,visible=False),yaxis=dict(autorange='reversed'),paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)')
    st.plotly_chart(fig,use_container_width=True,config={'displayModeBar':False})

def kpis(ps,tasks,updates=None,experiments=None):
    today=date.today().isoformat()
    active=sum(p.get('status')=='Active' for p in ps)
    onhold=sum(p.get('status')=='On Hold' for p in ps)
    opened=[t for t in tasks if t.get('status') not in ('Completed','Cancelled')]
    overdue=sum(bool(t.get('due_date')) and t['due_date']<today for t in opened)
    metrics=[('Total projects',len(ps)),('Active',active),('On hold',onhold),('Open tasks',len(opened)),('Overdue',overdue)]
    cols=st.columns(5)
    for c,(label,val) in zip(cols,metrics):c.metric(label,val)

def project_card(p):
    status=p.get('status') or 'Unknown'; color=STATUS_COLORS.get(status,'#A5B5C5')
    progress=p.get('progress') or 0
    progress_txt=f'{progress}%' if int(progress)>0 else 'Not recorded'
    st.markdown(f'''<div class="projectcard" style="--accent:{color}"><h3>{esc(p['title'])}</h3>
        <p><b>PI:</b> {esc(p.get('principal_investigator') or 'Not specified')}</p>
        <p><b>Tracer:</b> {esc(p.get('radiotracer') or 'Not specified')}</p>
        <p><b>Funding:</b> {esc(p.get('funded') or 'Not specified')} &nbsp; · &nbsp; <b>Progress:</b> {progress_txt}</p>
        <span class="pill" style="background:{color}">{esc(status)}</span></div>''',unsafe_allow_html=True)

def date_field(label,value,key):
    try: default=date.fromisoformat(value) if value else date.today()
    except ValueError:default=date.today()
    return st.date_input(label,value=default,key=key).isoformat()

FIELDS={
    'Progress updates':('progress_updates', [('project_id','project'),('update_date','date'),('author','text'),('activity','long'),('results','long'),('issues','long'),('next_steps','long')]),
    'Experiments':('experiments',[('project_id','project'),('experiment_date','date'),('title','text'),('modality','text'),('status','experiment_status'),('notes','long')]),
    'Meetings':('meetings',[('meeting_date','date'),('meeting_type','meeting_type'),('title','text'),('project_id','optional_project'),('attendees','long'),('notes','long'),('decisions','long'),('action_items','long'),('next_meeting','optional_date')]),
    'Tasks':('tasks',[('project_id','project'),('title','text'),('assigned_to','text'),('status','task_status'),('priority','priority'),('due_date','date'),('notes','long')]),
    'Milestones':('milestones',[('project_id','project'),('title','text'),('due_date','date'),('status','milestone_status'),('notes','long')]),
    'Publications':('publications',[('project_id','optional_project'),('title','text'),('authors','long'),('journal','text'),('year','year'),('status','publication_status'),('doi','text')]),
    'Data registry':('data_links',[('project_id','project'),('title','text'),('data_type','data_type'),('location','long'),('description','long')]),
    'Collaborators':('collaborators',[('name','text'),('organisation','text'),('email','text'),('role','text'),('notes','long')])
}
OPTIONS={
 'task_status':['Not started','In progress','Blocked','Completed','Cancelled'],
 'experiment_status':['Planned','In progress','Completed','On hold','Cancelled'],
 'milestone_status':['Pending','In progress','Completed','Delayed'],
 'publication_status':['Idea','In preparation','Submitted','Under review','Accepted','Published'],
 'meeting_type':['Weekly','Monthly','Project meeting','Other'],
 'priority':['Low','Medium','High','Critical'],
 'data_type':['PET','CT','MRI','SPECT','Radiochemistry','Dosimetry','Histology','Other']
}

def edit_form(table,fields,existing=None):
    old=existing or {}; values={}; idpart=str(old.get('id','new'))
    with st.form(f'{table}_{idpart}'):
        for key,kind in fields:
            label=key.replace('_',' ').title(); val=old.get(key)
            widgetkey=f'{table}_{idpart}_{key}'
            if kind in ('project','optional_project'):
                options=rows('projects',order='title COLLATE NOCASE')
                labels=([('Not linked',None)] if kind=='optional_project' else [])+[(p['title'],p['id']) for p in options]
                if not labels: st.warning('Add a project first.');return None
                idx=next((i for i,(_,pid) in enumerate(labels) if pid==val),0)
                choice=st.selectbox(label,range(len(labels)),index=idx,format_func=lambda i:labels[i][0],key=widgetkey)
                values[key]=labels[choice][1]
            elif kind=='date':values[key]=date_field(label,val,widgetkey)
            elif kind=='optional_date':
                use=st.checkbox('Set '+label,value=bool(val),key=widgetkey+'_flag')
                values[key]=date_field(label,val,widgetkey) if use else None
            elif kind=='long':values[key]=st.text_area(label,value=val or '',key=widgetkey,height=105)
            elif kind=='year':values[key]=st.number_input(label,min_value=1900,max_value=2100,value=int(val or date.today().year),key=widgetkey)
            elif kind in OPTIONS:
                choices=OPTIONS[kind]; values[key]=st.selectbox(label,choices,index=choices.index(val) if val in choices else 0,key=widgetkey)
            else:values[key]=st.text_input(label,value=str(val or ''),key=widgetkey)
        submit=st.form_submit_button('Save record',type='primary',use_container_width=True)
    if submit:
        required='title' if 'title' in values else ('name' if 'name' in values else 'activity')
        if required in values and not str(values[required]).strip():st.error(f'{required.title()} is required.');return None
        if existing:update(table,old['id'],values)
        else:insert(table,values)
        st.success('Saved successfully.');st.rerun()
    return values

def record_section(name):
    table,fields=FIELDS[name]
    st.subheader(name)
    data=rows(table)
    projectmap=project_names()
    frame=df(data)
    if not frame.empty:
        if 'project_id' in frame:frame['project']=frame['project_id'].map(projectmap).fillna('Not linked')
        cols=[x for x,_ in fields if x not in ('project_id','notes','description','results','issues','next_steps','action_items','attendees','location')]
        if 'project_id' in frame: cols.insert(0,'project')
        st.dataframe(frame[[c for c in cols if c in frame]],hide_index=True,use_container_width=True,height=min(450,80+len(frame)*36))
    else:st.info('No records yet. Use Add record to enter the first one.')
    a,b=st.tabs(['Add record','Edit / delete'])
    with a:edit_form(table,fields)
    with b:
        if data:
            which=st.selectbox('Choose record',range(len(data)),format_func=lambda i:f"{data[i].get('title') or data[i].get('name') or data[i].get('activity') or name} (#{data[i]['id']})",key=f'{table}_choose')
            edit_form(table,fields,data[which])
            with st.expander('Delete this record'):
                if st.checkbox('I confirm this record should be deleted',key=f'{table}_confirm'):
                    if st.button('Delete permanently',key=f'{table}_delete'):
                        delete(table,data[which]['id']);st.rerun()

def file_save(upload,folder):
    ext=Path(upload.name).suffix.lower()
    safe=(FILES/folder).resolve();safe.mkdir(parents=True,exist_ok=True)
    path=safe/(uuid.uuid4().hex+ext)
    # Streamlit max upload size applies; saving uses server-side directory.
    path.write_bytes(upload.getvalue())
    return str(path)

def weekly_data(start):
    end=start+timedelta(days=6);a=start.isoformat();b=end.isoformat()
    projects=rows('projects',order='title COLLATE NOCASE')
    return dict(start=start,end=end,projects=projects,
        updates=rows('progress_updates','update_date BETWEEN ? AND ?',(a,b),'update_date,id'),
        experiments=rows('experiments','experiment_date BETWEEN ? AND ?',(a,b),'experiment_date,id'),
        meetings=rows('meetings','meeting_date BETWEEN ? AND ?',(a,b),'meeting_date,id'),
        documents=rows('archived_documents','substr(uploaded_at,1,10) BETWEEN ? AND ?',(a,b),'uploaded_at,id'),
        tasks_due=rows('tasks','due_date BETWEEN ? AND ?',(a,b),'due_date,id'),
        open_tasks=rows('tasks',"coalesce(status,'') NOT IN ('Completed','Cancelled')",(),'due_date,id'),
        milestones_due=rows('milestones','due_date BETWEEN ? AND ?',(a,b),'due_date,id'),
        upcoming=rows('milestones',"due_date > ? AND due_date <= ? AND coalesce(status,'') != 'Completed'",(b,(end+timedelta(days=30)).isoformat()),'due_date,id'),
        publications=rows('publications'),datasets=rows('data_links'),
        images=rows('weekly_report_images','week_start=?',(a,),'uploaded_at,id'),
        radiochem_batches=[batch for batch in science_store.records('radiochem_batches') if batch.get('scheduled_date') and a <= batch['scheduled_date'] <= b],
        ga68_elutions=[e for e in science_store.records('ga68_elutions') if e.get('elution_at') and a <= e['elution_at'][:10] <= b],
        transport_requests=[r for r in science_store.records('transport_records') if r.get('transport_date') and a <= r['transport_date'] <= b],
        activity_orders=[o for o in science_store.records('activity_orders') if (o.get('order_date') and a <= o['order_date'] <= b) or (o.get('requested_delivery_at') and a <= o['requested_delivery_at'][:10] <= b)])

def report_text(d):
    projects=d['projects'];mapname={p['id']:p['title'] for p in projects}
    pname=lambda id:mapname.get(id,'Not linked')
    lines=[f"PET RESEARCH PORTFOLIO | WEEKLY MEETING REPORT",f"Reporting period: {d['start']:%d %B %Y} to {d['end']:%d %B %Y}",'',
           '1. WEEKLY SNAPSHOT',f"Projects: {len(projects)} | Active: {sum(p.get('status')=='Active' for p in projects)} | On hold: {sum(p.get('status')=='On Hold' for p in projects)}",
           f"Progress updates: {len(d['updates'])} | Experiments: {len(d['experiments'])} | Meetings: {len(d['meetings'])} | Open tasks: {len(d['open_tasks'])}",
           f"Radiochemistry batches scheduled: {len(d['radiochem_batches'])} | Ga-68 generator elutions: {len(d['ga68_elutions'])} | Transport requests: {len(d['transport_requests'])} | Activity orders: {len(d['activity_orders'])}",'',
           '2. CURRENT PROJECT PORTFOLIO']
    for p in projects:
        if p.get('status') in ('Active','Pilot','On Hold'):
            prog=str(p.get('progress') or 0)+'%' if p.get('progress') else 'Not recorded'
            lines.append(f"• {p['title']} | PI: {p.get('principal_investigator') or 'Not specified'} | {p.get('status')} | Progress: {prog}")
    groups=[('3. PROGRESS UPDATES THIS WEEK','updates','activity','update_date'),('4. EXPERIMENTS THIS WEEK','experiments','title','experiment_date'),('5. MEETINGS AND DECISIONS','meetings','title','meeting_date'),('6. TASKS DUE THIS WEEK','tasks_due','title','due_date'),('7. OPEN TASKS — CURRENT SNAPSHOT','open_tasks','title','due_date'),('8. MILESTONES DUE','milestones_due','title','due_date'),('9. UPCOMING MILESTONES — NEXT 30 DAYS','upcoming','title','due_date'),('10. ARCHIVED DOCUMENTS THIS WEEK','documents','title','document_date'),('11. PUBLICATIONS — PORTFOLIO REGISTER','publications','title','year'),('12. DATASETS — PORTFOLIO REGISTER','datasets','title','data_type')]
    for heading,key,textkey,datekey in groups:
        lines.extend(['',heading]);items=d[key]
        if not items:lines.append('No records entered.')
        for r in items:
            lines.append(f"• {r.get(textkey) or '(untitled)'} | {r.get(datekey) or 'Date not recorded'} | {pname(r.get('project_id')) if 'project_id' in r else ''}")
            for field in ('results','issues','next_steps','decisions','action_items','notes'):
                if r.get(field):lines.append('  '+field.replace('_',' ').title()+': '+r[field])
    lines.extend(['','ACTIVITY ORDERS — ORDERED OR DUE FOR DELIVERY THIS WEEK'])
    for o in d['activity_orders']:
        lines.append(f"• {o['order_reference']} | {o.get('company') or ''} | {o.get('radionuclide') or ''} | {o.get('activity_mbq') or ''} MBq | Delivery: {o.get('requested_delivery_at') or ''} | Status: {o.get('status') or ''}")
    if not d['activity_orders']:lines.append('No activity orders entered for this period.')
    lines.extend(['','13. DISCUSSION POINTS','• Main findings and project decisions','• Risks, ethics and radiation safety matters','• Facility resources and cross-project needs','','14. ACTIONS FROM THIS MEETING','Decision:','Action / Owner / Due date:'])
    return '\n'.join(lines)

def activity_panel(title,items,lead='title',datekey=None):
    st.subheader(title)
    if not items:st.caption('No records entered for this reporting period.');return
    names=project_names()
    for r in items:
        with st.container(border=True):
            st.markdown('**'+str(r.get(lead) or 'Activity')+'**')
            note=[]
            if datekey and r.get(datekey):note.append(str(r[datekey]))
            if r.get('project_id'):note.append(names.get(r['project_id'],'Not linked'))
            if note:st.caption(' · '.join(note))
            for k in ('activity','results','issues','next_steps','notes','decisions','action_items','assigned_to','status'):
                if r.get(k) and k!=lead:st.markdown('**'+k.replace('_',' ').title()+':** '+esc(r[k]))

def report_preview(d):
    ps=d['projects'];ts=d['open_tasks'];st.markdown(f'''<div class="hero"><h1>Weekly research portfolio</h1><p>{d['start']:%d %B} – {d['end']:%d %B %Y} &nbsp; | &nbsp; PET research meeting</p></div>''',unsafe_allow_html=True)
    kpis(ps,ts)
    a,b=st.columns([1,1])
    with a:
        st.markdown('### Project health');status_chart(ps,True)
    with b:
        st.markdown('### Funding mix');funding_chart(ps)
    st.markdown('### This week at a glance')
    cols=st.columns(4)
    for col,(label,key) in zip(cols,[('Progress updates','updates'),('Experiments','experiments'),('Meetings','meetings'),('Documents archived','documents')]):col.metric(label,len(d[key]))
    t=st.tabs(['Research activity','Tasks & milestones','Project portfolio','Radiochemistry','Figures','Meeting notes'])
    with t[0]:
        activity_panel('Progress updates',d['updates'],'activity','update_date')
        activity_panel('Experiments',d['experiments'],'title','experiment_date')
        activity_panel('Meetings & decisions',d['meetings'],'title','meeting_date')
    with t[1]:
        activity_panel('Current open tasks',d['open_tasks'],'title','due_date')
        activity_panel('Due milestones',d['milestones_due'],'title','due_date')
        activity_panel('Upcoming 30 days',d['upcoming'],'title','due_date')
    with t[2]:
        filtered=[p for p in ps if p.get('status') in ('Active','Pilot','On Hold')]
        cols=st.columns(2)
        for i,p in enumerate(filtered):
            with cols[i%2]:project_card(p)
    with t[3]:
        st.markdown('#### Radiochemistry preparations scheduled this week')
        if d['radiochem_batches']:
            st.dataframe(pd.DataFrame([{'Batch':x['batch_code'],'Tracer':x.get('tracer'),'Date':x.get('scheduled_date'),'QC':x.get('qc_status'),'Status':x.get('status')} for x in d['radiochem_batches']]),hide_index=True,use_container_width=True)
        else:st.info('No Radiochemistry batches scheduled for the selected week.')
        st.markdown('#### Ga-68 generator elutions recorded this week')
        if d['ga68_elutions']:
            st.dataframe(pd.DataFrame([{'Date':x['elution_at'],'Generator':x['generator_name'],'Activity (MBq)':x.get('activity_mbq'),'Yield (%)':x.get('yield_pct')} for x in d['ga68_elutions']]),hide_index=True,use_container_width=True)
        else:st.caption('No generator elutions recorded for this reporting period.')
        st.markdown('#### Supplier activity orders (ordered or due for delivery this week)')
        if d['activity_orders']:
            st.dataframe(pd.DataFrame([{'Reference':x['order_reference'],'Supplier':x['company'],
                'Radionuclide':x['radionuclide'],'Activity (MBq)':x['activity_mbq'],
                'Requested delivery':x['requested_delivery_at'],'Status':x['status']} for x in d['activity_orders']]),
                hide_index=True,use_container_width=True)
        else:st.caption('No supplier orders placed or due for delivery this week.')
        st.markdown('#### Radioactive material movements scheduled this week')
        if d['transport_requests']:
            st.dataframe(pd.DataFrame([{'Reference':x['reference'],'Date':x['transport_date'],'Status':x['status']} for x in d['transport_requests']]),hide_index=True,use_container_width=True)
        else:st.caption('No transport requests scheduled for this reporting period.')
    with t[4]:render_images(d['images'])
    with t[5]:
        st.markdown('### Discussion prompts')
        st.markdown('**Key scientific results · Ethical/radiation safety updates · Resources · Decisions · Follow-up actions**')
        st.info('Use the editable meeting notes below the preview to record decisions. Saved reports retain that text.')

def render_images(images):
    if not images:st.info('No figures saved for this week yet. Upload PET images, plots, diagrams or photos in the Figures & Files page.');return
    cols=st.columns(2)
    for i,img in enumerate(images):
        path=Path(img['image_path'])
        with cols[i%2]:
            if path.is_file():
                st.image(str(path),caption=img.get('caption') or img.get('title'),use_container_width=True)
                st.caption(img['title'])
            else:st.warning('Image file unavailable on this server: '+img['original_filename'])

def report_pdf(d,notes):
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,Image as RLImage,KeepTogether
    from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    out=io.BytesIO(); story=[]
    styles=getSampleStyleSheet();title=ParagraphStyle('TitlePET',parent=styles['Title'],fontSize=24,leading=28,textColor=colors.HexColor(NAVY),spaceAfter=12)
    h2=ParagraphStyle('H2PET',parent=styles['Heading2'],fontSize=14,leading=19,textColor=colors.HexColor(NAVY),spaceBefore=18,spaceAfter=10)
    body=ParagraphStyle('BodyPET',parent=styles['BodyText'],fontSize=10.2,leading=15,spaceAfter=7)
    muted=ParagraphStyle('MutedPET',parent=body,textColor=colors.HexColor('#5C7388'))
    story+=[Paragraph('PET RESEARCH PORTFOLIO',title),Paragraph(f"Weekly meeting | {d['start']:%d %B} – {d['end']:%d %B %Y}",muted),Spacer(1,9)]
    ps=d['projects'];metrics=[('PROJECTS',len(ps)),('ACTIVE',sum(p.get('status')=='Active' for p in ps)),('ON HOLD',sum(p.get('status')=='On Hold' for p in ps)),('OPEN TASKS',len(d['open_tasks']))]
    table=Table([[Paragraph(f'<font size="18"><b>{v}</b></font><br/><font size="8">{label}</font>',body) for label,v in metrics]],colWidths=[43*mm]*4)
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#EDF6F8')),('BOX',(0,0),(-1,-1),.5,colors.HexColor('#D9E7EE')),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LEFTPADDING',(0,0),(-1,-1),12),('TOPPADDING',(0,0),(-1,-1),12),('BOTTOMPADDING',(0,0),(-1,-1),11)]))
    story.extend([table,Spacer(1,12),Paragraph('Weekly activity',h2)])
    for label,key in [('Progress updates','updates'),('Experiments','experiments'),('Meetings','meetings'),('Archived documents','documents')]:story.append(Paragraph(f'{label}: <b>{len(d[key])}</b>',body))
    if d.get('radiochem_batches') or d.get('ga68_elutions') or d.get('transport_requests') or d.get('activity_orders'):
        story.append(Paragraph('Radiochemistry, generator and transport activity',h2))
        for r in d['radiochem_batches']:
            story.append(Paragraph('<b>'+xml_escape(r['batch_code'])+'</b> &nbsp; '+xml_escape(r.get('tracer') or '')+' | QC: '+xml_escape(r.get('qc_status') or 'Not assessed'),body))
        for e in d['ga68_elutions']:
            story.append(Paragraph(xml_escape(e['elution_at'])+' &nbsp; '+xml_escape(e['generator_name'])+' | Activity: '+xml_escape(str(e.get('activity_mbq') or 'n/a'))+' MBq',body))
        for tr in d['transport_requests']:
            story.append(Paragraph('Movement '+xml_escape(tr['reference'] or 'Unassigned')+' | '+xml_escape(tr.get('transport_date') or '')+' | '+xml_escape(tr.get('status') or 'Draft'),body))
        for o in d['activity_orders']:
            story.append(Paragraph('Activity order '+xml_escape(o['order_reference'])+' | '+xml_escape(o['company'])+' | '+xml_escape(o['radionuclide'])+' | '+xml_escape(o.get('requested_delivery_at') or '')+' | '+xml_escape(o.get('status') or ''),body))
    story.append(Paragraph('Current project portfolio',h2))
    for p in ps:
        if p.get('status') in ('Active','Pilot','On Hold'):
            story.append(Paragraph(f"<b>{xml_escape(p['title'])}</b> &nbsp; <font color='#087C80'>{xml_escape(p.get('status') or '')}</font><br/><font color='#5C7388'>PI: {xml_escape(p.get('principal_investigator') or 'Not specified')} | Tracer: {xml_escape(p.get('radiotracer') or 'Not specified')}</font>",body))
    for title_,key,main in [('Progress updates','updates','activity'),('Experiments','experiments','title'),('Meetings and decisions','meetings','title'),('Open tasks','open_tasks','title'),('Milestones due this week','milestones_due','title'),('Upcoming milestones','upcoming','title'),('Documents archived','documents','title'),('Publications register','publications','title'),('Data register','datasets','title')]:
        story.append(Paragraph(title_,h2))
        if not d[key]:story.append(Paragraph('No records entered.',muted))
        for r in d[key]:
            maintext=str(r.get(main) or 'Untitled')
            block=[Paragraph('<b>'+xml_escape(maintext)+'</b>',body)]
            for field in ('results','issues','next_steps','decisions','action_items','notes'):
                if r.get(field):block.append(Paragraph('<b>'+field.replace('_',' ').title()+': </b>'+xml_escape(str(r[field])).replace('\n','<br/>'),body))
            story.append(KeepTogether(block))
    if notes.strip():
        story.append(Paragraph('Meeting notes & action items',h2))
        for paragraph in notes.splitlines():
            if paragraph.strip():story.append(Paragraph(xml_escape(paragraph),body))
    if d['images']:
        story.append(PageBreak());story.append(Paragraph('Figures and supporting images',title))
        for img in d['images']:
            path=Path(img['image_path'])
            if not path.is_file():continue
            try:
                with Image.open(path) as im:width,height=im.size
                scale=min(165*mm/width,135*mm/height)
                story.append(KeepTogether([Paragraph(xml_escape(img['title']),h2),RLImage(str(path),width=width*scale,height=height*scale),Paragraph(xml_escape(img.get('caption') or ''),muted),Spacer(1,10)]))
            except Exception:pass
    def footer(canv,doc):
        canv.saveState();w,h=A4;canv.setStrokeColor(colors.HexColor('#BFCED9'));canv.line(18*mm,16*mm,w-18*mm,16*mm)
        canv.setFont('Helvetica',8);canv.setFillColor(colors.HexColor('#61768C'));canv.drawString(18*mm,11*mm,'PET-RMS  |  Weekly research portfolio');canv.drawRightString(w-18*mm,11*mm,f'Page {doc.page}');canv.restoreState()
    doc=SimpleDocTemplate(out,pagesize=A4,leftMargin=18*mm,rightMargin=18*mm,topMargin=19*mm,bottomMargin=21*mm,title='PET Research Portfolio Weekly Meeting')
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue()

def report_docx(d,notes):
    from docx import Document
    from docx.shared import Pt,Inches,RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    out=io.BytesIO();doc=Document();section=doc.sections[0];section.page_height=Inches(11.69);section.page_width=Inches(8.27)
    section.left_margin=Inches(.78);section.right_margin=Inches(.78)
    normal=doc.styles['Normal'];normal.font.name='Aptos';normal.font.size=Pt(10.5)
    normal.paragraph_format.space_after=Pt(6)
    for name,size in [('Title',23),('Heading 1',15),('Heading 2',12)]:
        s=doc.styles[name];s.font.name='Aptos Display';s.font.size=Pt(size);s.font.bold=True;s.font.color.rgb=RGBColor(18,40,70)
    doc.add_heading('PET Research Portfolio',0)
    doc.add_paragraph(f"WEEKLY RESEARCH MEETING   |   {d['start']:%d %B} – {d['end']:%d %B %Y}")
    tbl=doc.add_table(rows=2,cols=4);tbl.style='Light Shading Accent 1'
    metrics=[('PROJECTS',len(d['projects'])),('ACTIVE',sum(p.get('status')=='Active' for p in d['projects'])),('ON HOLD',sum(p.get('status')=='On Hold' for p in d['projects'])),('OPEN TASKS',len(d['open_tasks']))]
    for i,(label,num) in enumerate(metrics):tbl.cell(0,i).text=str(num);tbl.cell(1,i).text=label
    doc.add_heading('Weekly activity',1)
    doc.add_paragraph(f"Progress updates: {len(d['updates'])}     Experiments: {len(d['experiments'])}     Meetings: {len(d['meetings'])}     Documents: {len(d['documents'])}")
    if d.get('radiochem_batches') or d.get('ga68_elutions') or d.get('transport_requests') or d.get('activity_orders'):
        doc.add_heading('Radiochemistry, Ga-68 generator and transport',1)
        for r in d['radiochem_batches']:doc.add_paragraph(f"{r['batch_code']} · {r.get('tracer') or ''} · QC: {r.get('qc_status') or 'Not assessed'}",style='List Bullet')
        for e in d['ga68_elutions']:doc.add_paragraph(f"{e['elution_at']} · {e['generator_name']} · Activity: {e.get('activity_mbq') or 'n/a'} MBq",style='List Bullet')
        for tr in d['transport_requests']:doc.add_paragraph(f"Movement {tr['reference'] or 'Unassigned'} · {tr.get('transport_date') or ''} · {tr.get('status') or 'Draft'}",style='List Bullet')
        for o in d['activity_orders']:doc.add_paragraph(f"Activity order {o['order_reference']} · {o['company']} · {o['radionuclide']} · {o.get('activity_mbq') or ''} MBq · Delivery {o.get('requested_delivery_at') or ''} · {o.get('status') or ''}",style='List Bullet')
    doc.add_heading('Current project portfolio',1)
    for p in d['projects']:
        if p.get('status') in ('Active','Pilot','On Hold'):
            par=doc.add_paragraph(style='Normal');par.add_run(p['title']+'  ').bold=True;par.add_run('['+(p.get('status') or 'Unknown')+']')
            doc.add_paragraph(f"PI: {p.get('principal_investigator') or 'Not specified'}  •  Tracer: {p.get('radiotracer') or 'Not specified'}")
    for title_,key,lead in [('Progress updates','updates','activity'),('Experiments','experiments','title'),('Meetings and decisions','meetings','title'),('Open tasks','open_tasks','title'),('Milestones due','milestones_due','title'),('Upcoming milestones','upcoming','title'),('Archived documents','documents','title'),('Publications register','publications','title'),('Data register','datasets','title')]:
        doc.add_heading(title_,1)
        if not d[key]:doc.add_paragraph('No records entered.')
        for r in d[key]:
            doc.add_paragraph(str(r.get(lead) or 'Untitled'),style='List Bullet')
            for field in ('results','issues','next_steps','notes','decisions','action_items'):
                if r.get(field):doc.add_paragraph(f"{field.replace('_',' ').title()}: {r[field]}")
    if notes.strip():doc.add_heading('Discussion notes and meeting actions',1);doc.add_paragraph(notes)
    if d['images']:
        doc.add_page_break();doc.add_heading('Supporting figures',1)
        for im in d['images']:
            if not Path(im['image_path']).is_file():continue
            doc.add_heading(im['title'],2)
            try:doc.add_picture(im['image_path'],width=Inches(5.9))
            except Exception:continue
            if im.get('caption'):doc.add_paragraph(im['caption'])
    footer=section.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT;footer.text='PET-RMS   |   Weekly meeting'
    doc.save(out);return out.getvalue()

# --- INIT ---
init_db()
science_store = Store(DB,FILES)
NAV_PAGES=[
 ('Dashboard',':material/dashboard:'),
 ('Projects',':material/folder_open:'),
 ('Experimental design',':material/clinical_notes:'),
 ('Radiochemistry batches',':material/science:'),
 ('Ga-68 generator',':material/show_chart:'),
 ('Activity transport / RSO',':material/local_shipping:'),
 ('Transport archive',':material/inventory_2:'),
 ('Activity orders',':material/shopping_cart:'),
 ('Weekly meeting',':material/co_present:'),
 ('Research activity',':material/biotech:'),
 ('Tasks & milestones',':material/task_alt:'),
 ('Figures & files',':material/image:'),
 ('Publications & data',':material/auto_stories:'),
 ('Settings & backup',':material/settings_backup_restore:'),
]
if st.session_state.get('nav_page') not in [p for p,_ in NAV_PAGES]:st.session_state['nav_page']='Dashboard'
with st.sidebar:
    st.markdown('## PET · RC | Research Studio')
    st.caption('PET IMAGING + RADIOCHEMISTRY')
    st.divider()
    for nav_name, nav_icon in NAV_PAGES:
        if st.button(nav_name, icon=nav_icon, key='nav_'+nav_name.replace(' ','_'),
                     type='primary' if st.session_state['nav_page']==nav_name else 'secondary',use_container_width=True):
            st.session_state['nav_page']=nav_name
            st.rerun()
    st.divider()
    st.caption('Research planning · Radiopharmaceutical production · Weekly meeting packs')
page=st.session_state['nav_page']

if page=='Experimental design':
    study_page(science_store,rows('projects',order='title COLLATE NOCASE'),science_store.records('radiochem_batches'))

elif page=='Radiochemistry batches':
    radiochemistry_page(science_store,rows('projects',order='title COLLATE NOCASE'))

elif page=='Ga-68 generator':
    generator_page(science_store)

elif page=='Activity transport / RSO':
    transport_page(science_store,rows('projects',order='title COLLATE NOCASE'))

elif page=='Transport archive':
    transport_archive_page(science_store,rows('projects',order='title COLLATE NOCASE'))

elif page=='Activity orders':
    orders_page(science_store,rows('projects',order='title COLLATE NOCASE'))

elif page=='Dashboard':
    st.markdown('<div class="hero"><h1>PET & Radiochemistry | Research portfolio</h1><p>Linked study planning, tracer preparations, generator performance and radiation safety documentation.</p></div>',unsafe_allow_html=True)
    ps=rows('projects');tasks=rows('tasks');kpis(ps,tasks)
    rc_total=len(science_store.records('radiochem_batches'))
    st.caption(f'Linked Radiochemistry batches: {rc_total}   ·   Ga-68 generator elutions: {len(science_store.records("ga68_elutions"))}   ·   Activity orders: {len(science_store.records("activity_orders"))}')
    l,r=st.columns(2)
    with l:st.subheader('Project status');status_chart(ps)
    with r:st.subheader('Funding overview');funding_chart(ps)
    st.subheader('Current priorities')
    one,two=st.columns(2)
    with one:
        st.markdown('#### Active research projects')
        for p in [p for p in ps if p.get('status') in ('Active','Pilot')][:7]:
            st.markdown(f"**{esc(p['title'])}**  ·  {p.get('status')}  \n{esc(p.get('principal_investigator') or '')}")
    with two:
        st.markdown('#### Upcoming tasks')
        opened=[t for t in tasks if t.get('status') not in ('Completed','Cancelled')]
        for t in sorted(opened,key=lambda t:t.get('due_date') or '9999')[:7]:st.markdown(f"**{esc(t['title'])}**  ·  {esc(t.get('due_date') or 'No due date')}")
        if not opened:st.info('No open tasks yet.')

elif page=='Projects':
    st.title('Project portfolio')
    projects=rows('projects',order='title COLLATE NOCASE')
    q=st.text_input('Search projects, PIs or radiotracers',placeholder='e.g., Zr-89, GlyTherix, delirium…')
    filter_status=st.multiselect('Status',list(STATUS_COLORS),default=['Active','Pilot','On Hold'])
    display=[p for p in projects if (p.get('status') or 'Unknown') in filter_status and q.lower() in ' '.join(str(p.get(k) or '') for k in ('title','principal_investigator','radiotracer','research_question')).lower()]
    st.caption(f'{len(display)} matching projects')
    cols=st.columns(2)
    for i,p in enumerate(display):
        with cols[i%2]:project_card(p)
    with st.expander('Add new project',expanded=False):
        with st.form('add_project'):
            title=st.text_input('Project title *');pi=st.text_input('Principal investigator(s)');aff=st.text_input('Affiliation');tracer=st.text_input('Radiotracer');question=st.text_area('Research question');status=st.selectbox('Status',list(STATUS_COLORS));fund=st.selectbox('Funding',['Full','Partial','Pilot','Pending','Not funded','Unknown']);notes=st.text_area('Notes')
            if st.form_submit_button('Save project',type='primary'):
                if not title.strip():st.error('Project title is required.')
                else:insert('projects',dict(title=title,principal_investigator=pi,affiliation=aff,radiotracer=tracer,research_question=question,status=status,funded=fund,notes=notes,progress=0,created_at=datetime.now().isoformat()));st.rerun()
    with st.expander('Edit existing project'):
        if projects:
            chosen=st.selectbox('Project to edit',range(len(projects)),format_func=lambda i:projects[i]['title']);p=projects[chosen]
            with st.form('edit_project'):
                title=st.text_input('Title',p['title']);pi=st.text_input('PI',p.get('principal_investigator') or '');aff=st.text_input('Affiliation',p.get('affiliation') or '');tracer=st.text_input('Radiotracer',p.get('radiotracer') or '');question=st.text_area('Research question',p.get('research_question') or '');status=st.selectbox('Status',list(STATUS_COLORS),index=list(STATUS_COLORS).index(p.get('status') or 'Unknown') if (p.get('status') or 'Unknown') in STATUS_COLORS else 0);progress=st.slider('Progress (%)',0,100,int(p.get('progress') or 0));fund=st.selectbox('Funding',['Full','Partial','Pilot','Pending','Not funded','Unknown'],index=['Full','Partial','Pilot','Pending','Not funded','Unknown'].index(p.get('funded')) if p.get('funded') in ['Full','Partial','Pilot','Pending','Not funded','Unknown'] else 5);notes=st.text_area('Notes',p.get('notes') or '')
                if st.form_submit_button('Save changes',type='primary'):
                    if title.strip():update('projects',p['id'],dict(title=title,principal_investigator=pi,affiliation=aff,radiotracer=tracer,research_question=question,status=status,progress=progress,funded=fund,notes=notes));st.rerun()
    with st.expander('Import Excel project register / export Excel', expanded=False):
        st.markdown('#### Import your original Preclinical PET/MR project register')
        st.caption('Upload an XLSX workbook with the original Projects sheet. Preview all detected rows and matches before importing. Blank numbered rows are ignored, and nothing is changed until you confirm.')
        import_upload=st.file_uploader('Choose Excel project workbook (.xlsx)',type=['xlsx'],key='pet_projects_excel')
        if import_upload:
            try:
                imported=load_projects(import_upload.getvalue())
                comparison=match_projects(imported,projects)
                matching=sum(r['action']=='Match' for r in comparison)
                new=sum(r['action']=='New' for r in comparison)
                review=sum(r['action']=='Review' for r in comparison)
                st.success(f'{len(comparison)} project entries found · {matching} matched · {new} new · {review} require review')
                st.dataframe(pd.DataFrame([{'Excel row':r['source_row'],'PI':r['principal_investigator'],'Project':r['title'],'Status':r['status'],'Suggested action':r['action'],'Existing project':r['existing_title']} for r in comparison]),hide_index=True,use_container_width=True)
                if review:st.warning('Ambiguous matches are skipped to avoid creating duplicates. Check those entries manually.')
                import_mode=st.radio('How to handle matched records?', ['Fill missing details only (recommended)','Replace non-empty fields from Excel','Only add new projects'],key='pet_excel_mode')
                historical=st.checkbox('Import historical project meeting dates (when readable)',value=False,key='pet_excel_meetings')
                st.caption('Existing project progress percentages are never reset. Excel has no progress percentages. Dates in the workbook are historical, not current-week updates.')
                confirmed=st.checkbox('I reviewed the proposed changes and want to import these records',key='pet_excel_confirm')
                if st.button('Import reviewed project records',type='primary',disabled=not confirmed,key='pet_excel_do'):
                    existing_by_id={p['id']:p for p in projects}
                    counts={'updated':0,'added':0,'skipped':0,'historical meetings':0}
                    try:
                        with connect() as c:
                            for r in comparison:
                                if r['action']=='Review':counts['skipped']+=1;continue
                                if r['action']=='New':
                                    vals=imported_fields(r,old=None)
                                    vals['created_at']=datetime.now().isoformat()
                                    keys=list(vals)
                                    c.execute('INSERT INTO projects ('+','.join(keys)+') VALUES ('+','.join('?' for _ in keys)+')',[vals[k] for k in keys])
                                    pid=c.execute('SELECT last_insert_rowid()').fetchone()[0]
                                    counts['added']+=1
                                else:
                                    pid=r['match_id']
                                    if import_mode=='Only add new projects':counts['skipped']+=1;continue
                                    vals=imported_fields(r,overwrite=(import_mode=='Replace non-empty fields from Excel'),old=existing_by_id[pid])
                                    if vals:
                                        c.execute('UPDATE projects SET '+','.join(k+'=?' for k in vals)+' WHERE id=?',list(vals.values())+[pid]);counts['updated']+=1
                                if historical:
                                    for dt in parse_meeting_dates(r['meeting_dates']):
                                        found=c.execute("SELECT 1 FROM meetings WHERE project_id=? AND meeting_date=? AND meeting_type='Project meeting'",(pid,dt)).fetchone()
                                        if not found:
                                            c.execute('INSERT INTO meetings(meeting_date,meeting_type,title,project_id,attendees,notes,created_at) VALUES(?,?,?,?,?,?,?)',(dt,'Project meeting','Historical project meeting — '+r['title'],pid,r['principal_investigator'],'Imported from PET/MR Projects spreadsheet',datetime.now().isoformat()));counts['historical meetings']+=1
                        st.success('Import complete: '+', '.join(f'{k}: {v}' for k,v in counts.items()))
                        st.info('Refresh the page to see the updated portfolio.')
                    except Exception as exc:st.error(f'Import failed. No changes were saved: {exc}')
            except Exception as exc:st.error(f'Cannot read Excel register: {exc}')
        st.markdown('#### Export current projects to Excel')
        output=io.BytesIO()
        with pd.ExcelWriter(output,engine='openpyxl') as writer:
            pd.DataFrame(projects).to_excel(writer,sheet_name='Projects',index=False)
        st.download_button('⬇️ Download project register (.xlsx)',output.getvalue(),file_name='PET_RMS_Project_Register.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',key='pet_excel_export')
    with st.expander('Full portfolio register'):
        st.dataframe(df(projects),hide_index=True,use_container_width=True)

elif page=='Weekly meeting':
    st.title('Weekly meeting studio')
    selected=st.date_input('Reporting week (any date)',value=date.today())
    start=selected-timedelta(days=selected.weekday()); d=weekly_data(start)
    st.caption(f"Reporting: Monday {start:%d %B %Y} to Sunday {d['end']:%d %B %Y}")
    tabs=st.tabs(['Presentation preview','Edit & save report','Word / PDF exports'])
    with tabs[0]:report_preview(d)
    with tabs[1]:
        if 'draft_week' not in st.session_state or st.session_state['draft_week']!=start.isoformat():
            saved=rows('weekly_summaries','week_start=?',(start.isoformat(),),'created_at DESC')
            st.session_state['draft_week']=start.isoformat();st.session_state['report_notes']=saved[0]['content'] if saved else ''
        st.markdown('### Meeting notes, decisions and next actions')
        st.caption('The presentation and exports use live database records; these optional notes are appended separately.')
        notes=st.text_area('Editable meeting discussion / decisions',key='report_notes',height=250)
        if st.button('💾 Save weekly meeting notes',type='primary'):
            insert('weekly_summaries',dict(week_start=start.isoformat(),week_end=d['end'].isoformat(),title=f'Weekly PET meeting — {start:%d %b %Y}',content=notes,created_at=datetime.now().isoformat()));st.success('Meeting notes saved.')
        prior=rows('weekly_summaries','week_start=?',(start.isoformat(),),'created_at DESC')
        if prior:
            choice=st.selectbox('Saved versions',range(len(prior)),format_func=lambda i:f"{prior[i]['created_at']} — #{prior[i]['id']}")
            if st.button('Load selected version'):
                st.session_state['report_notes']=prior[choice]['content'];st.rerun()
        with st.expander('See automatically generated plain-text summary'):
            st.text_area('Summary',report_text(d),height=350,key='summary_readonly')
    with tabs[2]:
        st.subheader('Meeting-ready exports')
        st.info('Exports include the current portfolio dashboard, records from the selected week, open tasks, milestones and saved figures. Add meeting notes in the Edit & save tab.')
        notes=st.session_state.get('report_notes','')
        col1,col2=st.columns(2)
        with col1:
            try:st.download_button('Download designed PDF',report_pdf(d,notes),file_name=f'PET_Weekly_{start:%Y%m%d}.pdf',mime='application/pdf',type='primary',use_container_width=True)
            except Exception as e:st.error(f'PDF export unavailable: {e}')
        with col2:
            try:st.download_button('Download editable Word',report_docx(d,notes),file_name=f'PET_Weekly_{start:%Y%m%d}.docx',mime='application/vnd.openxmlformats-officedocument.wordprocessingml.document',use_container_width=True)
            except Exception as e:st.error(f'Word export unavailable: {e}')
        st.download_button('Download text summary',report_text(d),file_name=f'PET_Weekly_{start:%Y%m%d}.txt',mime='text/plain')

elif page=='Research activity':
    st.title('Research activity')
    choice=st.segmented_control('Register', ['Progress updates','Experiments','Meetings'],default='Progress updates')
    record_section(choice)

elif page=='Tasks & milestones':
    st.title('Tasks and milestones')
    tasktab,milestonetab=st.tabs(['Tasks','Milestones'])
    with tasktab:record_section('Tasks')
    with milestonetab:record_section('Milestones')

elif page=='Figures & files':
    st.title('Figures, images and documents')
    st.caption('Upload PET/CT images, plots, graphs, research figures and supporting documents. Files are saved on the server where Streamlit runs.')
    image_tab,document_tab=st.tabs(['Weekly meeting figures','Project documents'])
    with image_tab:
        chosen=st.date_input('Figure reporting week',value=date.today(),key='image_week')
        start=chosen-timedelta(days=chosen.weekday());st.caption(f'Figures will be linked to the week of {start:%d %B %Y}.')
        with st.form('image_upload_form'):
            uploads=st.file_uploader('Upload images (PNG, JPG, TIFF, BMP, WEBP)',type=['png','jpg','jpeg','tif','tiff','bmp','webp'],accept_multiple_files=True)
            title=st.text_input('Figure title (optional; filename is used if blank)')
            caption=st.text_area('Caption / figure description')
            if st.form_submit_button('Save figures',type='primary'):
                if uploads:
                    num=0
                    for up in uploads:
                        try:
                            img=Image.open(io.BytesIO(up.getvalue()));img.verify()
                            path=file_save(up,'weekly_images/'+start.isoformat())
                            insert('weekly_report_images',dict(week_start=start.isoformat(),title=title.strip() or Path(up.name).stem,caption=caption,original_filename=up.name,image_path=path,uploaded_at=datetime.now().isoformat()));num+=1
                        except Exception as e:st.warning(f'{up.name}: {e}')
                    st.success(f'Saved {num} image(s).')
                else:st.warning('Select at least one image.')
        figures=rows('weekly_report_images','week_start=?',(start.isoformat(),),'uploaded_at DESC')
        render_images(figures)
        if figures:
            with st.expander('Remove an image from this week'):
                which=st.selectbox('Figure',range(len(figures)),format_func=lambda i:figures[i]['title']+' — '+(figures[i].get('original_filename') or ''))
                if st.checkbox('Confirm removal of this image record') and st.button('Remove selected figure'):
                    obj=figures[which];path=Path(obj['image_path'])
                    if path.is_file() and FILES in path.parents:path.unlink()
                    delete('weekly_report_images',obj['id']);st.rerun()
    with document_tab:
        with st.form('archive_document_form'):
            up=st.file_uploader('Select document',type=['pdf','doc','docx','xls','xlsx','ppt','pptx','txt','csv','png','jpg','jpeg'])
            name=st.text_input('Document title')
            category=st.selectbox('Category',['Animal Ethics','Animal Ethics Approval','Animal Ethics Amendment','Radiation Safety','Radiation Licence','Radiation Approval','Radiation Safety Assessment','SOP / Procedure','Other'])
            pid=select_project('Linked project',key='doc_pid',allow_none=True)
            ref=st.text_input('Reference / approval number')
            doc_date=st.date_input('Document date',value=date.today())
            note=st.text_area('Notes')
            if st.form_submit_button('Archive document',type='primary'):
                if up:
                    path=file_save(up,'documents')
                    insert('archived_documents',dict(project_id=pid,title=name or Path(up.name).stem,category=category,reference_number=ref,document_date=doc_date.isoformat(),original_filename=up.name,archive_path=path,notes=note,uploaded_at=datetime.now().isoformat()))
                    st.success('Archived successfully.')
                else:st.warning('Choose a document first.')
        docs=rows('archived_documents');names=project_names()
        for item in docs:
            with st.expander(item['title']+' · '+item['category']):
                st.caption(names.get(item['project_id'],'Not linked'))
                st.write(item.get('notes') or '')
                path=Path(item['archive_path'])
                if path.is_file():st.download_button('Download document',path.read_bytes(),file_name=item.get('original_filename') or path.name,key=f'doc_{item["id"]}')
                else:st.warning('File not found on this server (possibly archived on another computer).')

elif page=='Publications & data':
    st.title('Research outputs and data')
    t=st.tabs(['Publications','Data registry','Collaborators'])
    with t[0]:record_section('Publications')
    with t[1]:record_section('Data registry')
    with t[2]:record_section('Collaborators')

elif page=='Settings & backup':
    st.title('Settings & backup')
    st.markdown('### Current database')
    st.code(str(DB))
    st.caption('Use a single shared persistent database for collaborative or cloud deployments. A local SQLite database in the Streamlit Community Cloud filesystem is not durable across restarts/redeploys.')
    if DB.is_file():st.download_button('⬇️ Download SQLite database backup',DB.read_bytes(),file_name='pet_rms_portfolio_backup.sqlite3',mime='application/x-sqlite3',type='primary')
    st.markdown('### Import an existing PET-RMS database')
    st.warning('Import replaces the Streamlit app database. Download a backup first. Only import a trusted PET-RMS SQLite file; no private patient data should be uploaded to a public deployment.')
    dbup=st.file_uploader('Choose PET-RMS .sqlite3 file',type=['sqlite3','db','sqlite'])
    if dbup and st.checkbox('I understand this will replace the current Streamlit database'):
        if st.button('Import and replace database'):
            raw=dbup.getvalue()
            try:
                temp=BASE/(uuid.uuid4().hex+'.sqlite3');temp.write_bytes(raw)
                c=sqlite3.connect(str(temp));chk=c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='projects'").fetchone();c.close()
                if not chk:raise ValueError('Not a PET-RMS database (projects table missing).')
                # SQLite backup API to replace database atomically via SQLite's own connection.
                from sqlite3 import connect as dbconnect
                with dbconnect(str(temp)) as source, dbconnect(str(DB)) as dest:source.backup(dest)
                temp.unlink(missing_ok=True);init_db();st.success('Database imported. Refresh the app.');st.rerun()
            except Exception as e:st.error(f'Import failed: {e}')
    st.markdown('### About storage')
    st.info('Uploaded image and document files are held under pet_rms_storage/uploads. Back up the entire folder, not just the database, to retain figures and archived documents. Desktop archives referenced by absolute Mac paths will need to be migrated separately.')
