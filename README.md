# PET-RMS | PET & Radiochemistry Research Studio

Streamlit dashboard for PET project records, experimental design, linked Radiochemistry batches, Ga-68 generator monitoring, supplier activity orders, weekly reports, and radioactive-material transport paperwork.

## Improved visibility and direct PDF export (December 2026)

**Across all tabs:** The application now applies a high-contrast light theme regardless of macOS/Windows light or dark appearance. Labels, text inputs, dropdown options, captions, tabs, action buttons, file uploads and the sidebar use explicit readable foreground/background colours. The main text and button palette was checked against WCAG 4.5:1 text contrast. Actual Streamlit browser rendering should still be checked after deployment because CSS selectors can change between Streamlit releases.

**Clearer Activity transport / RSO workflow:**

1. Open **Activity transport / RSO**. Choose **Create new requisition / transport request**, enter movement details and actual measurements, then click **Save movement request**.
2. The newly saved request is **automatically selected**. You will see **1. Download PDFs** as the first tab of an existing request (for a new request, **1. Request details** is first).
3. Click **Download consignor declaration (PDF)** and **Download clearance certificate (PDF)**. These buttons generate the **two original-layout forms** from the current saved request. They work directly and do **not** require archiving first. There is also an optional first-page preview.
4. To keep an immutable historical record, click **Generate and archive both PDFs**. Each click stores both files under a new numbered version. Past versions can be downloaded here or from **Transport archive**.
5. Add initials through **Initials / RSO** only by the person completing their own section. Re-save the request after changing general movement details; the current downloads always use the saved record.

**Important:** the PDFs are drafts for review and submission, not automatically approved radiation transport documents. The original declaration form mentions an older 2014 transport code and requires local RSO confirmation. Both original-format templates must remain in the `templates/` folder. The independent clearance section is not pre-populated or auto-approved. Initials are not authenticated digital signatures.

## New in this update

### Activity orders

Use the new **Activity orders** sidebar item to record supplier orders. Each order stores a unique reference, supplier and contact details, radionuclide, radiopharmaceutical, ordered activity (MBq), order date, requested delivery date/time, activity calibration date/time, delivery location, receiving activity, purchase order and costs, order status, responsible person, and optional links to a PET project, Radiochemistry batch, and transport request reference. Upload and archive quotations, order confirmations, invoices, QC certificates and delivery notes against each order. Search the register, filter by status, or download its CSV export.

### Transport archive

Use **Activity transport / RSO** to save the movement request. The request is saved in the SQLite database; every subsequent save also creates a historical record in **Transport archive**. Use **Download PDFs** to download both original-layout files immediately; optionally select **Generate and archive both PDFs** to store them as a versioned pair. Each subsequent export is stored as the next version; old PDF copies are *not overwritten*. **Transport archive** supports searching, filtering, viewing the record and revision history, downloading any archived version, and attaching returned RSO paperwork, signed external originals, dose-rate records and handover receipts. You can also download a selected transport's complete archive as a ZIP (documents plus metadata manifest).

### Initials instead of signature-drawing

The application now asks the originator and the independently appointed S8/LRSO officer (in separate sections) for **their own initials** and an acknowledgement. These are date-stamped and printed in the signature spaces on the original forms, labelled in the software as **initials**. This **is not an authenticated electronic signature** and **does not prove that the institution or RSO accepts initials in place of a signature**. The clearance officer's name and licence must be recorded before they initial. The application does not authorise transport or certify compliance. Confirm that initialling is acceptable with the RSO before submitting documents; where proper signatures are required, use the returned signed-form attachment workflow.

The original supplied Class 7 declaration artwork (two pages) and contamination clearance form (one page) remain unchanged in format. Their reusable template copies are blanked of historical signatures and sample personal information. Sender and receiver addresses and facility room defaults remain editable. The transport index is still calculated from measured maximum dose rate at 1 m as TI = dose rate in µSv/h / 10, rounded **up** to one decimal, subject to the optional, explicitly selected and RSO-confirmed small-value rule. Package category, approval and suitability are **not** inferred from the index.

## Installation and GitHub deployment

Upload **all files** in this repository to your private GitHub repository, including the complete `templates/` and `.streamlit/` directories. Streamlit Cloud entrypoint: **`pet_rms_streamlit.py`**. The new code requires no destructive migration: the new SQLite tables are created automatically within the application's existing database. Records stored with older versions remain in place.

Run locally using:

```bash
python3 -m pip install -r requirements.txt
python3 -m streamlit run pet_rms_streamlit.py
```

The `streamlit-drawable-canvas` dependency has been removed because signature drawing has been replaced with simple initials fields.

## Backups and access control — important

Local storage is under `pet_rms_storage/` by default (or `PET_RMS_STORAGE_DIR`). **Back up the full directory**, including the SQLite file and all `uploads/` folders. The database alone will not preserve archived PDFs or supplier documents. The per-transport ZIP export is a convenience for individual movements and is not a replacement for full backup.

Streamlit Community Cloud's local filesystem is **not durable** across all reboots/redeployments. A private GitHub repository does **not** protect a publicly accessible Streamlit app. Do **not** place real project records, licences, supplier contacts or radiation safety paperwork in a publicly accessible prototype. A shared operational version needs managed persistent storage, authenticated users, independent role enforcement, and audit/security controls. The present record history is an administrative log, not a tamper-proof audit trail.

## Repository contents

- `pet_rms_streamlit.py` — main Streamlit dashboard, including **Activity orders** and **Transport archive** navigation.
- `pet_orders_ui.py` — new purchase-order forms and historical transport browser.
- `pet_science_core.py` — SQLite stores for all PET/Radiochemistry workflows, plus new order, document and transport-history tables.
- `pet_science_ui.py` — study, batch, generator and original-template transport form workflows; new initials entry and PDF version creation.
- `pet_transport_pdf.py` — printable original-layout form generator and automatic transport-index calculation.
- `pet_study_pdf.py`, `pet_excel_import.py`, `pet_seed_projects.json` — unchanged study-report and original project-import support.
- `templates/consignor_declaration_blank.pdf` and `templates/contamination_clearance_blank.pdf` — reusable sanitised source layouts.
- `.streamlit/config.toml` — light high-contrast theme.
- `requirements.txt` — dependencies.
- `.gitignore` — excludes local runtime data and credentials.

**Quality checks:** Python syntax checks, simulated new-request save and direct PDF-download button tests, visual inspection of the populated original-layout PDFs, WCAG contrast checks for defined colour pairs, migration from an existing database, supplier orders and attached-document storage, transport edit history, two archived PDF versions, both original-form outputs, automatic TI and printed initials were tested. The PDFs were rendered for inspection. Full Streamlit GUI testing still needs to be performed in a deployed or local Streamlit installation.
