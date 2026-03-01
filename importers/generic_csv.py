from __future__ import annotations

from dataframe import DataFrame

REQUIRED = {"date", "description", "amount"}


def can_parse(df: DataFrame, filename: str) -> bool:
    cols = {c.strip().lower() for c in df.columns}
    return REQUIRED.issubset(cols)


def normalize(df: DataFrame, filename: str) -> DataFrame:
    out: list[dict[str, str]] = []
    for row in df.iter_rows():
        lowered = {k.strip().lower(): (v or "").strip() for k, v in row.items()}
        out.append(
            {
                "date": lowered.get("date", ""),
                "description": lowered.get("description", ""),
                "amount": lowered.get("amount", ""),
                "account": lowered.get("account", ""),
                "source": filename,
                "merchant": lowered.get("merchant", ""),
                "category": lowered.get("category", ""),
            }
        )
    return DataFrame(out)
