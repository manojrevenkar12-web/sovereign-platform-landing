from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=4)
def load(root: str = str(ROOT)) -> dict:
    return json.loads((Path(root) / "config/platform.json").read_text())
