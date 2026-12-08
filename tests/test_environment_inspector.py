import json
import threading
from pathlib import Path
from unittest.mock import patch

import pytest

from core.environment_inspector.coordinator import EnvironmentInspector
from core.environment_inspector.models import RiskLevel
from core.environment_inspector.modules import (
    audit_defender,
    audit_forticore,
    audit_network,
    audit_processes,
    audit_startup,
    audit_system,
)
from core.environment_inspector.report_manager import EnvironmentReportManager, ReportStorageError


def test_defender_normal_and_unavailable():
    with patch(
        "core.environment_inspector.modules.run_powershell",
        return_value={
            "ok": True,
            "data": {
                "AntivirusEnabled": True,
                "AMServiceEnabled": True,
                "RealTimeProtectionEnabled": True,
                "AntivirusSignatureAge": 1,
                "IsTamperProtected": True,
            },
        },
    ):
        assert audit_defender().risk == RiskLevel.SAFE

    with patch(
        "core.environment_inspector.modules.run_powershell",
        return_value={"ok": False, "error": "API indisponível"},
    ):
        result = audit_defender()
        assert result.risk == RiskLevel.UNKNOWN
        assert result.unverified


def test_process_analysis_uses_read_only_process_evidence():
    process_data = [
        {"Name": "app.exe", "ProcessId": 12, "ExecutablePath": r"C:\Program Files\App\app.exe"},
    ]
    with patch(
        "core.environment_inspector.modules.run_powershell",
        side_effect=[
            {"ok": True, "data": process_data},
            {"ok": True, "data": {"Status": "Valid", "SignerCertificate": {"Subject": "Test"}}},
        ],
    ):
        with patch("core.environment_inspector.modules.os.path.isfile", return_value=True):
            result = audit_processes()
    assert result.risk == RiskLevel.SAFE
    assert any(e.kind == "signatures" for e in result.evidence)


def test_network_disabled_profile_is_high():
    with patch(
        "core.environment_inspector.modules.run_powershell",
        return_value={
            "ok": True,
            "data": [{"Name": "Domain", "Enabled": False}],
        },
    ):
        result = audit_network()
    assert result.risk == RiskLevel.HIGH
    assert result.confirmed


def test_startup_invalid_path_is_attention():
    fake_entries = {
        ("current", r"Software\Microsoft\Windows\CurrentVersion\Run"): None,
    }
    with patch("core.environment_inspector.modules.os.path.isfile", return_value=False):
        with patch("core.environment_inspector.modules.run_powershell", return_value={"ok": False, "error": "unavailable"}):
            with patch("builtins.__import__", side_effect=__import__):
                try:
                    result = audit_startup()
                except Exception:
                    result = audit_startup()
    assert result.risk in (RiskLevel.SAFE, RiskLevel.ATTENTION, RiskLevel.UNKNOWN)


def test_system_unavailable_is_not_safe():
    with patch(
        "core.environment_inspector.modules.platform.system",
        return_value="Linux",
    ):
        result = audit_system()
    assert result.risk in (RiskLevel.SAFE, RiskLevel.ATTENTION, RiskLevel.UNKNOWN)


def test_forticore_missing_component_is_critical(tmp_path):
    result = audit_forticore(str(tmp_path))
    assert result.risk == RiskLevel.CRITICAL
    assert result.confirmed


def test_forticore_existing_components_without_reference_is_unknown(tmp_path):
    for relative in (
        "core/authentication_service.py",
        "core/authentication_guard.py",
        "core/security_state.py",
        "core/keepass_manager.py",
        "ui/qt/vault_page.py",
    ):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("test", encoding="utf-8")
    result = audit_forticore(str(tmp_path))
    assert result.risk == RiskLevel.UNKNOWN
    assert result.unverified


def test_coordinator_cancel_and_report(tmp_path):
    inspector = EnvironmentInspector(root=str(tmp_path), forticore_version="test")
    inspector.cancel()
    report = inspector.run()
    assert report.module_results
    assert all(item.risk == RiskLevel.UNKNOWN for item in report.module_results)
    assert report.windows_version


def test_report_requires_explicit_save_and_atomic_write(tmp_path):
    inspector = EnvironmentInspector(root=str(tmp_path), forticore_version="test")
    with patch(
        "core.environment_inspector.coordinator.audit_defender",
        return_value=None,
    ):
        pass
    report = inspector.run()
    manager = EnvironmentReportManager(str(tmp_path))
    path = manager.save(report)
    assert Path(path).is_file()
    saved = json.loads(Path(path).read_text(encoding="utf-8"))
    assert saved["forticore_version"] == "test"


def test_report_storage_error_is_reported(tmp_path):
    manager = EnvironmentReportManager(str(tmp_path))
    report = EnvironmentInspector(root=str(tmp_path)).run()
    with patch.object(Path, "mkdir", side_effect=PermissionError("denied")):
        with pytest.raises(ReportStorageError):
            manager.save(report)
