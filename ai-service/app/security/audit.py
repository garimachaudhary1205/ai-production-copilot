"""Append-only audit trail. Every sensitive action (tool call that touches data,
approval, PR creation) is recorded so the system is accountable."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from typing import List

from .. import config

_LOG_PATH = config.DATA_DIR / "audit.log"
_LOCK = threading.Lock()


def record(actor: str, action: str, detail: dict) -> dict:
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "actor": actor,
        "action": action,
        "detail": detail,
    }
    with _LOCK:
        with _LOG_PATH.open("a") as f:
            f.write(json.dumps(entry) + "\n")
    return entry


def tail(n: int = 50) -> List[dict]:
    if not _LOG_PATH.exists():
        return []
    lines = _LOG_PATH.read_text().splitlines()[-n:]
    return [json.loads(l) for l in lines]
