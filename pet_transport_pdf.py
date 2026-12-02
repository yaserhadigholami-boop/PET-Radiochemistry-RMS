"""Populate sanitised, ORIGINAL-layout PET / Radiochemistry transport PDF templates.

The templates were derived from the user's supplied blankable AcroForm PDFs. All
old example data, old image signatures and annotation marks have been removed.
The original page artwork and carrier-information reverse page remain intact.

These are preparation drafts; the actual package classification and independent
clearance require review by the responsible, authorised radiation safety officer.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_CEILING
import io
from pathlib import Path
import re

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parent
TEMPLATES = {
    'declaration': ROOT / 'templates' / 'consignor_declaration_blank.pdf',
    'clearance': ROOT / 'templates' / 'contamination_clearance_blank.pdf',
}

DEFAULT_CONSIGNOR = (
    'Brain and Mind Centre\n'
    'The University of Sydney\n'
    '88 Mallett St, Camperdown NSW 2050\n'
    'Australia'
)
DEFAULT_CONSIGNEE = (
    'Charles Perkins Centre\n'
    'The University of Sydney\n'
    'Orphan School Creek Ln, Camperdown NSW 2050\n'
    'Australia'
)
DEFAULT_ORIGIN = 'M02H, Radiochemistry room, 104A'
DEFAULT_DESTINATION = 'D17, B2305'
DEFAULT_CARRIER = 'The University of Sydney'


def calculate_transport_index(dose_1m_usv_h, low_value_zero=False):
    """Calculate displayed TI for one measured package from max dose rate at 1 m.

    Raw TI = maximum dose rate in µSv/h / 10. Round UP to the first decimal
    place. For raw TI <= 0.05, regulations permit using 0, but this exception
    is not applied unless the operator explicitly opts in and the RSO verifies.

    Returns ``(raw_ti, reported_ti)`` as Decimals; None if blank.
    """
    if dose_1m_usv_h is None or str(dose_1m_usv_h).strip() == '':
        return None
    try:
        measurement = Decimal(str(dose_1m_usv_h).replace(',', '').strip())
    except (ValueError, InvalidOperation):
        raise ValueError('Enter a valid numeric maximum 1-metre dose rate in µSv/h.') from None
    if not measurement.is_finite() or measurement < 0:
        raise ValueError('The maximum 1-metre dose rate must be a finite non-negative number.')
    raw = measurement / Decimal('10')
    if raw == 0 or (low_value_zero and raw <= Decimal('0.05')):
        return raw, Decimal('0.0')
    return raw, raw.quantize(Decimal('0.1'), rounding=ROUND_CEILING)


def ti_for_record(record):
    return calculate_transport_index(
        record.get('dose_1m'), bool(record.get('ti_use_small_value_exception', False))
    )


def _norm(s):
    return '' if s is None else str(s).strip()


def _provided(d, key):
    return _norm(d.get(key))


def _actual(record, key, default=''):
    """Old records with missing defaults get them; explicitly cleared fields stay blank."""
    return default if key not in record else _norm(record.get(key))


def _activity(record):
    value = record.get('activity_mbq')
    if value is None or str(value).strip() == '':
        return ''
    try:
        return f'{Decimal(str(value)):g} MBq'
    except InvalidOperation:
        return str(value)


def _checkbox_states(record, *, clearance=False):
    if clearance:
        origin = record.get('origin_class')
        dest = record.get('destination_class')
        rad = record.get('radiation_type') or ''
        # Separate fields are allowed for contamination measurement type.
        contamination = record.get('contamination_radiation_type') or ''
        return {
            'Check Box1': origin == 'Low Level', 'Check Box2': origin == 'Medium Level',
            'Check Box3': dest == 'Low Level', 'Check Box4': dest == 'Medium Level',
            'Check Box5': 'β/γ' in rad or 'beta/gamma' in rad.lower(),
            'Check Box6': rad.strip() == 'γ' or rad.strip().lower() == 'gamma',
            'Check Box7': 'n/γ' in rad or 'neutron' in rad.lower(),
            'Check Box8': 'α' in contamination or 'alpha' in contamination.lower(),
            'Check Box9': 'β/γ' in contamination or 'beta/gamma' in contamination.lower(),
            'Check Box10': contamination.strip() == 'γ' or contamination.strip().lower() == 'gamma',
        }
    mode = (record.get('transport_mode') or '').lower()
    return {
        'Yes': record.get('exclusive_use') == 'Yes',
        'No': record.get('exclusive_use') == 'No',
        'Road': mode == 'road',
        'Rail': mode == 'rail',
        'Inland waterways': 'waterway' in mode,
    }


def _instrument_value(record, kind, field):
    # Old app stored all four instrument details in a single string. Split by |.
    key = 'dose_meter' if kind == 'dose' else 'contamination_meter'
    prefix = 'dose_meter_' if kind == 'dose' else 'contamination_meter_'
    suffixes = {'model': 0, 'probe': 1, 'serial': 2, 'calibration': 3}
    if prefix + field in record:
        return _norm(record.get(prefix + field))
    old = _norm(record.get(key))
    pieces = re.split(r'\s*\|\s*', old) if old else []
    return pieces[suffixes[field]] if len(pieces) > suffixes[field] else ''


def _mapping(record, kind):
    ti = ti_for_record(record)
    ti_value = str(ti[1]) if ti is not None else ''
    date_originator = _provided(record, 'originator_initialled_on') if record.get('originator_initials') else (_provided(record, 'originator_signed_on') if record.get('originator_signature_path') and Path(str(record.get('originator_signature_path'))).is_file() else '')
    date_clearance = _provided(record, 'clearance_initialled_on') if record.get('clearance_initials') else (_provided(record, 'clearance_signed_on') if record.get('clearance_authorised') and record.get('clearance_signature_path') and Path(str(record.get('clearance_signature_path'))).is_file() else '')
    if kind == 'declaration':
        category = _provided(record, 'package_category')
        return {
            'CONSIGNOR SENDERS NAME AND ADDRESS': _actual(record, 'consignor', DEFAULT_CONSIGNOR),
            'NAME OF TRANSPORTING COMPANY AND CONSIGNMENT No': _actual(record, 'transport_company', DEFAULT_CARRIER),
            'CONSIGNEE RECEIVERS NAME AND ADDRESS': _actual(record, 'consignee', DEFAULT_CONSIGNEE),
            'NATURE AND QUANTITY OF RADIOACTIVE MATERIAL': _provided(record, 'reference'),
            'UN': _provided(record, 'un_number'),
            'PROPER SHIPPING NAME Refer overleaf': _provided(record, 'shipping_name'),
            'SUBSIDIARY RISK if applicable Classes 1 to 8': _provided(record, 'subsidiary_risk'),
            'RADIONUCLIDE Name or symbol of each radionuclide eg Iridium192 Ir192 or 192 Ir': _provided(record, 'isotope'),
            'PHYSICAL AND CHEMICAL FORM special form or low dispersible radioactive material is acceptable if applicable': _provided(record, 'physical_form'),
            'MAX ACTIVITY OF RADIOACTIVE CONTENTS in Becquerel units Bq with appropriate SI prefix OR Mass in grams g for fissile material': _activity(record),
            'TRANSPORT INDEX Definition 100 times the maximum radiation dose in millisievert per hour mSvh at 1 metre For Yellow hazard categories only': ti_value,
            'CRITICALITY SAFETY INDEX For fissile material only': _provided(record, 'criticality_safety_index'),
            'COMPETENT AUTHORITY APPROVAL CERTIFICATE NUMBERS required for special form ra material low dispersible ra material special arrangement package design or shipment': _provided(record, 'authority_certificate'),
            'NUMBER OF PACKAGES Information to be repeated for each package': str(record.get('number_packages') or 1),
            'PACKAGE TYPE eg IP1 IP2 Type A BU': _provided(record, 'package_type'),
            'TOTAL ACTIVITY OF THE CONSIGNMENT for LSAII LSAIII SCOI SCOII or SCOIII only Multiple of A2': _activity(record),
            'Category': category if category not in ('Unconfirmed', 'Other') else '',
            'Port of loading': _provided(record, 'port_loading'),
            'Date of loading': _provided(record, 'loading_date'),
            'Port of discharge': _provided(record, 'port_discharge'),
            'Vessel': _provided(record, 'vessel'),
            'Container number': _provided(record, 'container_number'),
            'Name of consignor': _provided(record, 'originator_name'),
            'Position': _provided(record, 'originator_role'),
            'Date': date_originator,
        }
    description = _provided(record, 'description')
    if not description and _activity(record):
        description = ', '.join(x for x in [_activity(record),_provided(record,'isotope'),_provided(record,'physical_form')] if x)
    return {
        'Description of Item inc activity isotope physical form 1': description,
        'Building and Room of Origin': _actual(record, 'origin', DEFAULT_ORIGIN),
        'Building and Room Destination': _actual(record, 'destination', DEFAULT_DESTINATION),
        'Responsible Officer at Destination notified  will accept': _provided(record, 'destination_officer'),
        'Name of Originator': _provided(record, 'originator_name'),
        'Phone': _provided(record, 'originator_phone'),
        '10 Date': date_originator,
        'Background Dose Rate': _provided(record, 'dose_background'),
        'Peak Rate at Contact': _provided(record, 'dose_contact'),
        'DR at 1metre': _provided(record, 'dose_1m'),
        'Transport Index': ti_value,
        'Backgr contamination': _provided(record, 'contamination_background'),
        'Surface fixed contamination': _provided(record, 'contamination_fixed'),
        'Surface non-fixed contamination': _provided(record, 'contamination_nonfixed'),
        'ModelDose Rate Meter': _instrument_value(record, 'dose', 'model'),
        'ProbeDose Rate Meter': _instrument_value(record, 'dose', 'probe'),
        'SerialMTE NoDose Rate Meter': _instrument_value(record, 'dose', 'serial'),
        'Calibration DateDose Rate Meter': _instrument_value(record, 'dose', 'calibration'),
        'ModelContamination Monitor': _instrument_value(record, 'contamination', 'model'),
        'ProbeContamination Monitor': _instrument_value(record, 'contamination', 'probe'),
        'SerialMTE NoContamination Monitor': _instrument_value(record, 'contamination', 'serial'),
        'Calibration DateContamination Monitor': _instrument_value(record, 'contamination', 'calibration'),
        'Name': _provided(record, 'clearance_name'),
        'S8 Licence No': _provided(record, 'clearance_license'),
        'Phone_2': _provided(record, 'clearance_phone'),
        'Date  Time': date_clearance,
    }


def _stamp_signature(page, filename, rect):
    if not filename:
        return
    path = Path(str(filename))
    if not path.is_file():
        return
    # Visual image mark, NOT an authenticated digital signature.
    try:
        from PIL import Image
        with Image.open(path) as source:
            im = source.convert('RGB')
            im.thumbnail((1300, 400))
            output=io.BytesIO()
            im.save(output,format='PNG')
            page.insert_image(fitz.Rect(rect),stream=output.getvalue(),keep_proportion=True,overlay=True)
    except (OSError,RuntimeError,ValueError):
        return


def _stamp_initials(page, initials, rect):
    """Printed initials only. Does NOT confer a verified signature or authorisation."""
    if not initials:return
    initials=str(initials).strip().upper()
    if not re.fullmatch(r'[A-Z]{1,6}',initials):
        raise ValueError('Initials must contain 1 to 6 letters.')
    box=fitz.Rect(rect)
    # Use a baseline inside the narrow original signature row. PDF textbox
    # insertion can silently reject text in a box shorter than the font leading.
    page.insert_text((box.x0+5,box.y1-4),initials,fontname='hebo',fontsize=9,
                     color=(0.04,0.21,0.39),overlay=True)


def build_transport_pdf(record, kind):
    """Return a populated original-layout PDF as bytes, preserving all source pages."""
    if kind not in TEMPLATES:
        raise ValueError('Expected declaration or clearance.')
    path=TEMPLATES[kind]
    if not path.is_file():
        raise FileNotFoundError(f'Bundled blank PDF template is missing: {path.name}')
    doc=fitz.open(path)
    values=_mapping(record,kind)
    checkboxes=_checkbox_states(record,clearance=(kind=='clearance'))
    # Flatten the values into the existing official artwork.  The uploaded PDFs
    # have several shared AcroForm appearance streams, which can show incorrect
    # values in printed output (e.g., a contact reading under background).  Using
    # actual printed PDF text prevents this subtle and unsafe mismatch.
    for page in doc:
        widgets=list(page.widgets() or [])
        fields=[(w.field_name or '',fitz.Rect(w.rect),w.field_type) for w in widgets]
        for widget in widgets:
            page.delete_widget(widget)
        for name,rect,field_type in fields:
            if field_type == fitz.PDF_WIDGET_TYPE_CHECKBOX:
                if kind == 'clearance':
                    # In this source the boxes themselves were widget borders,
                    # not part of the page art; restore them before tick marks.
                    page.draw_rect(rect,color=(0.10,0.10,0.10),width=0.75,overlay=True)
                if checkboxes.get(name,False):
                    # Draw the tick within the original printed checkbox.
                    cx=rect.x0;cy=rect.y0
                    page.draw_polyline([(cx+3,cy+8),(cx+6,cy+11),(rect.x1-3,cy+3)],
                        color=(0.05,0.12,0.20),width=1.8,overlay=True)
                continue
            value=str(values.get(name) or '').strip()
            if not value:
                continue
            if '\n' in value:
                value=value.replace('\r\n','\n').replace('\r','\n')
            # Maintain the source form's coordinate geometry. Short single-line
            # fields are filled above the dotted baseline; long cells wrap.
            box=fitz.Rect(rect.x0+2,rect.y0+1.5,rect.x1-1,rect.y1-1)
            max_size=8.5 if rect.width>100 else (8.0 if rect.width>48 else 7.6)
            if len(value)>72 and rect.width<140:max_size=6.5
            size=max_size
            drawn=False
            while size>=4.3:
                # Negative return is a non-fitting box; nothing is painted.
                space=page.insert_textbox(box,value,fontname='helv',fontsize=size,
                        lineheight=1.05,color=(0.10,0.19,0.28),overlay=True)
                if space>=0:
                    drawn=True
                    break
                size-=0.5
            if not drawn:
                raise ValueError(f'Text is too long for the original PDF field {name!r}; shorten the entry.')
    page=doc[0]
    if kind=='declaration':
        if record.get('originator_initials'):
            _stamp_initials(page,record['originator_initials'],(633,479,706,503))
        else:
            _stamp_signature(page,record.get('originator_signature_path'),(633,475,706,507))
        notes=_provided(record,'handling_notes')
        if notes:
            # The source leaves a shallow blank line for additional handling data.
            rc=page.insert_textbox(fitz.Rect(34,522,813,537),notes,fontsize=7,
                fontname='helv',color=(0.08,0.12,0.15),overlay=True)
            if rc<0:
                # Omit overlong free-form notes rather than damage the template.
                pass
    else:
        if record.get('originator_initials'):
            _stamp_initials(page,record['originator_initials'],(224,315,298,332))
        else:
            _stamp_signature(page,record.get('originator_signature_path'),(224,315,298,332))
        if record.get('clearance_initials'):
            _stamp_initials(page,record['clearance_initials'],(186,703,263,719))
        elif record.get('clearance_authorised'):
            _stamp_signature(page,record.get('clearance_signature_path'),(186,703,263,719))
    result=doc.tobytes(garbage=4,deflate=True,clean=True)
    doc.close()
    return result
