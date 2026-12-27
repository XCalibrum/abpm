// SPDX-License-Identifier: LicenseRef-ABPM
/** Zlecenia dla sub-agentów w rozmowie i ich podczat. */
export const DELEGATION_PL: Record<string, string> = {
  "delegation.sent": "Zlecił robotę agentowi {name}",
  "delegation.tool": "Zlecenie dla sub-agenta",
  "delegation.list": "Zlecenia dla sub-agentów",
  "delegation.open": "Pokaż przebieg",
  "delegation.open_named": "Pokaż przebieg: {name}",
  "delegation.title": "Zlecenie dla {name}",
  "delegation.task": "Polecenie",
  "delegation.task_from": "Polecenie od agenta {name}",
  "delegation.result": "Wynik",
  "delegation.not_here": "To zlecenie nie należy do tej rozmowy.",
  "delegation.status.queued": "W kolejce",
  "delegation.status.running": "Trwa",
  "delegation.status.succeeded": "Zakończone",
  "delegation.status.failed": "Nieudane",
  "delegation.status.cancelled": "Przerwane",
  "delegation.status.timeout": "Przekroczony czas",
};

export const DELEGATION_EN: Record<string, string> = {
  "delegation.sent": "Delegated the work to {name}",
  "delegation.tool": "Delegation to a sub-agent",
  "delegation.list": "Delegations to sub-agents",
  "delegation.open": "Show the run",
  "delegation.open_named": "Show the run: {name}",
  "delegation.title": "Delegation to {name}",
  "delegation.task": "Task",
  "delegation.task_from": "Task from agent {name}",
  "delegation.result": "Result",
  "delegation.not_here": "This delegation does not belong to this conversation.",
  "delegation.status.queued": "Queued",
  "delegation.status.running": "Running",
  "delegation.status.succeeded": "Done",
  "delegation.status.failed": "Failed",
  "delegation.status.cancelled": "Stopped",
  "delegation.status.timeout": "Timed out",
};
