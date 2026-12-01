"""Conservative importer for the original Preclinical PET/MR Projects workbook.
No database modifications occur in this module; Streamlit owns confirmation and transaction.
"""
import io
import re
import unicodedata
from difflib import SequenceMatcher
from datetime import date, datetime
from openpyxl import load_workbook

PROJECT_COLUMNS = ['#','PIs','Affiliation','Disease or condition','Research question','Molecular target','Radiotracer','Supplier*','Funded?','Status','Notes','Meeting Dates']

def clean(value):
    if value is None: return ''
    if isinstance(value,(datetime,date)): return value.strftime('%d/%m/%Y')
    return re.sub(r'\s+', ' ', str(value).replace('\t',' ').strip())

def key(value):
    s=unicodedata.normalize('NFKD', clean(value)).encode('ascii','ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+','',s)

def normalize_pi(value):
    s=str(value or '').lower().replace('\n',';').replace('&',';').replace(' and ',';')
    return sorted(filter(None,(key(p) for p in re.split(r'[;,/]+',s))))

def project_title(record):
    return record.get('disease_condition') or record.get('principal_investigator') or 'Unnamed project'

def load_projects(upload):
    data = upload.read() if hasattr(upload,'read') else upload
    wb=load_workbook(io.BytesIO(data),read_only=True,data_only=True)
    name=next((n for n in wb.sheetnames if n.strip().casefold()=='projects'),None)
    if not name: raise ValueError('Cannot find a Projects worksheet.')
    ws=wb[name]; ws.reset_dimensions()
    rows=ws.iter_rows(values_only=True)
    first=next(rows,None)
    if not first or clean(first[1]).casefold()!='pis' or clean(first[4]).casefold()!='research question':
        raise ValueError('The Projects sheet does not match the expected PET/MR project register headers.')
    parsed=[]
    for line,raw in enumerate(rows,2):
        cells=list(raw[:12])+[None]*max(0,12-len(raw))
        if not any(clean(v) for v in cells[1:11]):continue  # numbered but otherwise empty placeholder
        pi=clean(str(cells[1]).replace('\n','; ') if cells[1] is not None else None); disease=clean(cells[3]); question=clean(cells[4]);
        if not pi and not disease and not question:continue
        if not pi:continue  # cannot safely match without an investigator
        item={
            'title':disease or pi,
            'principal_investigator':pi,
            'affiliation':clean(cells[2]),
            'disease_condition':disease,
            'research_question':question,
            'molecular_target':clean(cells[5]),
            'radiotracer':clean(cells[6]),
            'supplier':clean(cells[7]),
            'funded':clean(cells[8]),
            'status':clean(cells[9]) or 'Unknown',
            'notes':clean(cells[10]),
            'meeting_dates':cells[11],
            'source_row':line
        }
        parsed.append(item)
    return parsed

def _score(src, p):
    a=normalize_pi(src['principal_investigator']);b=normalize_pi(p.get('principal_investigator',''))
    if not a or not b:return 0
    # If PIs are shared exactly, match across minor disease-title wording changes.
    exact=a==b
    similarity=SequenceMatcher(None,';'.join(a),';'.join(b)).ratio()
    if not exact and similarity<.88:return 0
    sourceq=key(src['research_question']); targetq=key(p.get('research_question'))
    qsim=SequenceMatcher(None,sourceq,targetq).ratio() if sourceq and targetq else 0
    return (100 if exact else 78)+int(qsim*12)

def match_projects(source, existing):
    result=[];used=set()
    for rec in source:
        candidates=sorted(((_score(rec,p),p) for p in existing),key=lambda x:x[0],reverse=True)
        best,bp=candidates[0] if candidates else (0,None)
        second=candidates[1][0] if len(candidates)>1 else 0
        if best>=90 and best-second>=15 and bp['id'] not in used:
            action='Match'; mid=bp['id'];used.add(mid);matchtitle=bp['title']
        elif best>0:
            action='Review';mid=None;matchtitle=bp['title'] if bp else ''
        else:
            action='New';mid=None;matchtitle=''
        result.append({**rec,'action':action,'match_id':mid,'existing_title':matchtitle})
    return result

def imported_fields(rec, overwrite=False, old=None):
    keys=['principal_investigator','affiliation','disease_condition','research_question','molecular_target','radiotracer','supplier','funded','status','notes']
    values={k:rec[k] for k in keys if rec.get(k)}
    if old is None:
        values['title']=rec['title'];values['funding']=rec['funded'];values['modality']='PET';values['progress']=0
    elif not overwrite:
        values={k:v for k,v in values.items() if not clean(old.get(k))}
        if rec.get('funded') and not clean(old.get('funding')):values['funding']=rec['funded']
    else:
        if rec.get('funded'):values['funding']=rec['funded']
    return values

def parse_meeting_dates(raw):
    if isinstance(raw,datetime):return [raw.date().isoformat()]
    if isinstance(raw,date):return [raw.isoformat()]
    dates=[]
    for date_str in re.findall(r'\b\d{1,2}/\d{1,2}/\d{4}\b',str(raw or '')):
        try:dates.append(datetime.strptime(date_str,'%d/%m/%Y').date().isoformat())
        except ValueError:pass
    return list(dict.fromkeys(dates))
