# Monthly Sales Data Mart Refresh

The monthly refresh connects the approved CSV drop to the local SQLite sales warehouse and chart-ready Data Mart. Analytics reads the curated Data Mart tables, not the annual Excel workbooks on each request.

## One-time local setup

1. Place the approved MedTek data bundle under `backend/data/`, including its existing `medtek_dss.db`.
2. Confirm these five workbooks exist in `backend/data/model_ready/sales/`:
   `Sales_MODEL_READY_2021.xlsx` through `Sales_MODEL_READY_2025.xlsx`.
3. Confirm the database file exists at `backend/data/medtek_dss.db`. If it is stored elsewhere, set its full path with `MEDTEK_DATABASE_PATH` in `backend/.env`.
4. The first successful monthly ingestion initializes the Data Mart from those five validated workbooks before importing the CSV. To initialize it before the first monthly file arrives, run:

   ```powershell
   .venv\Scripts\python.exe automation\initialize_sales_datamart.py
   ```

   This step writes only to the configured local SQLite database. Keep that database inside the private local data folder.

## Monthly CSV drop

Save the approved monthly export as a `.csv` file in:

```text
backend/data/monthly_sales_incoming/
```

The CSV must include these exact column names:

```text
invoice_id, Line_No, invoice_date, invoice_item_id,
invoice_item_quantity_uom_item_base, region_(sales), subcategory,
Forecast_Eligible_Flag
```

The scheduled task runs `backend/automation/run_monthly_ingestion.bat`. Configure Windows Task Scheduler to start that batch file monthly, with its working directory set to `backend/`. The task runs the existing local Python environment; the CSV provider does not need to edit or run Python code.

Each run validates all CSV files before changing the database. It skips previously imported files and ignores repeated invoice lines, adds accepted facts to the Data Mart in one transaction, and logs each run under `backend/logs/`. If validation fails, the run reports an error and leaves that run's database changes unapplied. Correct the CSV and let the scheduled task retry it.

The API's default analytics period extends through the latest date present in the Data Mart. Refresh the page after a successful run to see the new month. Missing months remain missing; the system does not fill them with estimated or zero sales.

## Local files and safety

The database, incoming CSVs, logs, and annual workbooks are local data and must not be committed. Check `git status` and `git check-ignore` before committing code changes.
