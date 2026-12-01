# PET-RMS | Research Portfolio Studio

Streamlit research portfolio dashboard for PET projects, weekly meetings, progress tracking, experimental work, tasks, publications, supporting figures, and meeting-ready PDF and Word reports.

## Deploy on Streamlit Community Cloud

1. Create a **private** GitHub repository. Upload `pet_rms_streamlit.py`, `pet_seed_projects.json`, `requirements.txt`, `.gitignore`, and the `.streamlit/config.toml` file in its folder.
2. In Streamlit Community Cloud, choose **Create app** and connect the GitHub repository.
3. Select the branch containing these files (usually `main`).
4. **Main file path:** `pet_rms_streamlit.py`.
5. Deploy. The dependency packages in `requirements.txt` are installed automatically.

**IMPORTANT — cloud data and privacy:** This is a prototype, not a multi-user production research database. Cloud-local SQLite records and uploaded images can disappear when a Cloud instance restarts or is redeployed; they are not durable shared storage. Also, a private GitHub repository does not by itself make the deployed app private. Do not upload confidential participant data, sensitive ethics records, or unpublished research images to a publicly accessible instance. For reliable collaborative use, add user authentication plus persistent managed database/object storage and appropriate access controls before real-world deployment.

## Run locally

```bash
python3 -m pip install -r requirements.txt
python3 -m streamlit run pet_rms_streamlit.py
```

The database and uploaded figures are saved under `pet_rms_storage/` locally. This directory is deliberately ignored by Git. Back up your data separately.

## Import existing Excel project register

Go to **Projects > Import Excel project register / export Excel**. Upload your original `Preclinical PET_MR Projects-2.xlsx`, check the preview and match decisions, and confirm. The importer supports the original `Projects` worksheet, skips blank numbered placeholders, and can match records already in the seeded portfolio. Default mode fills only empty fields. Optional replacement updates fields from Excel; it does not reset progress. Ambiguous matches are skipped. Historical meeting dates can be imported separately by selecting the checkbox. Exporting the current project register to XLSX is also supported.

The other sheets (`Radiotracers`, `PET`, `Radiochemistry`) are not automatically imported as project records.

## Import existing PET-RMS data

Use **Settings & backup > Import an existing PET-RMS database** with a copy of your desktop application's `pet_rms_portfolio_v3.sqlite3` database. Existing filesystem-linked images and documents from the desktop app do not automatically transfer.

## Project contents

- `pet_rms_streamlit.py`: Streamlit application
- `pet_seed_projects.json`: initial 20-project portfolio seed
- `pet_excel_import.py`: Excel project importer, duplicate detection and conservative mapping
- `requirements.txt`: app dependencies
- `.streamlit/config.toml`: visual theme and upload limit
- `.gitignore`: avoids committing local records and credentials

For the report, select **Weekly Meeting Studio**, set the week, then export PDF or DOCX. The online report preview is the presentation-style view.
