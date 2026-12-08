"""Small read-only adapters for Windows APIs and system commands."""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from typing import Dict, Iterable, List, Optional


def run_powershell(
    script: str,
    timeout: float = 20.0,
) -> Dict:
    if platform.system().lower() != "windows":
        return {"ok": False, "error": "Esta verificação requer Windows.", "data": None}
    if os.name != "nt":
        return {"ok": False, "error": "O adaptador Windows não está disponível.", "data": None}
    executable = os.path.join(
        os.environ.get("SystemRoot", r"C:\Windows"),
        "System32",
        "WindowsPowerShell",
        "v1.0",
        "powershell.exe",
    )
    if not os.path.exists(executable):
        executable = "powershell.exe"
    command = [
        executable,
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-EncodedCommand",
        __import__("base64").b64encode(
            ("$ErrorActionPreference='Stop'; " + script).encode("utf-16le")
        ).decode("ascii"),
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=False,
            timeout=timeout,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Tempo limite da consulta do Windows.", "data": None}
    except OSError as error:
        return {"ok": False, "error": f"Falha ao iniciar o Windows PowerShell: {error}", "data": None}
    if completed.returncode != 0:
        stderr = completed.stderr.decode("utf-8", "replace").strip()
        return {"ok": False, "error": stderr or f"Código de saída {completed.returncode}", "data": None}
    output = completed.stdout.decode("utf-8-sig", "replace").strip()
    if not output:
        return {"ok": True, "error": None, "data": None}
    try:
        return {"ok": True, "error": None, "data": json.loads(output)}
    except json.JSONDecodeError:
        return {"ok": True, "error": None, "data": output}


def windows_version() -> str:
    try:
        release = platform.version()
        product = platform.platform()
        return f"{product}; build {release}"
    except Exception:
        return "Versão do Windows indisponível"


def is_windows() -> bool:
    return platform.system().lower() == "windows" and os.name == "nt"
