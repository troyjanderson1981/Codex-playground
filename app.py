from __future__ import annotations

import csv
import json
import logging
import sqlite3
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from statistics import mean, pstdev
from typing import Any

from config import AppConfig, load_config
from dataframe import DataFrame
from importers import load_importers

HOST = "127.0.0.1"
PORT = 8000
BASE_DIR = Path(__file__).parent
CONFIG: AppConfig = load_config(BASE_DIR / "config.json")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("spending_analyzer")

IMPORTERS = load_importers()


def get_conn() -> sqlite3.Connection:
    db_path = (BASE_DIR / CONFIG.db_path).resolve() if not CONFIG.db_path.is_absolute() else CONFIG.db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                account TEXT,
                date TEXT NOT NULL,
                description TEXT NOT NULL,
                amount REAL NOT NULL,
                category TEXT,
                merchant TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_tx_dedupe
            ON transactions(source, date, description, amount, COALESCE(account, ''))
            """
        )


def is_folder_allowed(folder: Path) -> bool:
    resolved = folder.resolve()
    for allowed in CONFIG.ingestion_allowlist:
        allowed_abs = (BASE_DIR / allowed).resolve() if not allowed.is_absolute() else allowed.resolve()
        if resolved == allowed_abs or allowed_abs in resolved.parents:
            return True
    return False


def parse_date(value: str) -> str:
    value = (value or "").strip()
    if not value:
        raise ValueError("missing date")
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue
    return value


def parse_amount(value: str) -> float:
    cleaned = (value or "").strip().replace("$", "").replace(",", "")
    if not cleaned:
        raise ValueError("missing amount")
    return float(cleaned)


def read_csv_as_df(file_path: Path) -> DataFrame:
    with file_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = [{k: (v or "") for k, v in row.items() if k is not None} for row in reader]
    return DataFrame(rows)


def detect_importer(df: DataFrame, filename: str):
    for importer_name, module in IMPORTERS:
        if module.can_parse(df, filename):
            return importer_name, module
    return None, None


def categorize_description(description: str) -> str:
    desc = description.lower()
    if any(k in desc for k in ["grocery", "supermarket", "market"]):
        return "Groceries"
    if any(k in desc for k in ["netflix", "spotify", "subscription", "prime", "hulu"]):
        return "Subscriptions"
    if any(k in desc for k in ["uber", "lyft", "gas", "fuel", "transit"]):
        return "Transport"
    if any(k in desc for k in ["rent", "mortgage", "landlord"]):
        return "Housing"
    if any(k in desc for k in ["restaurant", "cafe", "coffee", "dining"]):
        return "Dining"
    if any(k in desc for k in ["salary", "payroll", "paycheck"]):
        return "Income"
    return "Uncategorized"


def derive_merchant(description: str) -> str:
    clean = " ".join((description or "").strip().split())
    if not clean:
        return "Unknown"
    return clean.split(" ")[0].upper()


def process_file(conn: sqlite3.Connection, file_path: Path, dry_run: bool) -> dict[str, Any]:
    df = read_csv_as_df(file_path)
    importer_name, module = detect_importer(df, file_path.name)

    if module is None:
        return {
            "file": file_path.name,
            "importer": None,
            "would_import": 0,
            "inserted": 0,
            "skipped": len(df),
            "error": "no importer matched",
        }

    normalized = module.normalize(df, file_path.name)
    inserted = 0
    skipped = 0

    for row in normalized.iter_rows():
        try:
            tx_date = parse_date(row.get("date", ""))
            amount = parse_amount(row.get("amount", ""))
            description = row.get("description", "").strip() or "(no description)"
            account = row.get("account", "").strip() or None
            merchant = (row.get("merchant") or "").strip() or derive_merchant(description)
            category = (row.get("category") or "").strip() or categorize_description(description)
        except (ValueError, TypeError):
            skipped += 1
            continue

        if dry_run:
            inserted += 1
            continue

        before = conn.total_changes
        conn.execute(
            """
            INSERT OR IGNORE INTO transactions (source, account, date, description, amount, category, merchant)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (row.get("source", file_path.name), account, tx_date, description, amount, category, merchant),
        )
        if conn.total_changes > before:
            inserted += 1
        else:
            skipped += 1

    return {
        "file": file_path.name,
        "importer": importer_name,
        "would_import": inserted if dry_run else 0,
        "inserted": 0 if dry_run else inserted,
        "skipped": skipped,
        "error": None,
    }


def load_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    monthly = conn.execute(
        """
        SELECT substr(date, 1, 7) AS month,
               ROUND(SUM(CASE WHEN amount < 0 THEN -amount ELSE 0 END), 2) AS spend
        FROM transactions
        GROUP BY substr(date, 1, 7)
        ORDER BY month
        """
    ).fetchall()

    categories = conn.execute(
        """
        SELECT COALESCE(NULLIF(TRIM(category), ''), 'Uncategorized') AS category,
               ROUND(SUM(CASE WHEN amount < 0 THEN -amount ELSE 0 END), 2) AS spend
        FROM transactions
        GROUP BY COALESCE(NULLIF(TRIM(category), ''), 'Uncategorized')
        ORDER BY spend DESC
        """
    ).fetchall()

    return {"monthly": [dict(r) for r in monthly], "categories": [dict(r) for r in categories]}


def parse_tx_date(date_text: str) -> datetime | None:
    try:
        return datetime.strptime(date_text, "%Y-%m-%d")
    except ValueError:
        try:
            return datetime.fromisoformat(date_text)
        except ValueError:
            return None


def detect_recurring_charges(transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merchant_to_month_amounts: dict[str, dict[str, list[float]]] = {}

    for tx in transactions:
        amount = float(tx.get("amount", 0) or 0)
        if amount >= 0:
            continue
        dt = parse_tx_date(str(tx.get("date", "")))
        if not dt:
            continue
        merchant = (tx.get("merchant") or "").strip() or derive_merchant(str(tx.get("description", "")))
        month = dt.strftime("%Y-%m")
        merchant_to_month_amounts.setdefault(merchant, {}).setdefault(month, []).append(abs(amount))

    results: list[dict[str, Any]] = []
    for merchant, month_map in merchant_to_month_amounts.items():
        if len(month_map) < 3:
            continue
        month_avgs = [mean(v) for v in month_map.values() if v]
        if len(month_avgs) < 3:
            continue
        typical = mean(month_avgs)
        lower = typical * 0.9
        upper = typical * 1.1
        if all(lower <= value <= upper for value in month_avgs):
            results.append(
                {
                    "merchant": merchant,
                    "months": sorted(month_map.keys()),
                    "typical_amount": round(typical, 2),
                    "label": "possible subscription",
                }
            )

    return sorted(results, key=lambda r: (-len(r["months"]), -r["typical_amount"]))


def detect_spend_spikes(transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cat_month_spend: dict[str, dict[str, float]] = {}

    for tx in transactions:
        amount = float(tx.get("amount", 0) or 0)
        if amount >= 0:
            continue
        dt = parse_tx_date(str(tx.get("date", "")))
        if not dt:
            continue
        category = (tx.get("category") or "").strip() or "Uncategorized"
        month = dt.strftime("%Y-%m")
        cat_month_spend.setdefault(category, {})
        cat_month_spend[category][month] = cat_month_spend[category].get(month, 0.0) + abs(amount)

    spikes: list[dict[str, Any]] = []
    for category, month_map in cat_month_spend.items():
        months = sorted(month_map.keys())
        values = [month_map[m] for m in months]
        for idx, current in enumerate(values):
            trailing = values[max(0, idx - 6):idx]
            if len(trailing) < 3:
                continue
            trailing_mean = mean(trailing)
            trailing_std = pstdev(trailing)
            threshold = trailing_mean + (2 * trailing_std)
            if trailing_std == 0:
                is_spike = current > trailing_mean * 1.5 and current > 0
            else:
                is_spike = current > threshold
            if is_spike:
                spikes.append(
                    {
                        "category": category,
                        "month": months[idx],
                        "amount": round(current, 2),
                        "trailing_mean": round(trailing_mean, 2),
                        "trailing_std": round(trailing_std, 2),
                    }
                )

    return sorted(spikes, key=lambda s: s["amount"], reverse=True)


def top_merchants_90_days(transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    dates = [parse_tx_date(str(tx.get("date", ""))) for tx in transactions]
    valid_dates = [d for d in dates if d]
    if not valid_dates:
        return []
    latest = max(valid_dates)
    cutoff = latest - timedelta(days=90)

    merchant_spend: dict[str, float] = {}
    for tx in transactions:
        amount = float(tx.get("amount", 0) or 0)
        if amount >= 0:
            continue
        dt = parse_tx_date(str(tx.get("date", "")))
        if not dt or dt < cutoff:
            continue
        merchant = (tx.get("merchant") or "").strip() or derive_merchant(str(tx.get("description", "")))
        merchant_spend[merchant] = merchant_spend.get(merchant, 0.0) + abs(amount)

    ordered = sorted(merchant_spend.items(), key=lambda kv: kv[1], reverse=True)[:10]
    return [{"merchant": merchant, "spend": round(total, 2)} for merchant, total in ordered]


def cashflow_by_month(transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    month_map: dict[str, dict[str, float]] = {}

    for tx in transactions:
        amount = float(tx.get("amount", 0) or 0)
        dt = parse_tx_date(str(tx.get("date", "")))
        if not dt:
            continue
        month = dt.strftime("%Y-%m")
        month_map.setdefault(month, {"income": 0.0, "expenses": 0.0})

        description = str(tx.get("description", "")).upper()
        source = str(tx.get("source", "")).lower()
        is_income = amount > 0 and ("PAYROLL" in description or "checking" in source)

        if is_income:
            month_map[month]["income"] += amount
        elif amount < 0:
            month_map[month]["expenses"] += abs(amount)

    return [
        {
            "month": month,
            "income": round(values["income"], 2),
            "expenses": round(values["expenses"], 2),
            "net": round(values["income"] - values["expenses"], 2),
        }
        for month, values in sorted(month_map.items())
    ]


def load_insights(conn: sqlite3.Connection) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT source, account, date, description, amount,
               COALESCE(category, '') AS category,
               COALESCE(merchant, '') AS merchant
        FROM transactions
        ORDER BY date
        """
    ).fetchall()
    transactions = [dict(r) for r in rows]

    return {
        "recurring_charges": detect_recurring_charges(transactions),
        "spend_spikes": detect_spend_spikes(transactions),
        "top_merchants": top_merchants_90_days(transactions),
        "cashflow": cashflow_by_month(transactions),
    }


def wipe_data(conn: sqlite3.Connection) -> int:
    cursor = conn.execute("DELETE FROM transactions")
    conn.commit()
    return cursor.rowcount if cursor.rowcount is not None else 0


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, content_type: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/":
            html = (BASE_DIR / "templates" / "index.html").read_bytes()
            self._send(200, html, "text/html; charset=utf-8")
            return

        if self.path == "/health":
            self._send(200, json.dumps({"status": "ok"}).encode("utf-8"))
            return

        if self.path == "/summary":
            with get_conn() as conn:
                payload = json.dumps(load_summary(conn)).encode("utf-8")
            self._send(200, payload)
            return

        if self.path == "/insights":
            with get_conn() as conn:
                payload = json.dumps(load_insights(conn)).encode("utf-8")
            self._send(200, payload)
            return

        if self.path.startswith("/static/"):
            file_path = BASE_DIR / self.path.lstrip("/")
            if not file_path.exists() or not file_path.is_file():
                self._send(404, b"not found", "text/plain")
                return
            ctype = "text/plain"
            if file_path.suffix == ".css":
                ctype = "text/css; charset=utf-8"
            elif file_path.suffix == ".js":
                ctype = "application/javascript; charset=utf-8"
            self._send(200, file_path.read_bytes(), ctype)
            return

        self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/ingest":
            self._send(404, b"not found", "text/plain")
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length) if length > 0 else b"{}"
            payload = json.loads(body.decode("utf-8"))
            folder_path = (payload.get("folder_path") or "").strip()
            dry_run = bool(payload.get("dry_run", False))
            folder = Path(folder_path).expanduser()
        except Exception:
            self._send(400, json.dumps({"detail": "Invalid JSON payload"}).encode("utf-8"))
            return

        if not folder.exists() or not folder.is_dir():
            self._send(400, json.dumps({"detail": "folder_path must be an existing directory"}).encode("utf-8"))
            return

        if not is_folder_allowed(folder):
            self._send(403, json.dumps({"detail": "folder_path is outside ingestion allowlist"}).encode("utf-8"))
            return

        csv_files = sorted(folder.glob("*.csv"))
        file_results: list[dict[str, Any]] = []
        inserted = 0
        skipped = 0
        would_import = 0

        with get_conn() as conn:
            for file_path in csv_files:
                try:
                    result = process_file(conn, file_path, dry_run)
                except UnicodeDecodeError:
                    result = {
                        "file": file_path.name,
                        "importer": None,
                        "would_import": 0,
                        "inserted": 0,
                        "skipped": 1,
                        "error": "file is not UTF-8",
                    }
                file_results.append(result)
                inserted += result["inserted"]
                skipped += result["skipped"]
                would_import += result["would_import"]

            if not dry_run:
                conn.commit()

        logger.info(
            "Ingest completed files_found=%s files_processed=%s inserted=%s skipped=%s dry_run=%s",
            len(csv_files),
            len(file_results),
            inserted,
            skipped,
            dry_run,
        )

        response = {
            "dry_run": dry_run,
            "files_found": len(csv_files),
            "files_processed": len(file_results),
            "inserted": inserted,
            "would_import": would_import,
            "skipped": skipped,
            "files": file_results,
        }
        self._send(200, json.dumps(response).encode("utf-8"))

    def do_DELETE(self) -> None:  # noqa: N802
        if self.path != "/data":
            self._send(404, b"not found", "text/plain")
            return

        with get_conn() as conn:
            deleted = wipe_data(conn)

        logger.info("Delete all data executed rows_deleted=%s", deleted)
        self._send(200, json.dumps({"status": "ok", "rows_deleted": deleted}).encode("utf-8"))


def run() -> None:
    init_db()
    logger.info("Starting server host=%s port=%s db=%s", HOST, PORT, CONFIG.db_path)
    server = HTTPServer((HOST, PORT), Handler)
    server.serve_forever()


if __name__ == "__main__":
    run()
