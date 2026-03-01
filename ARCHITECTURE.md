# Architecture

## Architecture
A minimal, local-first web app with three layers:

1. **Frontend (single-page dashboard + settings screens)**
   - Tech: server-rendered templates + light JS (Chart.js).
   - Responsibilities:
     - Folder selection for statement uploads (CSV now, PDF parser plugin later).
     - Transaction browsing/editing (category overrides, merchant cleanups).
     - Dashboard visualization and savings flags.

2. **Backend API (local HTTP server)**
   - Tech: Python FastAPI (or Flask) running on localhost.
   - Responsibilities:
     - File ingestion endpoints.
     - CSV normalization/parsing and validation.
     - Categorization and recurring-payment detection.
     - Aggregations for charts and flags.
     - CRUD for category rule edits and transaction edits.

3. **Data layer (SQLite)**
   - Tech: SQLite file in app data directory.
   - Responsibilities:
     - Durable storage for transactions, imports, rules, and user overrides.
     - Simple SQL analytics for dashboard APIs.

### Data flow (MVP)
- User picks folder -> browser uploads files -> backend parses rows -> normalized transactions inserted into SQLite -> categorizer assigns category/merchant -> dashboard queries aggregate tables/views -> UI renders charts + alerts.

### Future-ready extension points
- `parsers/pdf_parser.py` placeholder for bank-specific PDF extractors.
- Optional background job queue for large imports.
- Optional model-based categorization later, while preserving rule precedence.

## Data Model
Core required schema:

```sql
CREATE TABLE transactions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  account TEXT,
  date TEXT NOT NULL,
  description TEXT NOT NULL,
  amount REAL NOT NULL,
  category TEXT,
  merchant TEXT
);
```

Recommended supporting tables (MVP+):

```sql
CREATE TABLE imports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  imported_at TEXT NOT NULL,
  folder_path TEXT,
  file_name TEXT NOT NULL,
  checksum TEXT,
  status TEXT NOT NULL,
  row_count INTEGER DEFAULT 0,
  notes TEXT
);

CREATE TABLE category_rules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  priority INTEGER NOT NULL DEFAULT 100,
  match_field TEXT NOT NULL,      -- description|merchant|account
  match_type TEXT NOT NULL,       -- contains|equals|regex
  pattern TEXT NOT NULL,
  category TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE transaction_overrides (
  transaction_id INTEGER PRIMARY KEY,
  category TEXT,
  merchant TEXT,
  note TEXT,
  updated_at TEXT NOT NULL,
  FOREIGN KEY(transaction_id) REFERENCES transactions(id)
);
```

Derived analytics (via SQL views or API queries):
- Spending by category over time (month buckets).
- Income vs spend (positive vs negative amounts).
- Top merchants (sum of absolute spend).
- Subscriptions (same merchant + similar amount + recurring cadence).
- Spend spikes (z-score or threshold vs trailing mean).
- Merchant duplicates (same merchant/date/amount candidates).

## Endpoints
Suggested local API surface:

### Ingestion
- `POST /api/import`
  - multipart upload for files selected via folder picker.
  - response: import summary, files processed, rows inserted/skipped.
- `GET /api/imports`
  - list import history and statuses.

### Transactions
- `GET /api/transactions?from=YYYY-MM-DD&to=YYYY-MM-DD&category=&merchant=&account=`
  - paginated transaction list.
- `PATCH /api/transactions/{id}`
  - edit category/merchant/note (creates override).

### Rules
- `GET /api/rules`
- `POST /api/rules`
- `PATCH /api/rules/{id}`
- `DELETE /api/rules/{id}`

### Dashboard / Analytics
- `GET /api/dashboard/summary?from=&to=`
  - totals: income, spend, net, tx_count.
- `GET /api/dashboard/category-trend?group_by=month`
- `GET /api/dashboard/income-vs-spend?group_by=month`
- `GET /api/dashboard/top-merchants?limit=15`
- `GET /api/dashboard/subscriptions`
- `GET /api/dashboard/flags`
  - returns booleans + details:
    - `high_interest_debt_payments`
    - `subscriptions_detected`
    - `spend_spikes`
    - `merchant_duplicates`

## UI Screens
1. **Import Screen**
   - Folder picker (CSV now), import button, import history table, parse errors.

2. **Dashboard Screen**
   - KPI cards: income, spend, net, transaction count.
   - Charts:
     - spending by category over time,
     - income vs spend,
     - top merchants.
   - Savings flags panel with drill-down links.

3. **Transactions Screen**
   - Search + filters.
   - Editable category/merchant inline.
   - Bulk recategorize selected rows.

4. **Rules Screen**
   - List rules in priority order.
   - Create/edit/test rule against sample descriptions.

5. **Subscriptions & Anomalies Screen**
   - Recurring charges candidates.
   - Spend spike events (period over period).
   - Duplicate merchant/transaction candidates for review.

## Milestones
1. **M1 – Skeleton + Local DB**
   - Initialize app/server, SQLite migrations, base layout.
   - Health endpoint + DB smoke test.

2. **M2 – CSV Import E2E**
   - Folder upload flow, parser normalization, dedupe checks (checksum/file).
   - Insert into `transactions`.

3. **M3 – Categorization v1**
   - Rules engine (priority-based), apply on import.
   - Transaction category edit API + UI.

4. **M4 – Dashboard v1**
   - Summary cards + three required charts.
   - Time range filter.

5. **M5 – Savings Flags**
   - Implement:
     - subscriptions detection,
     - spend spikes,
     - merchant duplicates,
     - debt-payment heuristic (keywords + merchant patterns).

6. **M6 – Hardening**
   - Import error handling, idempotency improvements, simple tests.
   - Export CSV of filtered transactions.

## Repo Structure

```text
spending-analyzer/
├─ README.md
├─ pyproject.toml                # or requirements.txt + setup.cfg
├─ .env.example
├─ app/
│  ├─ main.py                    # app entrypoint
│  ├─ config.py
│  ├─ db/
│  │  ├─ connection.py
│  │  ├─ migrations/
│  │  │  ├─ 001_init.sql
│  │  │  └─ 002_rules_and_imports.sql
│  ├─ models/
│  │  ├─ transaction.py
│  │  ├─ import_job.py
│  │  └─ rule.py
│  ├─ parsers/
│  │  ├─ csv_parser.py
│  │  └─ pdf_parser.py          # placeholder for later
│  ├─ services/
│  │  ├─ ingestion_service.py
│  │  ├─ categorization_service.py
│  │  ├─ analytics_service.py
│  │  └─ flags_service.py
│  ├─ api/
│  │  ├─ routes_imports.py
│  │  ├─ routes_transactions.py
│  │  ├─ routes_rules.py
│  │  └─ routes_dashboard.py
│  ├─ templates/
│  │  ├─ base.html
│  │  ├─ import.html
│  │  ├─ dashboard.html
│  │  ├─ transactions.html
│  │  └─ rules.html
│  └─ static/
│     ├─ css/
│     └─ js/
│        ├─ dashboard.js
│        └─ transactions.js
├─ data/
│  └─ spending_analyzer.db       # local SQLite (gitignored)
├─ tests/
│  ├─ test_csv_parser.py
│  ├─ test_categorization.py
│  └─ test_analytics.py
└─ scripts/
   ├─ dev.sh
   └─ seed_sample_data.py
```

## Dependencies
Minimal recommended stack:
- **Python 3.11+**
- **FastAPI** (or Flask) for local API/web server
- **Uvicorn** (if FastAPI)
- **SQLite** (built-in `sqlite3`)
- **Pydantic** for request/response validation
- **Jinja2** for templates
- **Chart.js** for charts
- **python-dateutil** for robust date parsing
- **pandas** *(optional)* for parser convenience on messy CSVs
- **pytest** for tests

If you want the lightest dependency footprint, drop pandas and keep csv parsing with stdlib.
