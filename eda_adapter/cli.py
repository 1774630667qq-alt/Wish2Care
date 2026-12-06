from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any


class EasyEdaCli:
    def __init__(self, path: str | Path = r"E:\lceda-pro\lceda-pro.exe", timeout: float = 30.0):
        self.path = str(path)
        self.timeout = timeout

    def run(self, *arguments: str) -> dict[str, Any]:
        completed = subprocess.run([self.path, *arguments], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=self.timeout)
        record: dict[str, Any] = {"path": self.path, "arguments": list(arguments), "returncode": completed.returncode, "stdout": completed.stdout, "stderr": completed.stderr}
        try:
            record["response"] = json.loads(completed.stdout)
        except json.JSONDecodeError:
            record["parseError"] = "stdout is not JSON"
        return record
