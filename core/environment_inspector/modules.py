"""Read-only environment audit modules."""

from __future__ import annotations

import hashlib
import os
import platform
import threading
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

from core.environment_inspector.models import Evidence, InspectorResult, RiskLevel
from core.environment_inspector.windows_adapter import is_windows, run_powershell, windows_version


def _cancelled(cancel_event: Optional[threading.Event]) -> bool:
    return cancel_event is not None and cancel_event.is_set()


def audit_defender(cancel_event=None) -> InspectorResult:
    if _cancelled(cancel_event):
        return InspectorResult("Defender", RiskLevel.UNKNOWN, "Análise cancelada", "A etapa foi cancelada.", unverified=True)
    result = run_powershell(
        "$s=Get-MpComputerStatus -ErrorAction Stop | "
        "Select-Object AMServiceEnabled,AntivirusEnabled,AntispywareEnabled,"
        "RealTimeProtectionEnabled,AntivirusSignatureLastUpdated,"
        "AntivirusSignatureAge,AntispywareSignatureLastUpdated,IsTamperProtected;"
        "$s | ConvertTo-Json -Compress"
    )
    if not result["ok"]:
        return InspectorResult(
            "Defender",
            RiskLevel.UNKNOWN,
            "Microsoft Defender não pôde ser verificado",
            "A interface oficial não respondeu ou não está disponível.",
            evidence=[Evidence("api", "Falha na consulta", {"error": result["error"]})],
            limitations=[result["error"]],
            guidance=["Verifique permissões e disponibilidade do Windows Security."],
            unverified=True,
        )
    data = result["data"]
    if not isinstance(data, dict):
        return InspectorResult(
            "Defender", RiskLevel.UNKNOWN, "Informações incompletas",
            "O status do Defender não foi retornado no formato esperado.",
            evidence=[Evidence("api", "Resposta inesperada", {"data": str(data)[:500]})],
            unverified=True,
        )
    active = bool(data.get("AntivirusEnabled") or data.get("AMServiceEnabled"))
    realtime = bool(data.get("RealTimeProtectionEnabled"))
    tamper = bool(data.get("IsTamperProtected"))
    age = data.get("AntivirusSignatureAge")
    risk = RiskLevel.SAFE
    if not active or not realtime:
        risk = RiskLevel.HIGH
    elif age is not None and isinstance(age, (int, float)) and age > 7:
        risk = RiskLevel.ATTENTION
    return InspectorResult(
        "Defender",
        risk,
        "Estado do Microsoft Defender",
        "Proteção ativa e tempo real disponíveis." if risk == RiskLevel.SAFE else
        "Uma proteção relevante está desativada ou desatualizada.",
        evidence=[Evidence("defender_status", "Get-MpComputerStatus", data)],
        limitations=["Um antivírus de terceiros pode substituir parte da proteção do Defender."],
        guidance=["Abra Segurança do Windows e revise proteção contra vírus e ameaças."],
        confirmed=risk != RiskLevel.SAFE,
    )


def audit_processes(cancel_event=None) -> InspectorResult:
    if _cancelled(cancel_event):
        return InspectorResult("Processos", RiskLevel.UNKNOWN, "Análise cancelada", "A etapa foi cancelada.", unverified=True)
    result = run_powershell(
        "Get-CimInstance Win32_Process -ErrorAction Stop | "
        "Where-Object { $_.ExecutablePath } | "
        "Select-Object -First 300 Name,ProcessId,ExecutablePath,Owner | "
        "ConvertTo-Json -Compress"
    )
    if not result["ok"]:
        return InspectorResult(
            "Processos", RiskLevel.UNKNOWN, "Processos não puderam ser verificados",
            "Não foi possível consultar a tabela de processos.",
            evidence=[Evidence("api", "Falha na consulta", {"error": result["error"]})],
            limitations=[result["error"]],
            unverified=True,
        )
    data = result["data"]
    processes = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
    suspects = []
    missing = []
    for process in processes:
        path = str(process.get("ExecutablePath") or "")
        name = str(process.get("Name") or "")
        if path and not os.path.isfile(path):
            missing.append({"name": name, "path": path})
        normalized = path.lower().replace("\\\\", "\\")
        if normalized and not normalized.startswith((r"c:\windows", r"c:\program files", r"c:\program files (x86)", r"c:\users\\")):
            suspects.append({"name": name, "path": path, "reason": "Localização fora das áreas comuns"})
    signature_evidence = []
    unique_paths = []
    for process in processes:
        path = str(process.get("ExecutablePath") or "")
        if path and os.path.isfile(path) and path not in unique_paths:
            unique_paths.append(path)
        if len(unique_paths) >= 20:
            break
    if unique_paths:
        escaped = ", ".join("'" + path.replace("'", "''") + "'" for path in unique_paths)
        signature_result = run_powershell(
            "@(" + escaped + ") | ForEach-Object { "
            "$s=Get-AuthenticodeSignature -LiteralPath $_ -ErrorAction SilentlyContinue; "
            "[PSCustomObject]@{Path=$_;Status=[string]$s.Status;"
            "Signer=[string]$s.SignerCertificate.Subject} } | ConvertTo-Json -Compress",
            timeout=30,
        )
        if signature_result["ok"]:
            signature_data = signature_result["data"]
            signature_evidence = signature_data if isinstance(signature_data, list) else ([signature_data] if isinstance(signature_data, dict) else [])
        else:
            signature_evidence = [{"error": signature_result["error"]}]
    risk = RiskLevel.ATTENTION if suspects or missing else RiskLevel.SAFE
    return InspectorResult(
        "Processos",
        risk,
        "Análise de processos",
        "Nenhum indicador de localização incomum ou executável ausente foi encontrado."
        if risk == RiskLevel.SAFE else
        "Existem locais incomuns ou referências de processo que merecem investigação.",
        evidence=[
            Evidence("processes", "Contagem consultada", {"count": len(processes)}),
            Evidence("indicators", "Indicadores de revisão", {"location": suspects[:50], "missing": missing[:50]}),
            Evidence("signatures", "Assinaturas digitais consultadas", {"items": signature_evidence[:50]}),
        ],
        limitations=["Processos desconhecidos não são classificados como maliciosos; assinatura digital não foi validada nesta etapa."],
        guidance=["Investigue apenas processos cuja localização e certificado não possam ser explicados."],
        confirmed=bool(suspects or missing),
    )


def audit_startup(cancel_event=None) -> InspectorResult:
    if _cancelled(cancel_event):
        return InspectorResult("Inicialização", RiskLevel.UNKNOWN, "Análise cancelada", "A etapa foi cancelada.", unverified=True)
    entries = []
    missing = []
    try:
        import winreg
        roots = (
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run"),
            (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\RunOnce"),
        )
        for root, path in roots:
            try:
                with winreg.OpenKey(root, path, 0, winreg.KEY_READ) as key:
                    index = 0
                    while True:
                        try:
                            name, value, value_type = winreg.EnumValue(key, index)
                            index += 1
                        except OSError:
                            break
                        executable = str(value).strip('"').split(" ")[0]
                        exists = os.path.exists(executable)
                        item = {"name": name, "command": str(value), "path": executable, "registry": path}
                        entries.append(item)
                        if not exists:
                            missing.append(item)
            except OSError:
                continue
    except (ImportError, AttributeError):
        return InspectorResult(
            "Inicialização", RiskLevel.UNKNOWN, "Inicialização não pôde ser verificada",
            "O adaptador de registro não está disponível nesta instalação.",
            limitations=["A leitura do registro do Windows não foi possível."],
            unverified=True,
        )
    signature_evidence = []
    valid_paths = [item["path"] for item in entries if item["path"] and os.path.isfile(item["path"])]
    if valid_paths:
        escaped = ", ".join("'" + path.replace("'", "''") + "'" for path in valid_paths[:20])
        signature_result = run_powershell(
            "@(" + escaped + ") | ForEach-Object { "
            "$s=Get-AuthenticodeSignature -LiteralPath $_ -ErrorAction SilentlyContinue; "
            "[PSCustomObject]@{Path=$_;Status=[string]$s.Status;"
            "Signer=[string]$s.SignerCertificate.Subject} } | ConvertTo-Json -Compress",
            timeout=30,
        )
        if signature_result["ok"]:
            data = signature_result["data"]
            signature_evidence = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
        else:
            signature_evidence = [{"error": signature_result["error"]}]
    risk = RiskLevel.ATTENTION if missing else RiskLevel.SAFE
    return InspectorResult(
        "Inicialização",
        risk,
        "Programas de inicialização",
        "Nenhuma entrada inválida foi encontrada." if risk == RiskLevel.SAFE
        else "Existem entradas de inicialização que apontam para caminhos inexistentes.",
        evidence=[
            Evidence("startup_entries", "Entradas lidas", {"count": len(entries), "missing": missing[:50]}),
            Evidence("signatures", "Assinaturas consultadas", {"items": signature_evidence[:50]}),
        ],
        limitations=["Não foram incluídas todas as tarefas do Agendador ou serviços nesta etapa."],
        guidance=["Revise entradas inválidas no Gerenciador de Tarefas ou aplicativos de inicialização."],
        confirmed=bool(missing),
    )


def audit_network(cancel_event=None) -> InspectorResult:
    if _cancelled(cancel_event):
        return InspectorResult("Rede", RiskLevel.UNKNOWN, "Análise cancelada", "A etapa foi cancelada.", unverified=True)
    result = run_powershell(
        "Get-NetFirewallProfile -ErrorAction Stop | "
        "Select-Object Name,Enabled,DefaultInboundAction,DefaultOutboundAction,"
        "NotifyOnListen,AllowUnicastResponseToMulticast | ConvertTo-Json -Compress"
    )
    if not result["ok"]:
        result = run_powershell(
            "netsh advfirewall show allprofiles",
            timeout=15,
        )
    if not result["ok"]:
        return InspectorResult(
            "Rede", RiskLevel.UNKNOWN, "Firewall não pôde ser verificado",
            "As interfaces disponíveis não retornaram o estado do firewall.",
            evidence=[Evidence("api", "Falha na consulta", {"error": result["error"]})],
            limitations=[result["error"]],
            unverified=True,
        )
    data = result["data"]
    profiles = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
    disabled = [
        profile for profile in profiles
        if isinstance(profile, dict) and not bool(profile.get("Enabled"))
    ]
    risk = RiskLevel.HIGH if disabled else RiskLevel.SAFE
    if isinstance(data, str):
        disabled = ["texto netsh"] if "State                                 OFF" in data else []
        risk = RiskLevel.HIGH if disabled else RiskLevel.SAFE
    return InspectorResult(
        "Rede",
        risk,
        "Firewall do Windows",
        "Perfis consultados estão ativos." if risk == RiskLevel.SAFE
        else "Um ou mais perfis do firewall aparecem desativados.",
        evidence=[Evidence("network", "Perfis do firewall", {"profiles": data if not isinstance(data, str) else data[:4000]})],
        guidance=["Revise o Firewall do Windows Defender em Segurança do Windows."],
        confirmed=bool(disabled),
    )


def audit_system(cancel_event=None) -> InspectorResult:
    if _cancelled(cancel_event):
        return InspectorResult("Sistema", RiskLevel.UNKNOWN, "Análise cancelada", "A etapa foi cancelada.", unverified=True)
    evidence = {"windows_version": windows_version()}
    indicators = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", 0, winreg.KEY_READ) as key:
            for name in ("ProductName", "DisplayVersion", "CurrentBuild", "UBR"):
                try:
                    evidence[name] = winreg.QueryValueEx(key, name)[0]
                except OSError:
                    pass
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\Setup", 0, winreg.KEY_READ) as key:
                pending, _ = winreg.QueryValueEx(key, "PendingFileRenameOperations")
                evidence["pending_file_rename_operations"] = bool(pending)
        except OSError:
            pass
    except (ImportError, OSError):
        return InspectorResult(
            "Sistema", RiskLevel.UNKNOWN, "Sistema não pôdo ser verificado",
            "Informações básicas do Windows não estão disponíveis.",
            evidence=[Evidence("system", "Versão", evidence)],
            limitations=["A consulta ao registro não está disponível."],
            unverified=True,
        )
    reboot = evidence.get("pending_file_rename_operations")
    risk = RiskLevel.ATTENTION if reboot else RiskLevel.SAFE
    return InspectorResult(
        "Sistema",
        risk,
        "Informações de atualização e sistema",
        "Nenhuma condição pendente simples foi detectada." if risk == RiskLevel.SAFE
        else "Uma atualização ou reinicialização parece pendente; isso não confirma uma vulnerabilidade.",
        evidence=[Evidence("system", "Versão e estado", evidence)],
        limitations=["A API não afirma, isoladamente, quais CVEs afetam o sistema."],
        guidance=["Abra Windows Update e confira atualizações instaladas e pendentes."],
        confirmed=False,
    )


def audit_forticore(root: Optional[str] = None, cancel_event=None) -> InspectorResult:
    if _cancelled(cancel_event):
        return InspectorResult("FortiCore", RiskLevel.UNKNOWN, "Análise cancelada", "A etapa foi cancelada.", unverified=True)
    root_path = Path(root or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    essential = [
        root_path / "core" / "authentication_service.py",
        root_path / "core" / "authentication_guard.py",
        root_path / "core" / "security_state.py",
        root_path / "core" / "keepass_manager.py",
        root_path / "ui" / "qt" / "vault_page.py",
    ]
    files = []
    missing = []
    for path in essential:
        if not path.is_file():
            missing.append(str(path))
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        files.append({"path": str(path), "sha256": digest, "size": path.stat().st_size})
    if missing:
        risk = RiskLevel.CRITICAL
        justification = "Um componente essencial do FortiCore está ausente."
    else:
        risk = RiskLevel.UNKNOWN
        justification = "Os arquivos existem, mas não há uma referência confiável protegida contra alterações para comprovar sua legitimidade."
    return InspectorResult(
        "FortiCore",
        risk,
        "Integridade dos componentes FortiCore",
        justification,
        evidence=[Evidence("forticore_files", "Hashes locais calculados", {"files": files, "missing": missing})],
        limitations=[
            "Hashes locais não são prova de legitimidade sem uma referência externa segura.",
            "Nenhuma chave pública de distribuição ou manifesto assinado está disponível nesta implementação.",
        ],
        guidance=["Restaure componentes essenciais apenas por uma instalação oficial verificada."],
        confirmed=bool(missing),
        unverified=not missing,
    )
