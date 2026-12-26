# SPDX-License-Identifier: LicenseRef-ABPM
"""A40: wynik z dowodem (sprawdzacz twierdzeń i skaner gołych twierdzeń). Publiczne API modułu."""

from modules.proof.claims import Claim, Proof, Verdict, check_claims, parse_proof, strip_proof
from modules.proof.evidence import Evidence, ToolOutput
from modules.proof.gate import NOTE, StepProof, Unproven, better, is_unproven, judge, note
from modules.proof.rules import MAX_FIX_ITEMS, RULE, fix_prompt
from modules.proof.scan import Finding, scan
from modules.proof.service import (
    Analysis,
    Material,
    analyze,
    check_run,
    process_report,
    run_report,
    tool_outputs,
)

__all__ = [
    "MAX_FIX_ITEMS",
    "NOTE",
    "RULE",
    "Analysis",
    "Claim",
    "Evidence",
    "Finding",
    "Material",
    "Proof",
    "StepProof",
    "ToolOutput",
    "Unproven",
    "Verdict",
    "analyze",
    "better",
    "check_claims",
    "check_run",
    "fix_prompt",
    "is_unproven",
    "judge",
    "note",
    "parse_proof",
    "process_report",
    "run_report",
    "scan",
    "strip_proof",
    "tool_outputs",
]
