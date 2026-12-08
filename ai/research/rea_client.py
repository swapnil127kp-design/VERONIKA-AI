"""Runtime wrapper around official `rea-agents` CLI/MCP (no fabricated capabilities)."""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class ReaCliStatus:
    installed: bool
    executable: Optional[str]
    version: Optional[str] = None
    notes: str = ""


class ReaClient:
    """Interfaces with `rea-agents` CLI when installed, failing transparently otherwise."""

    def get_status(self) -> ReaCliStatus:
        exe = shutil.which("rea")
        if not exe:
            return ReaCliStatus(
                installed=False,
                executable=None,
                notes="`rea` CLI not found on PATH. Install with `npm install -g rea-agents` (kept separate from dev-time config).",
            )
        try:
            proc = subprocess.run(
                [exe, "--version"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            ver = (proc.stdout or proc.stderr or "").strip() or None
            return ReaCliStatus(installed=True, executable=exe, version=ver)
        except Exception as exc:
            return ReaCliStatus(installed=False, executable=exe, notes=str(exc))

    def analyze_target(
        self,
        target: str,
        command: str = "analyze",
        provider: Optional[str] = None,
        timeout: int = 30,
    ) -> Dict[str, object]:
        status = self.get_status()
        if not status.installed or not status.executable:
            return {
                "executed": False,
                "rea_available": False,
                "reason": status.notes,
                "command": None,
            }

        cmd: List[str] = [status.executable, command, target, "--json"]
        if provider:
            cmd.extend(["--provider", provider])

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            parsed = None
            if proc.stdout.strip():
                try:
                    parsed = json.loads(proc.stdout)
                except json.JSONDecodeError:
                    parsed = {"raw_stdout": proc.stdout[:4000]}
            return {
                "executed": proc.returncode == 0,
                "rea_available": True,
                "exit_code": proc.returncode,
                "result": parsed,
                "stderr": proc.stderr[:1000] if proc.stderr else "",
            }
        except subprocess.TimeoutExpired:
            return {"executed": False, "rea_available": True, "reason": "REA command timed out"}
        except Exception as exc:
            return {"executed": False, "rea_available": True, "reason": str(exc)}
