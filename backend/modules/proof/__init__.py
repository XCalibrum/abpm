# SPDX-License-Identifier: LicenseRef-ABPM
"""A40: wynik z dowodem (sprawdzacz twierdzeń i skaner gołych twierdzeń). Publiczne API modułu."""

from modules.proof.claims import Claim, Proof, Verdict, check_claims, parse_proof
from modules.proof.evidence import Evidence, ToolOutput
from modules.proof.scan import Finding, scan
from modules.proof.service import (
    Analysis,
    Material,
    analyze,
    process_report,
    run_report,
    tool_outputs,
)

__all__ = [
    "Analysis",
    "Claim",
    "Evidence",
    "Finding",
    "Material",
    "Proof",
    "ToolOutput",
    "Verdict",
    "analyze",
    "check_claims",
    "parse_proof",
    "process_report",
    "run_report",
    "scan",
    "tool_outputs",
]
