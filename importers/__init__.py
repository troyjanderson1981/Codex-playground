from __future__ import annotations

from importlib import import_module
from pathlib import Path
from types import ModuleType

IMPORTER_PACKAGE = "importers"


def load_importers() -> list[tuple[str, ModuleType]]:
    importer_dir = Path(__file__).parent
    modules: list[tuple[str, ModuleType]] = []

    for file_path in sorted(importer_dir.glob("*.py")):
        if file_path.stem.startswith("_") or file_path.stem == "__init__":
            continue
        module_name = f"{IMPORTER_PACKAGE}.{file_path.stem}"
        module = import_module(module_name)
        modules.append((file_path.stem, module))

    return modules
