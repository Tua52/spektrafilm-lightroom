"""File-based protocol with the Lua side (LrTasks.execute only returns an exit code)."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any


def write_json_atomic(path: str | Path, data: Any) -> None:
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    for _ in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:  # Windows: reader holds the file open
            time.sleep(0.05)
    os.replace(tmp, path)


def read_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


class Progress:
    def __init__(self, progress_file: str | None, cancel_file: str | None, total: int):
        self.progress_file = progress_file
        self.cancel_file = cancel_file
        self.total = max(total, 1)

    def update(self, done: float, message: str) -> None:
        if self.progress_file:
            write_json_atomic(self.progress_file, {
                "fraction": min(max(done / self.total, 0.0), 1.0),
                "message": message,
                "time": time.time(),
            })

    def cancelled(self) -> bool:
        return bool(self.cancel_file) and os.path.exists(self.cancel_file)
