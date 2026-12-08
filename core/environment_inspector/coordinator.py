"""Coordinates explicit, cancellable environment audit execution."""

from __future__ import annotations

import threading
from typing import Callable, Dict, List, Optional

from core.environment_inspector.models import InspectorReport, InspectorResult, RiskLevel, utc_timestamp
from core.environment_inspector.modules import (
    audit_defender,
    audit_forticore,
    audit_network,
    audit_processes,
    audit_startup,
    audit_system,
)
from core.environment_inspector.windows_adapter import windows_version


class EnvironmentInspector:
    def __init__(self, root: Optional[str] = None, forticore_version: str = "1.0 Beta"):
        self.root = root
        self.forticore_version = forticore_version
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def reset(self) -> None:
        self.cancel_event.clear()

    def run(self, progress_callback: Optional[Callable[[str, int, str], None]] = None) -> InspectorReport:
        steps = [
            ("Defender", audit_defender),
            ("Processos", audit_processes),
            ("Inicialização", audit_startup),
            ("Rede", audit_network),
            ("Sistema", audit_system),
            ("FortiCore", lambda cancel_event=None: audit_forticore(self.root, cancel_event)),
        ]
        results: List[InspectorResult] = []
        for index, (name, action) in enumerate(steps, start=1):
            if progress_callback:
                progress_callback(name, int((index - 1) * 100 / len(steps)), f"Verificando {name}")
            if self.cancel_event.is_set():
                results.append(InspectorResult(name, RiskLevel.UNKNOWN, "Análise cancelada", "A análise foi cancelada pelo usuário.", unverified=True))
                continue
            try:
                result = action(self.cancel_event)
            except Exception as error:
                result = InspectorResult(
                    name,
                    RiskLevel.UNKNOWN,
                    f"{name} não pôde ser concluído",
                    "A etapa terminou com um erro controlado.",
                    limitations=[type(error).__name__],
                    unverified=True,
                )
            results.append(result)
            if progress_callback:
                progress_callback(name, int(index * 100 / len(steps)), f"{name} concluído")
        return InspectorReport(
            generated_at=utc_timestamp(),
            forticore_version=self.forticore_version,
            windows_version=windows_version(),
            module_results=results,
        )
