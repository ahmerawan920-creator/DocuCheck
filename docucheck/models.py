"""Shared data models used by every checker."""
from dataclasses import dataclass, asdict, field
from typing import Any

# Unit kinds that come from tabular files (CSV/XLSX). Language checks skip them.
TABULAR_KINDS = ("header", "row")


@dataclass
class DocumentUnit:
    text: str
    location: str
    kind: str = "text"


@dataclass
class Error:
    type: str
    severity: str
    location: str
    text: str
    suggestion: str
    explanation: str = ""
    source: str = "rule"

    def to_dict(self):
        return asdict(self)


@dataclass
class ParsedDocument:
    filename: str
    file_type: str
    units: list[DocumentUnit]
    warnings: list[str]
    extracted_text: str
    tables: dict[str, Any] = field(default_factory=dict)  # sheet name -> DataFrame

    @property
    def text(self) -> str:
        return "\n".join(unit.text for unit in self.units)
