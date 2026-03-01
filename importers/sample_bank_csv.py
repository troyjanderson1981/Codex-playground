from __future__ import annotations

from dataframe import DataFrame

REQUIRED = {"posted date", "details", "debit", "credit"}


def can_parse(df: DataFrame, filename: str) -> bool:
    cols = {c.strip().lower() for c in df.columns}
    return REQUIRED.issubset(cols)


def normalize(df: DataFrame, filename: str) -> DataFrame:
    out: list[dict[str, str]] = []
    for row in df.iter_rows():
        lowered = {k.strip().lower(): (v or "").strip() for k, v in row.items()}
        debit = lowered.get("debit", "").replace("$", "").replace(",", "")
        credit = lowered.get("credit", "").replace("$", "").replace(",", "")
        debit_val = float(debit) if debit else 0.0
        credit_val = float(credit) if credit else 0.0
        amount = f"{credit_val - debit_val}"

        out.append(
            {
                "date": lowered.get("posted date", ""),
                "description": lowered.get("details", ""),
                "amount": amount,
                "account": lowered.get("account name", "sample-bank"),
                "source": filename,
                "merchant": lowered.get("merchant", ""),
                "category": lowered.get("category", ""),
            }
        )
    return DataFrame(out)
