from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass
class DataFrame:
    rows: list[dict[str, str]]

    @property
    def columns(self) -> list[str]:
        cols: list[str] = []
        seen = set()
        for row in self.rows:
            for key in row.keys():
                if key not in seen:
                    seen.add(key)
                    cols.append(key)
        return cols

    def __len__(self) -> int:
        return len(self.rows)

    def iter_rows(self) -> Iterable[dict[str, str]]:
        return self.rows

    def select(self, columns: list[str]) -> "DataFrame":
        return DataFrame([{col: row.get(col, "") for col in columns} for row in self.rows])
