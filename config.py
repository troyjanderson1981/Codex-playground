from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class AppConfig:
    db_path: Path
    ingestion_allowlist: list[Path]


DEFAULT_CONFIG_PATH = Path("config.json")


def _normalize_paths(paths: list[str]) -> list[Path]:
    normalized: list[Path] = []
    for p in paths:
        if not p:
            continue
        normalized.append(Path(p).expanduser().resolve())
    return normalized


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> AppConfig:
    if not config_path.exists():
        db_path = Path("data/spending_analyzer.db")
        allowlist = [Path.cwd().resolve()]
        return AppConfig(db_path=db_path, ingestion_allowlist=allowlist)

    payload = json.loads(config_path.read_text(encoding="utf-8"))
    db_path = Path(payload.get("db_path", "data/spending_analyzer.db"))
    allowlist_raw = payload.get("ingestion_allowlist", [str(Path.cwd())])
    allowlist = _normalize_paths([str(p) for p in allowlist_raw])
    if not allowlist:
        allowlist = [Path.cwd().resolve()]
    return AppConfig(db_path=db_path, ingestion_allowlist=allowlist)
