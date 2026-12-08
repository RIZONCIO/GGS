"""Optional persistence for Environment Inspector reports."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Optional

from core.environment_inspector.models import InspectorReport


class ReportStorageError(OSError):
    pass


class EnvironmentReportManager:
    def __init__(self, vault_directory: str):
        self.report_directory = Path(vault_directory) / "environment_reports"

    def save(self, report: InspectorReport) -> str:
        try:
            self.report_directory.mkdir(parents=True, exist_ok=True)
            timestamp = report.generated_at.replace(":", "-").replace(".", "-")
            path = self.report_directory / f"environment-report-{timestamp}.json"
            temp_path = None
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=str(self.report_directory),
                prefix=".environment-report-",
                suffix=".tmp",
                delete=False,
            ) as file:
                temp_path = file.name
                json.dump(report.to_dict(), file, ensure_ascii=False, indent=2)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp_path, str(path))
            if os.name != "nt":
                os.chmod(str(path), 0o600)
            return str(path)
        except Exception as error:
            if "temp_path" in locals() and temp_path:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass
            raise ReportStorageError(f"Não foi possível salvar o relatório: {error}") from error
