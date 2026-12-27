# SPDX-License-Identifier: LicenseRef-ABPM
"""Agent może wydłużyć poczekalnię skutków, ale nie może jej skrócić, wyłączyć ani ominąć. To decyzja człowieka w UI.

Poczekalnia chroni przed agentem, więc zakaz jest w kodzie, a nie tylko w opisie narzędzia.
"""

from __future__ import annotations

from app.core.errors import DomainError
from modules import processes, services

OPERATION = (
    "Ta operacja czeka w poczekalni ({minutes} min). Możesz ten czas wydłużyć. Skraca go, wyłącza, zmienia klasę "
    "skutku i usuwa operację człowiek na ekranie usługi."
)
STEP = (
    "Nie ustawiasz skip_hold (krok „{step}”). Wysyłkę bez poczekalni włącza człowiek w edytorze procesu. "
    "Zapisz krok bez tego pola."
)


def ensure_operation(before: services.OperationDef, after: services.OperationDef | None) -> None:
    """``after`` puste = usunięcie operacji (dałoby się ją potem dodać bez poczekalni)."""
    if not before.holds():
        return
    if after is None or not after.holds() or after.hold_minutes < before.hold_minutes:
        raise DomainError(
            "builder.escalation", OPERATION.format(minutes=before.hold_minutes), status_code=403
        )


CONTROL = (
    "Nie zmniejszasz listy argumentów sterujących (control). To bariera na dane spoza firmy, więc argument jako zwykłą "
    "treść oznacza człowiek na ekranie usługi."
)


def ensure_control(before: services.OperationDef | None, after: services.OperationDef) -> None:
    """Agent może dopisać argument sterujący, ale nie może go wyłączyć ani skasować wpisu człowieka."""
    known = before.control if before is not None else {}
    disarmed = any(v is False and known.get(k) is not False for k, v in after.control.items())
    dropped = any(v and after.control.get(k) is not True for k, v in known.items())
    if disarmed or dropped:
        raise DomainError("builder.escalation", CONTROL, status_code=403)


def _exceptions(spec: processes.ProcessSpec) -> dict[str, tuple[object, ...]]:
    """Kroki z wyjątkiem i to, czego wyjątek dotyczy: usługa z operacją albo agent."""
    agent_of = {p.id: p.agent_id for p in spec.pools}
    return {
        step.id: (step.kind, step.service_id, step.service_operation, agent_of.get(step.pool))
        for step in spec.steps
        if step.skip_hold
    }


def ensure_process(after: processes.ProcessSpec, before: processes.ProcessSpec | None) -> None:
    """Wyjątek ustawiony przez człowieka zostaje, dopóki krok woła tę samą operację albo tego samego agenta."""
    allowed = _exceptions(before) if before is not None else {}
    for step_id, target in _exceptions(after).items():
        if allowed.get(step_id) != target:
            raise DomainError("builder.escalation", STEP.format(step=step_id), status_code=403)
