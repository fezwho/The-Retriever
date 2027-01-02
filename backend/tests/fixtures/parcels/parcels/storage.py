import json
import os
from pathlib import Path


def save(path: Path, parcels: list[dict]) -> None:
    """A crash halfway must not leave a broken file, so write next to it and swap."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(parcels), encoding="utf-8")
    os.replace(temporary, path)


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))
