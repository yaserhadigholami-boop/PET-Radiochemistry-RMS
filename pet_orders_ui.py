"""PET-RMS activity purchasing, supporting documents and transport archive pages.

The registers are administrative records, not evidence of supplier quality or radiation-safety clearance.
"""
from __future__ import annotations

import io
import json
import zipfile
from datetime import date, datetime, time
from pathlib import Path
import sqlite3
import uuid

import pandas as pd
import streamlit as st


def _project_pick(projects, key, selected_id=None):
    options=[None]+projects
    ix=next((i for i,x in enumerate(options) if x and x['id']==selected_id),0)
    selected=st.selectbox('Linked PET project',range(len(options)),index=ix,
        format_func=lambda i:'Not linked' if options[i] is None else options[i]['title'],key=key)
    return options[selected]['id'] if options[selected] else None


def _batch_pick(batches,key,selected_id=None):
    opts=[None]+batches
    ix=next((i for i,x in enumerate(opts) if x and x['id']==selected_id),0)
    selected=st.selectbox('Related Radiochemistry preparation batch',range(len(opts)),index=ix,
        format_func=lambda i:'Not linked' if opts[i] is None else opts[i]['batch_code'],key=key)
    return opts[selected]['id'] if opts[selected] else None


def _date(value):
    try:return date.fromisoformat(str(value)[:10])
    except (ValueError,TypeError):return date.today()


def _time(value):
    try:return time.fromisoformat(str(value)[11:16])
    except (ValueError,TypeError):return time(9,0)


def _timestamp(d,t):
    return datetime.combine(d,t).isoformat(timespec='minutes')


def _download_archived(row,key_prefix):
    target=Path(row['archive_path'])
    if not target.is_file():
        st.warning('The database entry is present, but the archived file is missing. Restore the uploads folder from backup.')
        return
    name=row.get('original_name') or row.get('file_name') or target.name
    mime='application/pdf' if target.suffix.lower()=='.pdf' else 'application/octet-stream'
    st.download_button(f'Download: {name}',target.read_bytes(),file_name=name,mime=mime,
                       icon=':material/download:',key=f'{key_prefix}_{row["id"]}')


def orders_page(store,projects):
    st.title('Activity orders')
    st.caption('Supplier orders for PET / Radiochemistry. Link an order to a research project and batch, record the requested delivery activity and retain its paperwork.')
    orders=store.records('activity_orders',order='order_date DESC,id DESC')
    c1,c2,c3,c4=st.columns(4)
    c1.metric('Orders recorded',len(orders))
    c2.metric('Requested / confirmed',sum((r.get('status') or '') in ('Requested','Confirmed') for r in orders))
    c3.metric('Delivered',sum(r.get('status')=='Delivered' for r in orders))
    c4.metric('Awaiting delivery',sum((r.get('status') or '') in ('Requested','Confirmed','Dispatched') for r in orders))
    st.divider()
    form_tab,archive_tab=st.tabs(['Order details','Orders & documents archive'])
    with form_tab:
        options=[None]+orders
        selected=st.selectbox('Choose order to edit',range(len(options)),
            format_func=lambda i:'Create a new supplier order' if i==0 else f"{options[i]['order_reference']} — {options[i]['company']} — {options[i]['radionuclide']}",
            key='order_record_selector')
        old=options[selected] or {}
        if not old and 'activity_order_new_ref' not in st.session_state:
            st.session_state['activity_order_new_ref']=f"ACT-{date.today():%Y%m%d}-{uuid.uuid4().hex[:4].upper()}"
        batches=store.records('radiochem_batches')
        status_options=['Planned','Requested','Confirmed','Dispatched','Delivered','Cancelled']
        with st.form(f'activity_order_{selected}'):
            st.subheader('Supplier and order reference')
            a,b,c=st.columns(3)
            with a:
                ref=st.text_input('Order / request reference *',value=old.get('order_reference') or st.session_state['activity_order_new_ref'])
                company=st.text_input('Supplier company *',value=old.get('company') or '',placeholder='e.g. commercial radiopharmaceutical supplier')
                company_contact=st.text_input('Supplier contact',value=old.get('company_contact') or '')
            with b:
                email=st.text_input('Supplier email',value=old.get('company_email') or '')
                phone=st.text_input('Supplier phone',value=old.get('company_phone') or '')
                purchase_order=st.text_input('Purchase order / quote number',value=old.get('purchase_order') or '')
            with c:
                project_id=_project_pick(projects,f'order_project_{selected}',old.get('project_id'))
                batch_id=_batch_pick(batches,f'order_batch_{selected}',old.get('batch_id'))
                selected_status=st.selectbox('Order status',status_options,
                    index=status_options.index(old.get('status')) if old.get('status') in status_options else 0)
            st.subheader('Radionuclide, activity and requested delivery')
            x,y,z=st.columns(3)
            with x:
                radionuclide=st.text_input('Radionuclide *',value=old.get('radionuclide') or '',placeholder='e.g. F-18, Ga-68, Zr-89')
                tracer=st.text_input('Radiopharmaceutical / chemical form',value=old.get('radiopharmaceutical') or '',placeholder='e.g. [18F]FDG')
                activity=st.number_input('Ordered activity (MBq)',min_value=0.0,value=float(old.get('activity_mbq') or 0.0),step=5.0)
                received_activity=st.number_input('Received activity (MBq) — optional',min_value=0.0,value=float(old.get('received_activity_mbq') or 0.0))
            with y:
                order_date=st.date_input('Order placed / requested date',value=_date(old.get('order_date')))
                delivery_date=st.date_input('Requested delivery date',value=_date(old.get('requested_delivery_at')))
                delivery_time=st.time_input('Requested delivery time',value=_time(old.get('requested_delivery_at')))
                cal_date=st.date_input('Activity calibration date',value=_date(old.get('calibration_at')))
                cal_time=st.time_input('Activity calibration time',value=_time(old.get('calibration_at')))
            with z:
                location=st.text_area('Delivery location / receiving facility',value=old.get('delivery_address') or '',height=95)
                transport_ref=st.text_input('Linked transport request reference (optional)',value=old.get('transport_reference') or '')
                owner=st.text_input('Ordered by / responsible person',value=old.get('assigned_to') or '')
                received_date=st.date_input('Date received (use only when delivered)',value=_date(old.get('received_at')))
                received_time=st.time_input('Time received',value=_time(old.get('received_at')))
            l,r=st.columns(2)
            with l:
                cost=st.number_input('Activity cost (AUD), optional',min_value=0.0,value=float(old.get('cost_aud') or 0.0),step=50.0)
                ship_cost=st.number_input('Transport / delivery cost (AUD), optional',min_value=0.0,value=float(old.get('shipping_cost_aud') or 0.0),step=10.0)
            with r:
                instructions=st.text_area('Special handling / calibration / receiving instructions',value=old.get('delivery_instructions') or '',height=90)
                notes=st.text_area('Additional notes / order confirmation',value=old.get('notes') or '',height=90)
            if st.form_submit_button('Save activity order',type='primary',icon=':material/save:'):
                if not ref.strip() or not company.strip() or not radionuclide.strip():
                    st.error('Please provide the order reference, company and radionuclide.')
                elif activity<=0:
                    st.error('Enter a positive requested activity in MBq.')
                else:
                    now=datetime.now().isoformat(timespec='seconds')
                    values=dict(order_reference=ref.strip(),company=company.strip(),company_contact=company_contact.strip(),
                        company_email=email.strip(),company_phone=phone.strip(),purchase_order=purchase_order.strip(),
                        project_id=project_id,batch_id=batch_id,status=selected_status,radionuclide=radionuclide.strip(),
                        radiopharmaceutical=tracer.strip(),activity_mbq=activity,
                        requested_delivery_at=_timestamp(delivery_date,delivery_time),
                        calibration_at=_timestamp(cal_date,cal_time),order_date=order_date.isoformat(),
                        delivery_address=location.strip(),transport_reference=transport_ref.strip(),
                        assigned_to=owner.strip(),cost_aud=cost or None,shipping_cost_aud=ship_cost or None,
                        received_activity_mbq=received_activity or None,
                        received_at=_timestamp(received_date,received_time) if selected_status=='Delivered' else None,
                        delivery_instructions=instructions.strip(),notes=notes.strip(),
                        created_at=old.get('created_at') or now,updated_at=now)
                    try:
                        store.save('activity_orders',values,old.get('id'))
                        st.session_state.pop('activity_order_new_ref',None)
                        st.success('Activity order saved in the persistent register.')
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error('That order reference is already in use. Choose a unique reference.')
                    except Exception as err:st.error('Could not save order: '+str(err))
        if old:
            st.divider()
            st.subheader('Archive order documents')
            st.caption('Store supplier quotations, order confirmations, invoices, certificates and delivery documents against this specific order.')
            doc_type=st.selectbox('Document category',['Quotation','Purchase order','Order confirmation','Invoice','Delivery note','Supplier certificate / QC','Other'],key=f'order_document_type_{old["id"]}')
            uploads=st.file_uploader('Select files (PDF, image, Word or spreadsheet)',
                type=['pdf','png','jpg','jpeg','webp','docx','xlsx','csv','txt'],accept_multiple_files=True,key=f'order_doc_up_{old["id"]}')
            if st.button('Archive selected documents',key=f'order_save_docs_{old["id"]}',disabled=not uploads,icon=':material/archive:'):
                ok=0
                for up in uploads:
                    try:store.archive_order_file(old['id'],up,doc_type);ok+=1
                    except Exception as err:st.error(f'Unable to archive {up.name}: {err}')
                if ok:st.success(f'{ok} file(s) archived.');st.rerun()
            documents=store.records('activity_order_documents','order_id=?',(old['id'],),order='uploaded_at DESC,id DESC')
            for doc in documents:
                st.markdown(f"**{doc['document_type']}** · {doc['uploaded_at']} · {doc['original_name']}")
                _download_archived(doc,'orderfile')
    with archive_tab:
        if not orders:
            st.info('No orders saved yet. Create one in the Order details tab.')
        else:
            search=st.text_input('Search supplier, isotope, project or reference',key='orders_search')
            filters=st.multiselect('Filter order status',status_options,default=status_options,key='orders_status_filter')
            project_names={r['id']:r['title'] for r in projects}
            frame=pd.DataFrame([dict(Reference=r['order_reference'],Supplier=r['company'],Radionuclide=r['radionuclide'],
                  Radiopharmaceutical=r['radiopharmaceutical'],Requested_MBq=r['activity_mbq'],
                  Order_date=r['order_date'],Delivery=r['requested_delivery_at'],
                  Project=project_names.get(r['project_id'],'Not linked'),Status=r['status'],PO=r['purchase_order'],
                  Cost_AUD=r['cost_aud']) for r in orders if r.get('status') in filters and
                  search.casefold() in ' '.join(str(v or '') for v in (r['order_reference'],r['company'],r['radionuclide'],
                    r['radiopharmaceutical'],project_names.get(r['project_id'],''))).casefold()])
            st.dataframe(frame,hide_index=True,use_container_width=True)
            st.download_button('Export order register (CSV)',frame.to_csv(index=False).encode('utf-8-sig'),
                file_name='PET_RMS_Activity_Orders.csv',mime='text/csv',icon=':material/download:')


def transport_archive_page(store,projects):
    st.title('Transport document archive')
    st.caption('Historical activity movement requests and immutable PDF versions, linked to projects and batches. Each saved edit is recorded separately.')
    items=store.records('transport_records',order='transport_date DESC,id DESC')
    docs=store.records('transport_documents')
    c1,c2,c3=st.columns(3)
    c1.metric('Movement requests',len(items))
    c2.metric('Archived document versions',len({(x['transport_id'],x['version']) for x in docs}))
    c3.metric('Archived PDFs',len(docs))
    if not items:
        st.info('No transport requests yet. Create one under Activity transport / RSO.')
        return
    names={p['id']:p['title'] for p in projects}
    search=st.text_input('Search reference, isotope, destination, origin or project',key='transport_hist_search')
    all_statuses=sorted({x.get('status') or 'Draft' for x in items})
    statuses=st.multiselect('Filter status',all_statuses,default=all_statuses,key='transport_hist_status')
    from pet_science_core import fields_from_transport
    rows=[];view=[]
    for r in items:
        d=fields_from_transport(r)
        values=(r.get('reference'),d.get('isotope'),d.get('destination'),d.get('origin'),names.get(r.get('project_id')))
        if r.get('status') not in statuses or search.casefold() not in ' '.join(str(x or '') for x in values).casefold():continue
        try:
            from pet_transport_pdf import calculate_transport_index
            ti=calculate_transport_index(d.get('dose_1m'),bool(d.get('ti_use_small_value_exception')))
            index=str(ti[1]) if ti is not None else ''
        except ValueError:index='Review needed'
        n_versions=len({a['version'] for a in docs if a['transport_id']==r['id']})
        rows.append(dict(Reference=r['reference'],Date=r['transport_date'],Project=names.get(r.get('project_id'),'Not linked'),
            Isotope=d.get('isotope'),Activity_MBq=d.get('activity_mbq'),Origin=d.get('origin'),
            Destination=d.get('destination'),TI=index,Status=r['status'],PDF_versions=n_versions))
        view.append(r)
    df=pd.DataFrame(rows)
    st.dataframe(df,hide_index=True,use_container_width=True)
    st.download_button('Export transport register (CSV)',df.to_csv(index=False).encode('utf-8-sig'),
        file_name='PET_RMS_Transport_Register.csv',mime='text/csv',icon=':material/download:')
    if not view:return
    x=st.selectbox('Inspect a transport request',range(len(view)),
        format_func=lambda i:f"{view[i]['reference']} | {view[i].get('transport_date') or ''}",key='transport_archive_detail')
    selected=view[x];sid=selected['id'];detail=fields_from_transport(selected)
    st.markdown(f"**{selected['reference']}** · {selected.get('status') or 'Draft'}")
    st.caption(f"Record created: {selected.get('created_at') or 'Unknown'} | Last edited: {selected.get('updated_at') or 'Unknown'}")
    r1,r2=st.columns(2)
    with r1:
        st.write('**Originator initials:**',detail.get('originator_initials') or 'Not recorded')
        st.write('**Independent officer initials:**',detail.get('clearance_initials') or 'Not recorded')
    with r2:
        st.write('**Link to batch:**',selected.get('batch_id') or 'Not linked')
        st.write('**Radiation dose at 1 m (µSv/h):**',detail.get('dose_1m') if detail.get('dose_1m') is not None else 'Not recorded')
    st.subheader('Archived original-layout PDFs')
    archived=[a for a in docs if a['transport_id']==sid]
    if not archived:st.info('No archived PDF files yet. Create a PDF version from Activity transport / RSO.')
    else:
        versions=sorted({x['version'] for x in archived},reverse=True)
        selected_version=st.selectbox('Archived version',versions,key=f'archive_version_{sid}')
        records=[r for r in archived if r['version']==selected_version]
        st.caption(f"Archived on {records[0]['archived_at']}. The PDF content is preserved as a historical snapshot even if the request is edited later.")
        x,y=st.columns(2)
        for col,k in zip((x,y),('declaration','clearance')):
            with col:
                found=next((a for a in records if a['document_type']==k),None)
                if found:_download_archived(found,'transport_pdf')
    st.subheader('Additional evidence and returned signed forms')
    st.caption('Upload RSO-returned paperwork, handover receipts or scanned originals. Uploading does not change approval status.')
    categories=['Returned RSO clearance','Signed declaration (external)','Dose-rate / contamination worksheet','Handover receipt','Other correspondence']
    doc_type=st.selectbox('Evidence category',categories,key=f'transport_extra_type_{sid}')
    uploads=st.file_uploader('Upload PDF or image evidence',type=['pdf','png','jpg','jpeg','webp','docx'],
        accept_multiple_files=True,key=f'transport_extra_upload_{sid}')
    if st.button('Archive evidence',disabled=not uploads,key=f'transport_extra_save_{sid}',icon=':material/archive:'):
        for up in uploads:
            try:store.archive_transport_attachment(sid,up,doc_type)
            except Exception as err:st.error(f'Could not archive {up.name}: {err}')
        st.rerun()
    extra=store.records('transport_attachments','transport_id=?',(sid,),order='uploaded_at DESC,id DESC')
    for r in extra:
        st.markdown(f"**{r['document_type']}** · {r['uploaded_at']} · {r['original_name']}")
        _download_archived(r,'transport_extra')
    # Portable, user-initiated archive of the selected request and its attachments.
    files_to_bundle=[*archived,*extra]
    if files_to_bundle:
        bundle=io.BytesIO()
        with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_DEFLATED) as zf:
            manifest={'request':selected,'archived_documents':[], 'generated_at':datetime.now().isoformat(timespec='seconds')}
            for entry in files_to_bundle:
                path=Path(entry['archive_path'])
                if not path.is_file():continue
                subfolder='original_template_pdfs' if entry in archived else 'returned_documents'
                label=entry.get('file_name') or entry.get('original_name') or path.name
                safe_name=f"{entry['id']}_{Path(label).name}"
                zf.writestr(f'{subfolder}/{safe_name}',path.read_bytes())
                manifest['archived_documents'].append(dict(entry,relative_path=f'{subfolder}/{safe_name}'))
            zf.writestr('request_manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2))
        st.download_button('Download complete transport record (ZIP)',bundle.getvalue(),
            file_name=f"Transport_Archive_{sid}.zip",mime='application/zip',
            icon=':material/folder_zip:',key=f'transport_fullzip_{sid}')
    st.subheader('Change history')
    revisions=store.records('transport_revisions','transport_id=?',(sid,),order='id DESC')
    if revisions:
        st.dataframe(pd.DataFrame([{'Saved at':a['recorded_at'],'Reference':a['reference'],'Status':a['status'],
            'History entry':a['id']} for a in revisions]),hide_index=True,use_container_width=True)
        st.caption('Each save to this request creates a historical record of its fields, date and status. Records cannot be edited from this archive screen.')
