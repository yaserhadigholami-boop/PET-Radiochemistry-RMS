"""Persistent study, radiochemistry and transport records for PET-RMS.

Data are stored in the existing PET-RMS SQLite database. The functions here do
not mark a transport consignment safe or grant radiological clearance.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
import uuid
from datetime import date, datetime
from pathlib import Path

import pandas as pd

STUDY_STAGES = [
    "Study design and approvals",
    "Radiotracer / radiochemistry preparation",
    "Animal / sample preparation",
    "PET / SPECT acquisition (imaging)",
    "Image reconstruction",
    "Data collection and transfer",
    "Data transformation and quality control",
    "Image quantification and analysis",
    "Interpretation, reporting and archiving",
]
BATCH_STAGES = [
    "Request / scheduling", "Starting materials / generator check",
    "Synthesis / labelling", "Purification / formulation",
    "Activity assay and QC", "Authorised batch release", "Handover / transport",
]
SCIENCE_SCHEMA = '''
CREATE TABLE IF NOT EXISTS study_designs (
 id INTEGER PRIMARY KEY,project_id INTEGER NOT NULL UNIQUE,objective TEXT,hypothesis TEXT,model TEXT,groups TEXT,
 tracer TEXT,activity_plan TEXT,scan_schedule TEXT,imaging_protocol TEXT,reconstruction_protocol TEXT,
 analysis_plan TEXT,outcome_measures TEXT,ethics_reference TEXT,radiation_reference TEXT,data_root TEXT,
 current_summary TEXT,next_steps TEXT,risks TEXT,created_at TEXT,updated_at TEXT);
CREATE TABLE IF NOT EXISTS study_checklist (
 id INTEGER PRIMARY KEY,project_id INTEGER NOT NULL,stage TEXT NOT NULL,completed INTEGER NOT NULL DEFAULT 0,
 owner TEXT,completed_on TEXT,data_location TEXT,evidence TEXT,notes TEXT,updated_at TEXT,
 UNIQUE(project_id,stage));
CREATE TABLE IF NOT EXISTS radiochem_batches (
 id INTEGER PRIMARY KEY,project_id INTEGER,batch_code TEXT NOT NULL UNIQUE,
 radionuclide TEXT,tracer TEXT,scheduled_date TEXT,operator TEXT,
 requested_mbq REAL,activity_end_mbq REAL,synthesis_method TEXT,precursor TEXT,
 synthesis_start TEXT,synthesis_end TEXT,decay_corrected_yield_pct REAL,
 rcp_pct REAL,ph TEXT,qc_status TEXT,release_authorised_by TEXT,release_datetime TEXT,
 record_link TEXT,elution_id INTEGER,status TEXT,notes TEXT,created_at TEXT,updated_at TEXT);
CREATE TABLE IF NOT EXISTS batch_checklist (
 id INTEGER PRIMARY KEY,batch_id INTEGER NOT NULL,stage TEXT NOT NULL,
 completed INTEGER NOT NULL DEFAULT 0,performed_by TEXT,completed_on TEXT,notes TEXT,
 UNIQUE(batch_id,stage));
CREATE TABLE IF NOT EXISTS ga68_elutions (
 id INTEGER PRIMARY KEY,generator_name TEXT NOT NULL,elution_at TEXT NOT NULL,
 activity_mbq REAL,expected_mbq REAL,yield_pct REAL,volume_ml REAL,breakthrough_pct REAL,
 notes TEXT,source_file TEXT,unique_hash TEXT UNIQUE,created_at TEXT);
CREATE TABLE IF NOT EXISTS transport_records (
 id INTEGER PRIMARY KEY,reference TEXT UNIQUE,project_id INTEGER,batch_id INTEGER,
 transport_date TEXT,status TEXT,details_json TEXT NOT NULL,created_at TEXT,updated_at TEXT);
CREATE TABLE IF NOT EXISTS transport_revisions (
 id INTEGER PRIMARY KEY,transport_id INTEGER NOT NULL,recorded_at TEXT NOT NULL,
 reference TEXT,status TEXT,snapshot_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS transport_documents (
 id INTEGER PRIMARY KEY,transport_id INTEGER NOT NULL,version INTEGER NOT NULL,
 document_type TEXT NOT NULL,archived_at TEXT NOT NULL,file_name TEXT NOT NULL,
 archive_path TEXT NOT NULL,sha256 TEXT NOT NULL,snapshot_json TEXT NOT NULL,
 UNIQUE(transport_id,version,document_type));
CREATE TABLE IF NOT EXISTS transport_attachments (
 id INTEGER PRIMARY KEY,transport_id INTEGER NOT NULL,document_type TEXT NOT NULL,
 original_name TEXT NOT NULL,archive_path TEXT NOT NULL,sha256 TEXT NOT NULL,uploaded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS activity_orders (
 id INTEGER PRIMARY KEY,order_reference TEXT NOT NULL UNIQUE,project_id INTEGER,batch_id INTEGER,
 company TEXT NOT NULL,company_contact TEXT,company_email TEXT,company_phone TEXT,
 radionuclide TEXT NOT NULL,radiopharmaceutical TEXT,activity_mbq REAL,
 order_date TEXT,requested_delivery_at TEXT,calibration_at TEXT,
 delivery_address TEXT,received_activity_mbq REAL,received_at TEXT,
 purchase_order TEXT,cost_aud REAL,shipping_cost_aud REAL,
 status TEXT,assigned_to TEXT,delivery_instructions TEXT,notes TEXT,
 transport_reference TEXT,created_at TEXT,updated_at TEXT);
CREATE TABLE IF NOT EXISTS activity_order_documents (
 id INTEGER PRIMARY KEY,order_id INTEGER NOT NULL,document_type TEXT NOT NULL,
 original_name TEXT NOT NULL,archive_path TEXT NOT NULL,sha256 TEXT NOT NULL,uploaded_at TEXT NOT NULL);

'''

TABLES={'study_designs','study_checklist','radiochem_batches','batch_checklist','ga68_elutions','transport_records','transport_revisions','transport_documents','transport_attachments','activity_orders','activity_order_documents'}

class Store:
    def __init__(self,db_path,files_root):
        self.db=Path(db_path)
        self.files=Path(files_root)
        self.files.mkdir(parents=True,exist_ok=True)
        self.initialise()

    def connection(self):
        c=sqlite3.connect(str(self.db),timeout=30)
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA busy_timeout=30000')
        return c

    def initialise(self):
        with self.connection() as c:c.executescript(SCIENCE_SCHEMA)

    def records(self,table,where='',args=(),order='id DESC'):
        if table not in TABLES:raise ValueError('Unknown table')
        with self.connection() as c:
            return [dict(x) for x in c.execute('SELECT * FROM '+table+(' WHERE '+where if where else '')+' ORDER BY '+order,args).fetchall()]

    def one(self,table,record_id):
        result=self.records(table,'id=?',(record_id,))
        return result[0] if result else None

    def save(self,table,values,record_id=None):
        if table not in TABLES:raise ValueError('Unknown table')
        with self.connection() as c:
            valid={row['name'] for row in c.execute('PRAGMA table_info('+table+')')}
            data={k:v for k,v in values.items() if k in valid and k!='id'}
            if not data:raise ValueError('No fields to save')
            if record_id is None:
                keys=list(data)
                cur=c.execute('INSERT INTO '+table+' ('+','.join(keys)+') VALUES ('+','.join('?'*len(keys))+')',tuple(data.values()))
                out_id=cur.lastrowid
            else:
                out_id=int(record_id)
                c.execute('UPDATE '+table+' SET '+','.join(k+'=?' for k in data)+' WHERE id=?',tuple(data.values())+(out_id,))
            if table=='transport_records':
                row=c.execute('SELECT * FROM transport_records WHERE id=?',(out_id,)).fetchone()
                if row:
                    c.execute("""INSERT INTO transport_revisions
                      (transport_id,recorded_at,reference,status,snapshot_json)
                      VALUES (?,?,?,?,?)""",(out_id,datetime.now().isoformat(timespec='seconds'),
                        row['reference'],row['status'],json.dumps(dict(row),ensure_ascii=False)))
            return out_id

    def archive_transport_pdf_set(self,transport_id,pdfs):
        """Archive an immutable revision of both original-template PDFs."""
        record=self.one('transport_records',transport_id)
        if not record:raise ValueError('Save the transport request before archiving PDFs.')
        if set(pdfs)!={'declaration','clearance'}:
            raise ValueError('Archive both forms together.')
        for value in pdfs.values():
            if not isinstance(value,bytes) or not value.startswith(b'%PDF-'):
                raise ValueError('The file is not a valid PDF.')
        target=self.files/'transport_archive'/str(transport_id)
        target.mkdir(parents=True,exist_ok=True)
        stamp=datetime.now().isoformat(timespec='seconds')
        created=[]
        with self.connection() as c:
            version=int(c.execute('SELECT COALESCE(MAX(version),0)+1 FROM transport_documents WHERE transport_id=?',(transport_id,)).fetchone()[0])
            try:
                for kind,content in pdfs.items():
                    filename=f'{kind}_v{version:03d}_{uuid.uuid4().hex[:10]}.pdf'
                    path=target/filename
                    path.write_bytes(content)
                    created.append(path)
                    c.execute("""INSERT INTO transport_documents
                        (transport_id,version,document_type,archived_at,file_name,archive_path,sha256,snapshot_json)
                        VALUES (?,?,?,?,?,?,?,?)""",(
                          transport_id,version,kind,stamp,filename,str(path),
                          hashlib.sha256(content).hexdigest(),json.dumps(record,ensure_ascii=False)))
            except Exception:
                for path in created:path.unlink(missing_ok=True)
                raise
        return version

    def archive_transport_attachment(self,transport_id,uploaded,document_type):
        if not self.one('transport_records',transport_id):raise ValueError('Save request first.')
        content=uploaded.getvalue()
        path=self.save_upload(uploaded,f'transport_archive/{transport_id}/evidence')
        self.save('transport_attachments',dict(transport_id=transport_id,document_type=document_type,
            original_name=uploaded.name,archive_path=path,sha256=hashlib.sha256(content).hexdigest(),
            uploaded_at=datetime.now().isoformat(timespec='seconds')))
        return path

    def archive_order_file(self,order_id,uploaded,document_type):
        if not self.one('activity_orders',order_id):raise ValueError('Save the order first.')
        content=uploaded.getvalue()
        path=self.save_upload(uploaded,f'activity_orders/{order_id}')
        now=datetime.now().isoformat(timespec='seconds')
        self.save('activity_order_documents',dict(order_id=order_id,
            document_type=document_type,original_name=uploaded.name,archive_path=path,
            sha256=hashlib.sha256(content).hexdigest(),uploaded_at=now))
        return path

    def upsert_design(self,project_id,data):
        found=self.records('study_designs','project_id=?',(project_id,))
        now=datetime.now().isoformat(timespec='seconds')
        data=dict(data,project_id=project_id,updated_at=now)
        if found:return self.save('study_designs',data,found[0]['id'])
        return self.save('study_designs',dict(data,created_at=now))

    def upsert_stage(self,table,owner_col,owner_id,stage,data):
        found=self.records(table,f'{owner_col}=? AND stage=?',(owner_id,stage))
        values=dict(data,**{owner_col:owner_id},stage=stage)
        return self.save(table,values,found[0]['id'] if found else None)

    def save_upload(self,uploaded,folder):
        allowed={'.png','.jpg','.jpeg','.webp','.pdf','.docx','.csv','.xlsx','.txt'}
        ext=Path(uploaded.name).suffix.lower()
        if ext not in allowed:raise ValueError('Unsupported file extension')
        b=uploaded.getvalue()
        if len(b)>15*1024*1024:raise ValueError('File exceeds 15 MB per-upload limit')
        target=(self.files/folder).resolve()
        if self.files.resolve() not in target.parents:raise ValueError('Invalid destination')
        target.mkdir(parents=True,exist_ok=True)
        path=target/(uuid.uuid4().hex+ext)
        path.write_bytes(b)
        return str(path)

    def add_elution(self,record):
        dateval=record.get('elution_at')
        generator=record.get('generator_name','').strip()
        if not dateval or not generator:raise ValueError('Generator and elution date/time required')
        activity=as_float(record.get('activity_mbq'))
        expected=as_float(record.get('expected_mbq'))
        reported=as_float(record.get('yield_pct'))
        if activity is not None and activity<0:raise ValueError('Activity must not be negative')
        if expected is not None and expected<=0:expected=None
        if reported is None and activity is not None and expected:reported=activity/expected*100.0
        signature='|'.join([generator.lower(),str(dateval),str(activity)])
        record=dict(record,generator_name=generator,activity_mbq=activity,expected_mbq=expected,
                    yield_pct=reported,unique_hash=hashlib.sha256(signature.encode()).hexdigest(),
                    created_at=datetime.now().isoformat(timespec='seconds'))
        try:return self.save('ga68_elutions',record)
        except sqlite3.IntegrityError:return None

    def import_elutions(self,frame,mapping,default_generator):
        added=0;duplicate=0;invalid=[]
        for i,item in frame.iterrows():
            def get(key):
                col=mapping.get(key)
                return item.get(col) if col else None
            d=normalise_date(get('elution_at'))
            if not d:
                invalid.append(i+2);continue
            generator=str(get('generator_name') or default_generator).strip()
            activity=as_float(get('activity_mbq'))
            if activity is None:
                invalid.append(i+2);continue
            try:
                id_=self.add_elution(dict(generator_name=generator,elution_at=d,
                    activity_mbq=activity,expected_mbq=as_float(get('expected_mbq')),
                    yield_pct=as_float(get('yield_pct')),volume_ml=as_float(get('volume_ml')),
                    breakthrough_pct=as_float(get('breakthrough_pct')),
                    notes=str(get('notes') or ''),source_file='Spreadsheet import'))
                if id_:added+=1
                else:duplicate+=1
            except (ValueError,sqlite3.Error):invalid.append(i+2)
        return added,duplicate,invalid


def as_float(value):
    if value is None:return None
    try:
        if pd.isna(value):return None
        if isinstance(value,str):
            value=value.strip().replace(',','').replace('%','')
            if not value:return None
        return float(value)
    except (TypeError,ValueError):return None


def normalise_date(value):
    if value is None or str(value).strip() in ('','NaT','nan','None'):return None
    try:
        parsed=pd.to_datetime(value,dayfirst=True,errors='coerce')
        if pd.isna(parsed):return None
        return parsed.strftime('%Y-%m-%d %H:%M')
    except Exception:return None


def fields_from_transport(value):
    try:return json.loads(value.get('details_json') or '{}')
    except (ValueError,TypeError):return {}


def sample_elution_template():
    df=pd.DataFrame(columns=['Elution date/time','Generator ID','Measured activity (MBq)',
        'Expected activity (MBq)','Yield (%)','Elution volume (mL)','Breakthrough (%)','Notes'])
    out=io.BytesIO()
    with pd.ExcelWriter(out,engine='openpyxl') as w:df.to_excel(w,index=False,sheet_name='Ga68 Elutions')
    return out.getvalue()
