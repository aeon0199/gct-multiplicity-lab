from __future__ import annotations

import tomllib
from pathlib import Path

from .models import ScanConfig


def load_scan_config(path: Path) -> ScanConfig:
    root = path.parent.parent.resolve()
    with path.open("rb") as handle:
        payload = tomllib.load(handle)
    return ScanConfig.from_dict(payload, root=root)
