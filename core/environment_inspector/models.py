"""Data models for the read-only FortiCore Environment Inspector."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, Iterable, List, Optional


class RiskLevel(str, Enum):
    SAFE = "SEGURO"
    ATTENTION = "ATENÇÃO"
    HIGH = "ALTO"
    CRITICAL = "CRÍTICO"
    UNKNOWN = "NÃO FOI POSSÍVEL VERIFICAR"


@dataclass
class Evidence:
    kind: str
    summary: str
    details: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class InspectorResult:
    module: str
    risk: RiskLevel
    title: str
    justification: str
    evidence: List[Evidence] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)
    guidance: List[str] = field(default_factory=list)
    confirmed: bool = False
    unverified: bool = False

    def to_dict(self) -> Dict:
        value = asdict(self)
        value["risk"] = self.risk.value
        return value


@dataclass
class InspectorReport:
    generated_at: str
    forticore_version: str
    windows_version: str
    module_results: List[InspectorResult] = field(default_factory=list)

    @property
    def overall_risk(self) -> RiskLevel:
        order = {
            RiskLevel.UNKNOWN: 1,
            RiskLevel.SAFE: 0,
            RiskLevel.ATTENTION: 2,
            RiskLevel.HIGH: 3,
            RiskLevel.CRITICAL: 4,
        }
        if not self.module_results:
            return RiskLevel.UNKNOWN
        return max((item.risk for item in self.module_results), key=lambda risk: order[risk])

    def to_dict(self) -> Dict:
        return {
            "generated_at": self.generated_at,
            "forticore_version": self.forticore_version,
            "windows_version": self.windows_version,
            "overall_risk": self.overall_risk.value,
            "module_results": [item.to_dict() for item in self.module_results],
        }


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()
