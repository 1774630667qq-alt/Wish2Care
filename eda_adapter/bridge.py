from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class BridgeError(RuntimeError):
    pass


@dataclass
class BridgeClient:
    base_url: str = "http://127.0.0.1:49620"
    timeout: float = 30.0

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        url = self.base_url.rstrip("/") + path
        body = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        try:
            with urlopen(Request(url, data=body, method=method, headers=headers), timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
            result = json.loads(raw)
        except HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")
            except OSError:
                pass
            suffix = f": {detail}" if detail else ""
            raise BridgeError(f"Bridge {method} {path} failed: {exc}{suffix}") from exc
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise BridgeError(f"Bridge {method} {path} failed: {exc}") from exc
        if isinstance(result, dict) and result.get("error"):
            raise BridgeError(str(result["error"]))
        return result

    def health(self) -> dict[str, Any]:
        result = self.request("GET", "/health")
        if result.get("service") != "easyeda-bridge":
            raise BridgeError("Unexpected Bridge service identity")
        return result

    def windows(self) -> dict[str, Any]:
        return self.request("GET", "/eda-windows")

    def select_window(self, window_id: str) -> dict[str, Any]:
        result = self.request("POST", "/eda-windows/select", {"windowId": window_id})
        if not result.get("success") or result.get("activeWindowId") != window_id:
            raise BridgeError(f"Bridge did not activate window: {result}")
        return result

    def execute(self, code: str, window_id: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": code}
        if window_id:
            payload["windowId"] = window_id
        result = self.request("POST", "/execute", payload)
        if not result.get("success"):
            raise BridgeError(str(result.get("error", result)))
        return result


class EdaSession:
    def __init__(self, bridge: BridgeClient | None = None, *, window_id: str | None = None):
        self.bridge = bridge or BridgeClient()
        self.window_id = window_id

    def connect(self) -> dict[str, Any]:
        health = self.bridge.health()
        windows = self.bridge.windows()
        candidates = [item for item in windows.get("windows", []) if item.get("connected")]
        target = self.window_id or windows.get("activeWindowId")
        if not target and len(candidates) == 1:
            target = candidates[0].get("windowId")
        if not target or not any(item.get("windowId") == target for item in candidates):
            raise BridgeError(f"No connected target EDA window: {windows}")
        selection = self.bridge.select_window(target)
        self.window_id = target
        return {"health": health, "windows": windows, "selection": selection}

    def execute(self, code: str) -> dict[str, Any]:
        if not self.window_id:
            self.connect()
        return self.bridge.execute(code, self.window_id)

    def project_info(self) -> dict[str, Any]:
        return self.execute("return await eda.dmt_Project.getCurrentProjectInfo();")

    def wait_for_persist(self, project_id: str, timeout_ms: int = 60000) -> dict[str, Any]:
        code = f"return await eda.sch_SourceDocument.waitForPersistReady({{projectId:{json.dumps(project_id)}, timeoutMs:{int(timeout_ms)}}});"
        return self.execute(code)

    def wait_for_consistent(self, timeout_ms: int = 60000) -> dict[str, Any]:
        return self.execute(f"return await eda.sch_Document.waitForAllDocsConsistent({{timeoutMs:{int(timeout_ms)}}});")

    def open_and_ready(self, document_uuid: str, timeout_ms: int = 60000) -> dict[str, Any]:
        code = f"const tab=await eda.dmt_EditorControl.openDocument({json.dumps(document_uuid)}); const ready=tab && await eda.dmt_EditorControl.waitForDocumentReady(tab,{int(timeout_ms)}); return {{tab,ready,doc:await eda.dmt_SelectControl.getCurrentDocumentInfo()}};"
        return self.execute(code)

    def command_group(self, name: str = "wish2care") -> "CommandGroup":
        return CommandGroup(self, name)


class CommandGroup:
    def __init__(self, session: EdaSession, name: str):
        self.session = session
        self.name = name
        self.group_id: str | None = None

    def __enter__(self) -> "CommandGroup":
        result = self.session.execute(f"return await eda.pcb_Document.beginCommandGroup({json.dumps(self.name)});")
        value = result.get("result")
        self.group_id = value.get("groupId") if isinstance(value, dict) else None
        if not self.group_id:
            raise BridgeError(f"PCB command group was not created: {result}")
        return self

    def commit(self) -> bool:
        if not self.group_id:
            raise BridgeError("No active command group")
        result = self.session.execute(f"return await eda.pcb_Document.commitCommandGroup({json.dumps(self.group_id)});")
        return bool(result.get("result"))

    def rollback(self) -> bool:
        if not self.group_id:
            return False
        result = self.session.execute(f"return await eda.pcb_Document.rollbackCommandGroup({json.dumps(self.group_id)});")
        return bool(result.get("result"))

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc_type is None:
            self.commit()
        else:
            self.rollback()
        return False
