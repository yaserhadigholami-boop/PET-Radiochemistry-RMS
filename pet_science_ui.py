"""Streamlit presentation layer for study planning, radiochemistry and transport.
All persistence is in pet_science_core.Store; generated PDFs are in pet_transport_pdf.
"""
import io
import json
import html
from datetime import date,datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from PIL import Image

from pet_science_core import STUDY_STAGES,BATCH_STAGES,as_float,normalise_date,fields_from_transport,sample_elution_template
from pet_transport_pdf import (
    build_transport_pdf, calculate_transport_index, DEFAULT_CONSIGNOR,
    DEFAULT_CONSIGNEE, DEFAULT_ORIGIN, DEFAULT_DESTINATION, DEFAULT_CARRIER,
)
from pet_study_pdf import build_study_summary

NAVY='#17324C';TEAL='#087F85';MUTED='#526679'


def clean(v):return html.escape(str(v or ''))
def text(key,value='',long=False,help=None):
    if long:return st.text_area(key,value=value or '',help=help,height=95)
    return st.text_input(key,value=str(value or ''),help=help)
def select_with_none(label,records,fmt,key,selected_id=None):
    opts=[None]+records
    ix=next((i for i,p in enumerate(opts) if p and p['id']==selected_id),0)
    choice=st.selectbox(label,range(len(opts)),format_func=lambda i:fmt(opts[i]) if opts[i] else 'Not linked',index=ix,key=key)
    return opts[choice]['id'] if opts[choice] else None

def location_link(raw):
    raw=(raw or '').strip()
    if raw.startswith(('https://','http://')):
        st.link_button('Open linked data / folder',raw,icon=':material/open_in_new:')
    elif raw:
        st.code(raw,language=None)


def project_selector(projects,key):
    if not projects:st.warning('Add a project to your PET-RMS register first.');return None
    idx=st.selectbox('Research project',range(len(projects)),format_func=lambda i:projects[i]['title'],key=key)
    return projects[idx]


def study_page(store,projects,batches):
    st.title('Experimental design & study tracking')
    st.caption('Plan a study once, track experimental completion, and keep direct links to datasets and analysis outputs.')
    p=project_selector(projects,'study_project')
    if p is None:return
    pid=p['id']
    plans=store.records('study_designs','project_id=?',(pid,));plan=plans[0] if plans else {}
    steps=store.records('study_checklist','project_id=?',(pid,))
    stage_map={s['stage']:s for s in steps};completed=sum(bool(stage_map.get(s,{}).get('completed')) for s in STUDY_STAGES)
    a,b,c=st.columns(3)
    a.metric('Workflow complete',f'{completed}/{len(STUDY_STAGES)}')
    b.metric('Research progress',f'{completed/len(STUDY_STAGES):.0%}')
    c.metric('Linked radiochemistry batches',sum(x.get('project_id')==pid for x in batches))
    st.progress(completed/len(STUDY_STAGES))
    t1,t2,t3=st.tabs(['Study plan','Completion checklist','Study summary & data links'])
    with t1:
        with st.form(f'study_plan_{pid}'):
            st.subheader('Project rationale and experimental design')
            c1,c2=st.columns(2)
            with c1:
                objective=text('Study objective',plan.get('objective'),True)
                hypothesis=text('Hypothesis / research question',plan.get('hypothesis'),True)
                model=text('Animal / cell / phantom model',plan.get('model'))
                groups=text('Experimental groups, sample sizes and controls',plan.get('groups'),True)
                tracer=text('Radiopharmaceutical / radionuclide',plan.get('tracer') or p.get('radiotracer'))
                activity_plan=text('Injected activity, dose and timing plan',plan.get('activity_plan'),True)
                ethics=text('Animal ethics / approval reference',plan.get('ethics_reference'))
            with c2:
                scan_schedule=text('Imaging time points and schedule',plan.get('scan_schedule'),True)
                imaging_protocol=text('Acquisition and imaging protocol',plan.get('imaging_protocol'),True)
                reconstruction_protocol=text('Image reconstruction protocol',plan.get('reconstruction_protocol'),True)
                analysis_plan=text('Data processing / analysis plan',plan.get('analysis_plan'),True)
                outcome_measures=text('Quantitative endpoints / expected outcomes',plan.get('outcome_measures'),True)
                radiation_reference=text('Radiation safety / authorisation reference',plan.get('radiation_reference'))
                data_root=text('Main data URL, network path or shared folder',plan.get('data_root'))
            st.subheader('Ongoing study review')
            current_summary=text('Current study summary / key findings',plan.get('current_summary'),True)
            next_steps=text('Next steps and decisions needed',plan.get('next_steps'),True)
            risks=text('Risks, bottlenecks and dependencies',plan.get('risks'),True)
            if st.form_submit_button('Save study plan',icon=':material/save:',type='primary'):
                store.upsert_design(pid,dict(objective=objective,hypothesis=hypothesis,model=model,
                    groups=groups,tracer=tracer,activity_plan=activity_plan,scan_schedule=scan_schedule,
                    imaging_protocol=imaging_protocol,reconstruction_protocol=reconstruction_protocol,
                    analysis_plan=analysis_plan,outcome_measures=outcome_measures,ethics_reference=ethics,
                    radiation_reference=radiation_reference,data_root=data_root,current_summary=current_summary,
                    next_steps=next_steps,risks=risks))
                st.success('Experimental plan saved.');st.rerun()
    with t2:
        st.markdown('#### Experimental workflow')
        st.caption('A completed checkbox is a user-recorded milestone, not automatic proof of QA or regulatory approval.')
        with st.form(f'workflow_{pid}'):
            entered=[]
            for index,stage in enumerate(STUDY_STAGES):
                saved=stage_map.get(stage,{})
                with st.expander(f'{index+1:02d}   {stage}',expanded=index<2):
                    c1,c2=st.columns([1,2])
                    with c1:
                        done=st.checkbox('Completed',value=bool(saved.get('completed')),key=f'done_{pid}_{index}')
                        owner=st.text_input('Completed by / responsible scientist',value=saved.get('owner') or '',key=f'owner_{pid}_{index}')
                        completed_on=st.date_input('Completion date',value=date.fromisoformat(saved['completed_on']) if saved.get('completed_on') else date.today(),key=f'on_{pid}_{index}')
                    with c2:
                        data_location=st.text_input('Data URL, folder or analysis location',value=saved.get('data_location') or '',key=f'loc_{pid}_{index}')
                        evidence=st.text_input('Relevant file, scan ID, reconstruction series or batch ID',value=saved.get('evidence') or '',key=f'evid_{pid}_{index}')
                        notes=st.text_area('Notes / issues / output summary',value=saved.get('notes') or '',height=70,key=f'snote_{pid}_{index}')
                    entered.append((stage,dict(completed=int(done),owner=owner,completed_on=completed_on.isoformat() if done else None,data_location=data_location,evidence=evidence,notes=notes,updated_at=datetime.now().isoformat(timespec='seconds'))))
            if st.form_submit_button('Save checklist and data links',type='primary',icon=':material/checklist:'):
                for stage,value in entered:store.upsert_stage('study_checklist','project_id',pid,stage,value)
                st.success('Checklist saved.');st.rerun()
    with t3:
        try:
            st.download_button('Download printable study summary (PDF)',build_study_summary(p,plan,steps,[x for x in batches if x.get('project_id')==pid]),file_name=f"PET_Study_Summary_{pid}.pdf",mime='application/pdf',icon=':material/picture_as_pdf:',type='primary')
        except Exception as ex:st.warning('Study PDF could not be generated: '+str(ex))
        st.subheader(p['title'])
        st.caption('Principal investigator: '+(p.get('principal_investigator') or 'Not specified'))
        for label,key in [('Objective','objective'),('Model / cohorts','model'),('Groups / controls','groups'),('Imaging schedule','scan_schedule'),('Analysis plan','analysis_plan'),('Endpoints','outcome_measures'),('Current findings','current_summary'),('Next steps','next_steps'),('Risks','risks')]:
            if plan.get(key):st.markdown(f'**{label}**');st.write(plan[key])
        if not plan:st.info('The design summary will appear here once you save the Study plan.')
        st.markdown('#### Main study data location');location_link(plan.get('data_root'))
        st.markdown('#### Experimental milestones and evidence')
        for stage in STUDY_STAGES:
            saved=stage_map.get(stage,{})
            symbol='✓' if saved.get('completed') else '○'
            with st.expander(f'{symbol}  {stage}'):
                if saved.get('completed_on'):st.caption('Completed: '+saved['completed_on'])
                if saved.get('notes'):st.write(saved['notes'])
                if saved.get('evidence'):st.caption('Evidence: '+saved['evidence'])
                location_link(saved.get('data_location'))
        my_b=[x for x in batches if x.get('project_id')==pid]
        if my_b:
            st.markdown('#### Linked radiochemistry preparations')
            st.dataframe(pd.DataFrame([{'Batch':x['batch_code'],'Tracer':x.get('tracer'),'Radionuclide':x.get('radionuclide'),'Status':x.get('status'),'QC':x.get('qc_status')} for x in my_b]),hide_index=True,use_container_width=True)


def radiochemistry_page(store,projects):
    st.title('Radiochemistry & batch preparation')
    st.caption('Link a tracer preparation to a PET project, document synthesis and QC, and record material handover.')
    all_batches=store.records('radiochem_batches')
    all_elutions=store.records('ga68_elutions',order='elution_at DESC')
    a,b,c=st.columns(3)
    a.metric('Registered batches',len(all_batches))
    b.metric('Linked to PET studies',sum(x['project_id'] is not None for x in all_batches))
    c.metric('QC recorded',sum(bool(x.get('qc_status') and x['qc_status']!='Not assessed') for x in all_batches))
    t1,t2,t3=st.tabs(['Batch register','Preparation checklist','Project linkage & overview'])
    with t1:
        if all_batches:
            st.dataframe(pd.DataFrame([{'Batch':r['batch_code'],'Project':next((p['title'] for p in projects if p['id']==r['project_id']),'-'),'Tracer':r['tracer'],'Radionuclide':r['radionuclide'],'Planned date':r['scheduled_date'],'Activity (MBq)':r['activity_end_mbq'],'QC':r['qc_status'],'State':r['status']} for r in all_batches]),hide_index=True,use_container_width=True)
        options=[None]+all_batches
        idx=st.selectbox('Batch record to edit (or create)',range(len(options)),format_func=lambda i:'Create a new batch' if i==0 else options[i]['batch_code'],key='rc_select_batch')
        old=options[idx] or {}
        with st.form(f'rc_batch_{idx}'):
            c1,c2=st.columns(2)
            with c1:
                batch_code=text('Batch identifier *',old.get('batch_code'))
                linked=select_with_none('Linked PET project',projects,lambda p:p['title'],key=f'rc_pid_{idx}',selected_id=old.get('project_id'))
                radionuclide=text('Radionuclide (e.g. Ga-68, F-18)',old.get('radionuclide'))
                tracer=text('Radiopharmaceutical / product',old.get('tracer'))
                linked_elution=select_with_none('Related Ga-68 generator elution (optional)',all_elutions,lambda e:e['generator_name']+' | '+e['elution_at']+' | '+str(e.get('activity_mbq') or '-')+' MBq',key=f'rc_elution_{idx}',selected_id=old.get('elution_id'))
                scheduled=st.date_input('Planned batch date',value=date.fromisoformat(old['scheduled_date']) if old.get('scheduled_date') else date.today(),key=f'rc_date_{idx}')
                operator=text('Responsible radiochemist',old.get('operator'))
                requested=st.number_input('Requested activity (MBq)',min_value=0.0,value=float(old.get('requested_mbq') or 0),key=f'rc_req_{idx}')
                measured=st.number_input('Final measured activity (MBq)',min_value=0.0,value=float(old.get('activity_end_mbq') or 0),key=f'rc_act_{idx}')
            with c2:
                synth=text('Synthesis / labelling method',old.get('synthesis_method'),True)
                precursor=text('Precursor / starting material',old.get('precursor'))
                synth_start=text('Synthesis started (time/reference)',old.get('synthesis_start'))
                synth_end=text('Synthesis ended (time/reference)',old.get('synthesis_end'))
                yield_=st.number_input('Decay-corrected yield (%) (if measured)',min_value=0.0,max_value=200.0,value=float(old.get('decay_corrected_yield_pct') or 0),key=f'rc_yield_{idx}')
                purity=st.number_input('Radiochemical purity (%) (if measured)',min_value=0.0,max_value=100.0,value=float(old.get('rcp_pct') or 0),key=f'rc_rcp_{idx}')
                ph=text('pH / QC findings',old.get('ph'))
                qc_status=st.selectbox('QC status',['Not assessed','In progress','Passed','Failed','Requires review'],index=['Not assessed','In progress','Passed','Failed','Requires review'].index(old.get('qc_status')) if old.get('qc_status') in ['Not assessed','In progress','Passed','Failed','Requires review'] else 0,key=f'rc_qc_{idx}')
                status=st.selectbox('Batch status',['Planned','In progress','Prepared','QC pending','Released by authorised officer','Cancelled'],index=['Planned','In progress','Prepared','QC pending','Released by authorised officer','Cancelled'].index(old.get('status')) if old.get('status') in ['Planned','In progress','Prepared','QC pending','Released by authorised officer','Cancelled'] else 0,key=f'rc_status_{idx}')
                release_authorised_by=text('Person authorising release (if applicable)',old.get('release_authorised_by'))
                release_datetime=text('Release date/time (if applicable)',old.get('release_datetime'))
                record_link=text('Batch sheet / chromatogram / QC data location',old.get('record_link'))
            notes=st.text_area('Batch preparation notes',old.get('notes') or '')
            if st.form_submit_button('Save radiochemistry batch',type='primary',icon=':material/save:'):
                if not batch_code.strip():st.error('Enter a batch identifier.')
                elif status=='Released by authorised officer' and (qc_status!='Passed' or not release_authorised_by.strip()):
                    st.error('To record a batch as released, enter passed QC and the authorising officer. PET-RMS does not itself validate or authorise release.')
                else:
                    values=dict(batch_code=batch_code.strip(),project_id=linked,elution_id=linked_elution,radionuclide=radionuclide,tracer=tracer,scheduled_date=scheduled.isoformat(),operator=operator,requested_mbq=requested or None,activity_end_mbq=measured or None,synthesis_method=synth,precursor=precursor,synthesis_start=synth_start,synthesis_end=synth_end,decay_corrected_yield_pct=yield_ or None,rcp_pct=purity or None,ph=ph,qc_status=qc_status,status=status,release_authorised_by=release_authorised_by,release_datetime=release_datetime,record_link=record_link,notes=notes,updated_at=datetime.now().isoformat(timespec='seconds'))
                    try:
                        if old:store.save('radiochem_batches',values,old['id'])
                        else:store.save('radiochem_batches',dict(values,created_at=datetime.now().isoformat(timespec='seconds')))
                        st.success('Radiochemistry batch saved.');st.rerun()
                    except Exception as ex:st.error(f'Unable to save: {ex}')
    with t2:
        if not all_batches:st.info('Create a batch on the Batch register tab first.')
        else:
            chosen=st.selectbox('Batch for preparation workflow',range(len(all_batches)),format_func=lambda i:all_batches[i]['batch_code'],key='rc_steps_batch')
            batch=all_batches[chosen];previous={s['stage']:s for s in store.records('batch_checklist','batch_id=?',(batch['id'],))}
            done=sum(bool(previous.get(s,{}).get('completed')) for s in BATCH_STAGES)
            st.progress(done/len(BATCH_STAGES));st.caption(f'{done} of {len(BATCH_STAGES)} stages recorded complete')
            with st.form(f'rc_batch_steps_{batch["id"]}'):
                new=[]
                for i,stage in enumerate(BATCH_STAGES):
                    prev=previous.get(stage,{})
                    a,b,c=st.columns([2,1.1,1.8])
                    with a:flag=st.checkbox(stage,value=bool(prev.get('completed')),key=f'rc_step_flag_{batch["id"]}_{i}')
                    with b:who=st.text_input('Performed by',prev.get('performed_by') or '',key=f'rc_step_owner_{batch["id"]}_{i}')
                    with c:note=st.text_input('Evidence / notes',prev.get('notes') or '',key=f'rc_step_note_{batch["id"]}_{i}')
                    new.append((stage,dict(completed=int(flag),performed_by=who,completed_on=date.today().isoformat() if flag and not prev.get('completed_on') else (prev.get('completed_on') if flag else None),notes=note)))
                if st.form_submit_button('Save preparation checklist',type='primary'):
                    for stage,value in new:store.upsert_stage('batch_checklist','batch_id',batch['id'],stage,value)
                    st.success('Preparation checklist saved.');st.rerun()
            st.warning('Completing the QC/release checklist is a tracking record only; it does not substitute for validated QC or authorised radiopharmaceutical release.')
    with t3:
        st.markdown('#### PET and Radiochemistry connections')
        for p in projects:
            linked=[b for b in all_batches if b['project_id']==p['id']]
            if not linked:continue
            with st.expander(f"{p['title']}  |  {len(linked)} batch(es)"):
                for batch in linked:
                    st.markdown(f"**{clean(batch['batch_code'])}** · {clean(batch.get('tracer'))} · {clean(batch.get('status'))}")
                    st.caption('Batch QC: '+(batch.get('qc_status') or 'Not assessed'))
                    if batch.get('elution_id'):
                        matched=next((e for e in all_elutions if e['id']==batch['elution_id']),None)
                        if matched:st.caption('Source Ga-68 elution: '+matched['generator_name']+' | '+matched['elution_at'])
                    location_link(batch.get('record_link'))


def generator_page(store):
    st.title('Ga-68 generator | Elutions & yield')
    st.caption('Track generator performance and import elution logs from Excel or CSV. Recorded activities are as entered; no automatic decay correction is performed.')
    old=store.records('ga68_elutions',order='elution_at DESC,id DESC')
    t1,t2,t3=st.tabs(['Performance dashboard','Record an elution','Import generator logs'])
    with t1:
        if old:
            names=sorted({r['generator_name'] for r in old})
            selected=st.selectbox('Generator',names,key='gen_filter')
            selected_rows=sorted([r for r in old if r['generator_name']==selected],key=lambda r:r['elution_at'])
            valid_y=[r['yield_pct'] for r in selected_rows if r.get('yield_pct') is not None]
            a,b,c=st.columns(3);a.metric('Elutions',len(selected_rows));b.metric('Latest yield',f"{selected_rows[-1]['yield_pct']:.1f}%" if selected_rows[-1].get('yield_pct') is not None else 'Not recorded');c.metric('Mean yield',f'{sum(valid_y)/len(valid_y):.1f}%' if valid_y else 'Not recorded')
            fig=go.Figure()
            times=[r['elution_at'] for r in selected_rows]
            fig.add_trace(go.Scatter(x=times,y=[r['activity_mbq'] for r in selected_rows],mode='lines+markers',name='Eluted activity (MBq)',line=dict(color='#087F85',width=3),marker=dict(size=9)))
            if valid_y:
                fig.add_trace(go.Scatter(x=times,y=[r.get('yield_pct') for r in selected_rows],mode='lines+markers',name='Yield (%)',yaxis='y2',line=dict(color='#B27625',width=2,dash='dot')))
            fig.update_layout(template='plotly_white',height=370,margin=dict(t=25,b=35,l=45,r=70),xaxis_title='Elution date',yaxis_title='Activity (MBq)',yaxis2=dict(title='Yield (%)',overlaying='y',side='right',showgrid=False),legend=dict(orientation='h',y=-.22),paper_bgcolor='#FFFFFF',plot_bgcolor='#FFFFFF',font=dict(color='#243C52'))
            st.plotly_chart(fig,use_container_width=True)
            st.dataframe(pd.DataFrame(selected_rows).drop(columns=['unique_hash'],errors='ignore'),hide_index=True,use_container_width=True)
        else:st.info('No generator elutions have been recorded. Add one manually or import an Excel/CSV file.')
    with t2:
        with st.form('add_elution'):
            a,b=st.columns(2)
            with a:
                generator=st.text_input('Generator ID / serial *')
                edate=st.date_input('Date of elution',value=date.today())
                etime=st.time_input('Time of elution',value=datetime.now().time().replace(second=0,microsecond=0))
                activity=st.number_input('Eluted activity (MBq)',min_value=0.0,step=10.0)
                expected=st.number_input('Expected activity (MBq), optional',min_value=0.0,step=10.0)
            with b:
                yield_entry=st.number_input('Reported yield (%) (0 if unknown)',min_value=0.0,max_value=200.0,step=0.5)
                volume=st.number_input('Elution volume (mL)',min_value=0.0,step=0.1)
                breakthrough=st.number_input('Ge-68 breakthrough (%) if measured',min_value=0.0,step=0.001,format='%.4f')
                notes=st.text_area('Notes / assay reference')
            if st.form_submit_button('Save elution record',type='primary'):
                if not generator.strip():st.error('Generator ID is required.')
                elif activity<=0:st.error('Measured activity must be positive.')
                else:
                    row=dict(generator_name=generator,elution_at=f'{edate} {etime:%H:%M}',activity_mbq=activity,expected_mbq=expected or None,yield_pct=yield_entry or None,volume_ml=volume or None,breakthrough_pct=breakthrough or None,notes=notes)
                    result=store.add_elution(row)
                    if result:st.success('Elution recorded.');st.rerun()
                    else:st.warning('Duplicate elution: matching generator, time and activity already recorded.')
    with t3:
        st.download_button('Download Excel elution template',sample_elution_template(),file_name='Ga68_Elution_Import_Template.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',icon=':material/download:')
        up=st.file_uploader('Upload a generator log (.xlsx or .csv)',type=['xlsx','csv'],key='generator_spreadsheet')
        if up:
            try:
                source=pd.read_excel(up) if up.name.lower().endswith('.xlsx') else pd.read_csv(up)
                st.dataframe(source.head(15),hide_index=True,use_container_width=True)
                options=['Do not import']+list(source.columns)
                hints={'elution_at':'date','generator_name':'generator','activity_mbq':'activity','expected_mbq':'expected','yield_pct':'yield','volume_ml':'volume','breakthrough_pct':'breakthrough','notes':'notes'}
                mapping={}
                c1,c2=st.columns(2)
                for i,(key,hint) in enumerate(hints.items()):
                    guess=next((j+1 for j,c in enumerate(source.columns) if hint in str(c).lower()),0)
                    with (c1 if i%2==0 else c2):
                        choice=st.selectbox(key.replace('_',' ').title(),options,index=guess,key=f'genmap_{key}')
                        mapping[key]=None if choice=='Do not import' else choice
                default_generator=st.text_input('Default generator ID (for rows without a generator column)',key='gen_imp_default')
                if not mapping['elution_at'] or not mapping['activity_mbq']:
                    st.warning('Map at least elution date/time and measured activity.')
                else:
                    if st.checkbox('I reviewed the column mapping and want to import these elutions',key='generator_import_confirm'):
                        if st.button('Import generator records',type='primary'):
                            added,dup,invalid=store.import_elutions(source,mapping,default_generator)
                            st.success(f'Imported {added}. Duplicates skipped: {dup}. Rows needing review: {len(invalid)}.')
                            if invalid:st.warning('Rows not imported (sheet row numbers): '+', '.join(map(str,invalid[:30])))
            except Exception as ex:st.error(f'Cannot process generator file: {ex}')


def _initials_section(store,record_id,role,details):
    """An intentional mark is saved with its timestamp, not as official authorisation."""
    is_clear=role=='clearance'
    label='Independent S8/LRSO officer' if is_clear else 'Originator'
    st.markdown(f'#### {label} — initials')
    st.caption('Initials are an acknowledgement mark, not a verified digital signature. Confirm with your RSO whether initials meet the institutional form requirements.')
    current=details.get(f'{role}_initials') or ''
    initials=st.text_input('Enter your own initials (1–6 letters)',value=current,
             max_chars=6,key=f'initials_{role}_{record_id}').strip().upper()
    acknow=st.checkbox('These are my initials. I am completing my own section.',key=f'init_ack_{role}_{record_id}')
    if is_clear:
        indep=st.checkbox('I am the authorised independent S8/LRSO officer, not the originator.',key=f'init_ind_{record_id}')
        acknow=acknow and indep
    if st.button('Record initials and date',key=f'save_initials_{role}_{record_id}',
                 disabled=not acknow,icon=':material/check_circle:'):
        import re
        if not re.fullmatch('[A-Z]{1,6}',initials):
            st.error('Use 1–6 letters only.');return False
        if is_clear:
            if not details.get('clearance_name') or not details.get('clearance_license'):
                st.error('Save the independent officer name and licence first.');return False
            if (details.get('clearance_name') or '').strip().casefold()==(details.get('originator_name') or '').strip().casefold():
                st.error('The clearance officer must not be the originator.');return False
        details[f'{role}_initials']=initials
        details[f'{role}_initialled_on']=datetime.now().strftime('%d/%m/%Y %H:%M')
        # Invalidate any old image-based mark for this role to prevent double display.
        details.pop(f'{role}_signature_path',None)
        store.save('transport_records',dict(details_json=json.dumps(details),
            updated_at=datetime.now().isoformat(timespec='seconds')),record_id)
        return True
    return False


def transport_page(store,projects):
    st.title('Radioactive material transport & clearance')
    st.caption('Create and revise activity movements, record initials, and archive both original-template PDFs by version. All saved requests remain in the Transport archive.')
    st.warning('Exports reproduce your original supplied PDF forms, with prior example data and signatures removed. The source declaration still refers to the 2014 transport code; verify the locally applicable code, package classification, signing and RSO clearance before movement. The software does not authorise transport.')
    batches=store.records('radiochem_batches')
    records=store.records('transport_records')
    # Use stable record IDs rather than list indices. After creating a record,
    # reopen that saved record on the next rerun so PDF buttons are visible.
    option_ids=[None]+[r['id'] for r in records]
    selected_id=st.session_state.get('transport_focus_id')
    default_index=option_ids.index(selected_id) if selected_id in option_ids else 0
    picker_key=f'transport_request_picker_v3_{st.session_state.get("transport_picker_revision",0)}'
    ci=st.selectbox('Select a saved movement or create a new request',option_ids,
        index=default_index,key=picker_key,
        format_func=lambda ident:'Create new requisition / transport request' if ident is None else
        next((f"{r['reference'] or ('Request #'+str(ident))} — {r.get('transport_date') or 'Date not set'}" for r in records if r['id']==ident),f'Request #{ident}'))
    item=next((r for r in records if r['id']==ci),{}) if ci is not None else {}
    d=fields_from_transport(item)
    if st.session_state.pop('transport_saved_notice',False):
        st.success('Request saved and reopened. The two PDF download buttons are available below.')
    if item:
        tab_export,tab_edit,tab_sign=st.tabs(['1. Download PDFs','2. Request details','3. Initials / RSO'])
    else:
        tab_edit,tab_export,tab_sign=st.tabs(['1. Request details','2. Download PDFs','3. Initials / RSO'])
    with tab_edit:
        with st.form(f'transport_edit_{ci}'):
            st.subheader('1 · Movement and activity requisition')
            a,b=st.columns(2)
            with a:
                reference=st.text_input('Request / consignor reference *',value=item.get('reference') or '')
                pid=select_with_none('Linked PET project',projects,lambda p:p['title'],key=f'trp_pid_{ci}',selected_id=item.get('project_id'))
                batch_id=select_with_none('Radiochemistry batch (optional)',batches,lambda x:x['batch_code'],key=f'trp_batch_{ci}',selected_id=item.get('batch_id'))
                linked_batch=next((x for x in batches if x['id']==batch_id),None)
                transport_date=st.date_input('Intended transport date',value=date.fromisoformat(item['transport_date']) if item.get('transport_date') else date.today(),key=f'trp_dt_{ci}')
                isotope=text('Radionuclide / tracer *',d.get('isotope') or (linked_batch.get('radionuclide') if linked_batch else ''))
                activity_mbq=st.number_input('Activity requested / consigned (MBq)',min_value=0.0,value=float(d.get('activity_mbq') or (linked_batch.get('activity_end_mbq') if linked_batch else 0) or 0),key=f'trp_mbq_{ci}')
                physical_form=text('Physical and chemical form',d.get('physical_form'))
                description=text('Description of item (activity, isotope, physical form)',d.get('description'),True)
                origin=text('Origin building and room (editable default for clearance certificate)',d.get('origin') or DEFAULT_ORIGIN)
                destination=text('Destination building and room (editable default for clearance certificate)',d.get('destination') or DEFAULT_DESTINATION)
                origin_class=st.selectbox('Origin laboratory classification',['Not selected','Low Level','Medium Level'],index=['Not selected','Low Level','Medium Level'].index(d.get('origin_class')) if d.get('origin_class') in ['Not selected','Low Level','Medium Level'] else 0,key=f'trp_ocl_{ci}')
                destination_class=st.selectbox('Destination laboratory classification',['Not selected','Low Level','Medium Level'],index=['Not selected','Low Level','Medium Level'].index(d.get('destination_class')) if d.get('destination_class') in ['Not selected','Low Level','Medium Level'] else 0,key=f'trp_dcl_{ci}')
                destination_officer=text('Responsible officer at destination (notified / accepting)',d.get('destination_officer'))
            with b:
                consignor=text('Consignor / sender name and address (editable default)',d.get('consignor') or DEFAULT_CONSIGNOR,True)
                consignee=text('Consignee / receiver name and address (editable default)',d.get('consignee') or DEFAULT_CONSIGNEE,True)
                transport_company=text('Transporting company / carrier',d.get('transport_company') or DEFAULT_CARRIER)
                transport_mode=st.selectbox('Transport mode',['Road','Rail','Inland waterways','Other'],index=['Road','Rail','Inland waterways','Other'].index(d.get('transport_mode')) if d.get('transport_mode') in ['Road','Rail','Inland waterways','Other'] else 0,key=f'trp_mode_{ci}')
                un_number=text('UN number (RSO / competent classification)',d.get('un_number'))
                shipping_name=text('Proper shipping name',d.get('shipping_name'),True)
                package_type=text('Package type (e.g. Type A; RSO to confirm)',d.get('package_type'))
                package_category=st.selectbox('Package category (requires actual measurement and RSO confirmation)',['Unconfirmed','I-WHITE','II-YELLOW','III-YELLOW','Other'],index=['Unconfirmed','I-WHITE','II-YELLOW','III-YELLOW','Other'].index(d.get('package_category')) if d.get('package_category') in ['Unconfirmed','I-WHITE','II-YELLOW','III-YELLOW','Other'] else 0,key=f'trp_pkgcat_{ci}')
                st.caption('Transport index: calculated automatically from the maximum measured dose rate at 1 m. It is not manually entered.')
                number_packages=st.number_input('Number of packages',min_value=1,max_value=1000,value=int(d.get('number_packages') or 1),key=f'trp_np_{ci}')
                authority_certificate=text('Competent authority certificate (if applicable)',d.get('authority_certificate'))
                exclusive_use=st.selectbox('Exclusive use',['Unconfirmed','No','Yes'],index=['Unconfirmed','No','Yes'].index(d.get('exclusive_use')) if d.get('exclusive_use') in ['Unconfirmed','No','Yes'] else 0,key=f'trp_exc_{ci}')
                handling_notes=text('Additional handling arrangements',d.get('handling_notes'),True)
            st.subheader('2 · Originator details')
            a,b,c=st.columns(3)
            with a:originator_name=text('Name of originator',d.get('originator_name'))
            with b:originator_role=text('Position / title',d.get('originator_role'))
            with c:originator_phone=text('Phone',d.get('originator_phone'))
            st.subheader('3 · Radiation and contamination measurements (enter measured values)')
            m1,m2,m3,m4=st.columns(4)
            with m1:dose_background=text('Background dose rate (µSv/h)',d.get('dose_background'))
            with m2:dose_contact=text('Peak contact dose rate (µSv/h)',d.get('dose_contact'))
            with m3:dose_1m=text('Maximum measured dose rate at 1 metre (µSv/h)',d.get('dose_1m'))
            with m4:radiation_type=text('Dose-rate radiation type (β/γ, γ, n/γ)',d.get('radiation_type'))
            m1,m2,m3=st.columns(3)
            with m1:contamination_background=text('Background contamination (cps)',d.get('contamination_background'))
            with m2:contamination_fixed=text('Net fixed surface contamination (cps)',d.get('contamination_fixed'))
            with m3:contamination_nonfixed=text('Net non-fixed surface contamination (cps)',d.get('contamination_nonfixed'))
            contamination_radiation_type=text('Contamination radiation type (α, β/γ, γ)',d.get('contamination_radiation_type'),help='Separate from the dose-rate radiation-type checkboxes on the clearance form.')
            st.caption('Instrument details appear in the original clearance-form instrument table.')
            dose_legacy=(d.get('dose_meter') or '').split('|')
            contam_legacy=(d.get('contamination_meter') or '').split('|')
            def _legacy(parts,i):return parts[i].strip() if i<len(parts) else ''
            instrument_columns=st.columns(4)
            with instrument_columns[0]:dose_meter_model=text('Dose meter model',d.get('dose_meter_model',_legacy(dose_legacy,0)))
            with instrument_columns[1]:dose_meter_probe=text('Dose meter probe',d.get('dose_meter_probe',_legacy(dose_legacy,1)))
            with instrument_columns[2]:dose_meter_serial=text('Dose meter serial / MTE',d.get('dose_meter_serial',_legacy(dose_legacy,2)))
            with instrument_columns[3]:dose_meter_calibration=text('Dose meter calibration date',d.get('dose_meter_calibration',_legacy(dose_legacy,3)))
            instrument_columns=st.columns(4)
            with instrument_columns[0]:contamination_meter_model=text('Contamination monitor model',d.get('contamination_meter_model',_legacy(contam_legacy,0)))
            with instrument_columns[1]:contamination_meter_probe=text('Contamination monitor probe',d.get('contamination_meter_probe',_legacy(contam_legacy,1)))
            with instrument_columns[2]:contamination_meter_serial=text('Contamination monitor serial / MTE',d.get('contamination_meter_serial',_legacy(contam_legacy,2)))
            with instrument_columns[3]:contamination_meter_calibration=text('Contamination monitor calibration date',d.get('contamination_meter_calibration',_legacy(contam_legacy,3)))
            ti_exception=st.checkbox('Apply permitted small-TI exception (raw TI ≤ 0.05 → 0.0; RSO to confirm)',value=bool(d.get('ti_use_small_value_exception',False)),help='Default is conservative upward rounding. Select only if authorised for this package and applicable transport code.')
            try:
                calc_preview=calculate_transport_index(dose_1m,ti_exception)
                if calc_preview:
                    st.info(f'Automatic TI: {calc_preview[0]:.4g} before rounding → **{calc_preview[1]:.1f}** for reporting, based on the 1-metre measurement. RSO confirmation is still required.')
                else:
                    st.info('TI will be calculated once a maximum 1-metre dose-rate measurement is entered.')
            except ValueError as problem:
                st.error(str(problem))
            status=st.selectbox('Request status',['Draft','Awaiting measurements','Awaiting independent clearance','Submitted for RSO review','RSO review completed (recorded)'],index=['Draft','Awaiting measurements','Awaiting independent clearance','Submitted for RSO review','RSO review completed (recorded)'].index(item.get('status')) if item.get('status') in ['Draft','Awaiting measurements','Awaiting independent clearance','Submitted for RSO review','RSO review completed (recorded)'] else 0,key=f'trp_status_{ci}')
            if st.form_submit_button('Save movement request',type='primary',icon=':material/save:'):
                try:
                    measured_ti=calculate_transport_index(dose_1m,ti_exception)
                except ValueError as problem:
                    st.error(str(problem))
                    measured_ti=None
                    invalid_ti=True
                else:
                    invalid_ti=False
                if invalid_ti:
                    pass
                elif not reference.strip() or not isotope.strip():st.error('Reference and radionuclide are required.')
                elif status in ('Submitted for RSO review','RSO review completed (recorded)') and measured_ti is None:
                    st.error('Enter the measured maximum 1-metre dose rate before submitting this requisition for review.')
                else:
                    transport_index=str(measured_ti[1]) if measured_ti is not None else ''
                    details=dict(d,reference=reference.strip(),isotope=isotope,activity_mbq=activity_mbq or None,physical_form=physical_form,description=description,origin=origin,destination=destination,origin_class=origin_class,destination_class=destination_class,destination_officer=destination_officer,consignor=consignor,consignee=consignee,transport_company=transport_company,transport_mode=transport_mode,un_number=un_number,shipping_name=shipping_name,package_type=package_type,package_category=package_category,transport_index=transport_index,ti_use_small_value_exception=ti_exception,number_packages=number_packages,authority_certificate=authority_certificate,exclusive_use=exclusive_use,handling_notes=handling_notes,originator_name=originator_name,originator_role=originator_role,originator_phone=originator_phone,dose_background=dose_background,dose_contact=dose_contact,dose_1m=dose_1m,radiation_type=radiation_type,contamination_background=contamination_background,contamination_fixed=contamination_fixed,contamination_nonfixed=contamination_nonfixed,contamination_radiation_type=contamination_radiation_type,dose_meter_model=dose_meter_model,dose_meter_probe=dose_meter_probe,dose_meter_serial=dose_meter_serial,dose_meter_calibration=dose_meter_calibration,contamination_meter_model=contamination_meter_model,contamination_meter_probe=contamination_meter_probe,contamination_meter_serial=contamination_meter_serial,contamination_meter_calibration=contamination_meter_calibration)
                    now=datetime.now().isoformat(timespec='seconds')
                    try:
                        saved_id=store.save('transport_records',dict(reference=reference.strip(),project_id=pid,batch_id=batch_id,transport_date=transport_date.isoformat(),status=status,details_json=json.dumps(details),created_at=item.get('created_at') or now,updated_at=now),item.get('id'))
                        st.session_state['transport_focus_id']=saved_id
                        st.session_state['transport_picker_revision']=st.session_state.get('transport_picker_revision',0)+1
                        st.session_state['transport_saved_notice']=True
                        st.rerun()
                    except Exception as err:st.error(f'Unable to save request: {err}')
    if not item:
        with tab_export:
            st.info('Save a movement under **1. Request details** first. The two original-layout PDF download buttons will then appear here.')
        with tab_sign:
            st.info('Save a movement before adding initials or independent clearance details.')
        return
    with tab_export:
        st.subheader('Download original-layout forms for RSO submission')
        st.caption('The two PDFs below are generated directly from the CURRENT SAVED REQUEST. You do not need to archive them first. The output retains the full original page artwork and checkboxes.')
        try:
            checked_ti=calculate_transport_index(d.get('dose_1m'),bool(d.get('ti_use_small_value_exception',False)))
        except ValueError as error:
            st.error('Invalid measured 1-metre dose rate: '+str(error))
            checked_ti=None
        required={'Radionuclide':d.get('isotope'),'Activity':d.get('activity_mbq'),
            'Origin':d.get('origin'),'Destination':d.get('destination'),
            'Transport category':d.get('package_category') not in ('','Unconfirmed',None),
            'Measured TI':checked_ti is not None,'Consignor':d.get('consignor'),
            'Consignee':d.get('consignee')}
        missing=[label for label,value in required.items() if not value]
        if missing:
            st.warning('Draft only. Confirm before sending to RSO: '+', '.join(missing)+'.')
        if not d.get('clearance_initials'):
            st.info('The independent officer section is blank unless that officer has entered their own initials. Exporting a PDF does not certify movement clearance.')
        import re
        safe_ref=re.sub(r'[^A-Za-z0-9_-]+','_',str(item.get('reference') or ('request_'+str(item['id'])))).strip('_')[:65] or f'request_{item["id"]}'
        try:
            declaration_bytes=build_transport_pdf(d,'declaration')
            clearance_bytes=build_transport_pdf(d,'clearance')
        except Exception as err:
            st.error('Could not generate the original-layout PDF files: '+str(err))
            declaration_bytes=clearance_bytes=None
        if declaration_bytes is not None and clearance_bytes is not None:
            left,right=st.columns(2)
            with left:
                st.markdown('**Consignor declaration**')
                st.caption('Original two-page Class 7 declaration, using your saved address and movement information.')
                st.download_button('Download consignor declaration (PDF)',declaration_bytes,
                    file_name=f'{safe_ref}_Consignor_Declaration.pdf',mime='application/pdf',
                    type='primary',icon=':material/download:',key=f'download_live_decl_{item["id"]}',
                    use_container_width=True)
            with right:
                st.markdown('**Contamination clearance certificate**')
                st.caption('Original one-page clearance form, showing the entered measurements and calculated TI.')
                st.download_button('Download clearance certificate (PDF)',clearance_bytes,
                    file_name=f'{safe_ref}_Contamination_Clearance.pdf',mime='application/pdf',
                    type='primary',icon=':material/download:',key=f'download_live_clear_{item["id"]}',
                    use_container_width=True)
            with st.expander('Preview the first page of each completed PDF',expanded=False):
                try:
                    import fitz
                    for title,data in [('Consignor declaration',declaration_bytes),('Clearance certificate',clearance_bytes)]:
                        pdf=fitz.open(stream=data,filetype='pdf')
                        pix=pdf[0].get_pixmap(matrix=fitz.Matrix(1.35,1.35),alpha=False)
                        st.markdown('**'+title+'**')
                        st.image(pix.tobytes('png'),use_container_width=True)
                        pdf.close()
                except Exception as err:
                    st.caption('PDF preview unavailable: '+str(err)+'. The download buttons above remain available.')
        st.divider()
        st.subheader('Archive this document set')
        st.caption('Once downloaded, you can also save BOTH PDFs as an immutable, numbered version for your transport register. This step is optional for downloading.')
        if st.button('Generate and archive both PDFs',type='secondary',key=f'archive_pdfset_{item["id"]}',
                icon=':material/archive:',disabled=declaration_bytes is None or clearance_bytes is None):
            try:
                version=store.archive_transport_pdf_set(item['id'],{
                    'declaration':declaration_bytes,'clearance':clearance_bytes})
                st.session_state['last_archived_transport']=f'Archived both original-layout PDFs as version {version}.'
                st.rerun()
            except Exception as err:st.error('Unable to archive PDF set: '+str(err))
        if st.session_state.get('last_archived_transport'):
            st.success(st.session_state.pop('last_archived_transport'))
        all_documents=store.records('transport_documents','transport_id=?',(item['id'],),order='version DESC,id')
        if all_documents:
            versions=sorted({r['version'] for r in all_documents},reverse=True)
            version=st.selectbox('Previous archived document version',versions,key=f'export_vers_{item["id"]}')
            cols=st.columns(2)
            for col,kind in zip(cols,('declaration','clearance')):
                archived=next((r for r in all_documents if r['version']==version and r['document_type']==kind),None)
                with col:
                    if archived and Path(archived['archive_path']).is_file():
                        st.download_button(f'Download archived {kind} v{version}',
                            data=Path(archived['archive_path']).read_bytes(),
                            file_name=archived['file_name'],mime='application/pdf',
                            key=f'export_doc_{archived["id"]}',icon=':material/download:',use_container_width=True)
                    else:st.warning('Archived file missing from storage; restore it from your backup.')
        else:
            st.caption('No archived versions yet. Both current PDFs can still be downloaded above.')
        st.caption('These are draft documents based on your supplied forms; package classification, required signatures and independent RSO approval must be checked under the applicable local requirements.')

    with tab_sign:
        saved_id=item['id']
        if d.get('originator_initials'):
            st.success(f"Originator initials {d['originator_initials']} recorded on {d.get('originator_initialled_on') or 'date not recorded'}.")
        if _initials_section(store,saved_id,'originator',d):
            st.success('Initials recorded.');st.rerun()
        st.divider()
        st.markdown('#### Independent clearance officer')
        st.warning('Only an independently authorised S8-licensed person/LRSO may complete this section. An initials entry does not authenticate their identity or grant clearance.')
        with st.form(f'clearance_metadata_{saved_id}'):
            x,y=st.columns(2)
            with x:clearance_name=text('Clearance officer name',d.get('clearance_name'))
            with y:clearance_license=text('S8 licence number',d.get('clearance_license'))
            clearance_phone=text('Clearance officer phone',d.get('clearance_phone'))
            if st.form_submit_button('Save clearance officer details'):
                if clearance_name.strip().casefold()==(d.get('originator_name') or '').strip().casefold() and clearance_name.strip():
                    st.error('Clearance officer must be independent of the originator.')
                else:
                    d.update(clearance_name=clearance_name,clearance_license=clearance_license,clearance_phone=clearance_phone)
                    store.save('transport_records',dict(details_json=json.dumps(d),updated_at=datetime.now().isoformat(timespec='seconds')),saved_id)
                    st.success('Officer information recorded.');st.rerun()
        if d.get('clearance_initials'):
            st.success(f"Independent officer initials {d['clearance_initials']} recorded on {d.get('clearance_initialled_on') or 'date not recorded'}.")
        if _initials_section(store,saved_id,'clearance',d):
            st.success('Independent officer initials recorded.');st.rerun()

