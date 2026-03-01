# Spending Analyzer (Milestone 3 + hygiene)

Local-only web app that ingests statement CSVs from a folder path into SQLite and shows a dashboard plus savings/opportunity insights.

## Privacy notes
- This app is designed for local personal use only.
- Data stays on your machine in SQLite (`config.db_path`).
- The app does **not** log full transaction descriptions or transaction amounts at INFO level.
- The `Delete all data` button permanently removes all rows from the local `transactions` table.

## Security/hygiene limitations
- Local trusted environment assumption; no authentication/authorization.
- Folder ingestion is restricted to allowlisted base paths from `config.json`.
- No encryption-at-rest by default (SQLite plain file).

## Configuration
`config.json` controls database location and ingest allowlist:

```json
{
  "db_path": "data/spending_analyzer.db",
  "ingestion_allowlist": ["/tmp", "."]
}
```

## Importer adapters (plugin-like)
Importer modules live in `importers/` and each exposes:
- `can_parse(df, filename) -> bool`
- `normalize(df, filename) -> DataFrame` with columns:
  - `date`, `description`, `amount`, `account`, `source`

Included importers:
- `generic_csv` (Date, Description, Amount + optional Account/Merchant/Category)
- `sample_bank_csv` (Posted Date, Details, Debit, Credit + optional Account Name)

## Run commands

### 1) Create and activate venv
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2) (Optional) install dependencies
```bash
pip install -r requirements.txt
```

### 3) Start backend + UI
```bash
python3 app.py
```

Open: http://127.0.0.1:8000

## API
- `GET /health`
- `POST /ingest` with JSON body:
  ```json
  { "folder_path": "/absolute/or/relative/path/to/folder", "dry_run": false }
  ```
- `DELETE /data` wipes all transaction rows.
- `GET /summary` returns monthly spend totals and category spend totals.
- `GET /insights` returns:
  - `recurring_charges`
  - `spend_spikes`
  - `top_merchants`
  - `cashflow`

## Tests
```bash
python3 -m unittest tests/test_insights.py
```

## Database
- SQLite file from `config.json` (`db_path`)
- Table auto-created on startup: `transactions`
