# SPDX-License-Identifier: LicenseRef-ABPM
"""Krok „Wynik z dowodem” (``Step.proof``): sprawdzenie wyniku ze źródłami i jedna automatyczna poprawka.

Sprawdzanie nigdy nie zatrzymuje procesu. Gdy poprawka się nie uda (limit tokenów, błąd, gorszy wynik), zostaje pierwszy
wynik z oznaczeniem niepotwierdzonych wartości. O tym, że poprawka już była, mówi ``state.proof_fix[krok]``, więc
restart serwera w jej trakcie nie daje drugiej.
"""

from __future__ import annotations

import copy
import logging
from typing import TYPE_CHECKING, Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from modules import proof
from modules.engine import protocol
from modules.engine.models import ProcessRun, StepRun
from modules.processes import Step
from modules.runtime import AgentRun

log = logging.getLogger("abpm.engine")
STATE = "proof_fix"
_MAX_PARENTS = 20


def note_of(verdict: dict[str, Any] | None) -> str:
    """Oznaczenie wyniku dla człowieka i następnych agentów. Pusty tekst: krok bez sprawdzania albo wszystko ma pokrycie."""
    if not verdict:
        return ""
    if verdict.get("failed"):
        return "Nie udało się sprawdzić tego wyniku ze źródłami."
    return proof.note(verdict.get("unproven") or [], verdict.get("unproven_count"))


def with_note(text: str, verdict: dict[str, Any] | None) -> str:
    mark = note_of(verdict)
    return f"{text}\n\n{mark}" if mark else text


def run_ids(rec: StepRun) -> list[str]:
    """Uruchomienia agenta, z których powstał wynik kroku: ostatnie, a przy przyjętej poprawce także pierwsze."""
    ids = [str(i) for i in (rec.proof or {}).get("runs") or []]
    if rec.agent_run_id and rec.agent_run_id not in ids:
        ids.append(rec.agent_run_id)
    return ids


class Proving:
    """Część silnika (``Engine``) odpowiedzialna za wynik z dowodem."""

    if TYPE_CHECKING:  # dostarcza ``Engine``
        sessionmaker: async_sessionmaker[AsyncSession]

        async def _descendants(self, s: AsyncSession, ids: list[str]) -> list[ProcessRun]: ...
        async def _call_agent(
            self,
            run_id: str,
            rec_id: str,
            agent_id: str,
            prompt: str,
            *,
            owner_id: str,
            session_id: str | None = None,
            workdir: str | None = None,
            resume: bool = False,
            sourced: bool = False,
            correcting: bool = False,
        ) -> tuple[AgentRun | None, str]: ...

    async def _judged(self, run_id: str, agent_run_id: str) -> proof.StepProof:
        async with self.sessionmaker() as s:
            agent_run = await s.get(AgentRun, agent_run_id)
            assert agent_run is not None
            # wyniki w poleceniu pochodzą też sprzed „Rozdziel” (przebieg nadrzędny) i z gałęzi po „Połącz”
            family = [run_id, *(c.id for c in await self._descendants(s, [run_id]))]
            row = await s.get(ProcessRun, run_id)
            while row is not None and row.parent_run_id and len(family) < _MAX_PARENTS:
                family.append(row.parent_run_id)
                row = await s.get(ProcessRun, row.parent_run_id)
            return proof.judge(await proof.check_run(s, agent_run, family))

    async def _prove(
        self,
        run_id: str,
        rec_id: str,
        step: Step,
        agent_id: str,
        done: AgentRun,
        *,
        owner_id: str,
        can_ask: bool,
        first_id: str | None,
    ) -> tuple[AgentRun, dict[str, Any] | None]:
        """Wynik, z którym idzie proces, i jego wyrok. ``first_id``: ``done`` to dokończona poprawka tego uruchomienia."""
        text = proof.strip_proof(done.result_text or "")
        if can_ask and first_id is None and protocol.split_marker(text, "PYTANIE")[1]:
            return done, None  # agent pyta człowieka, wynik dopiero powstanie
        try:
            return await self._prove_and_fix(
                run_id, rec_id, step, agent_id, done, owner_id=owner_id, first_id=first_id
            )
        except Exception:
            log.exception("Sprawdzenie wyniku kroku %s ze źródłami zawiodło", step.id)
            return done, {"failed": True}

    async def _prove_and_fix(
        self,
        run_id: str,
        rec_id: str,
        step: Step,
        agent_id: str,
        done: AgentRun,
        *,
        owner_id: str,
        first_id: str | None,
    ) -> tuple[AgentRun, dict[str, Any]]:
        first = done
        if first_id is not None and first_id != done.id:
            async with self.sessionmaker() as s:
                first = await s.get(AgentRun, first_id) or done
        was = await self._judged(run_id, first.id)
        again: AgentRun | None = done if first is not done else None
        error = ""
        if again is None:
            if not was.fixable or first_id is not None:
                fix = "failed" if first_id is not None else "none"
                return first, {**was.to_dict(), "fix": fix}
            prompt = proof.fix_prompt(
                [(u.text, u.reason) for u in was.fixable[: proof.MAX_FIX_ITEMS]]
            )
            if not await self._remember_fix(run_id, step.id, first.id, prompt):
                return first, {**was.to_dict(), "fix": "none"}  # przebieg właśnie przerwano
            again, error = await self._call_agent(
                run_id,
                rec_id,
                agent_id,
                prompt,
                owner_id=owner_id,
                session_id=first.session_id,
                workdir=first.workdir,
                resume=True,
                sourced=True,
                correcting=True,  # bez narzędzi zapisu
            )
        if again is not None and not error:
            now = await self._judged(run_id, again.id)
            if proof.better(first.result_text or "", again.result_text or "", was, now):
                runs = [first.id, again.id]
                return again, {**now.to_dict(), "fix": "done", "runs": runs}
        async with self.sessionmaker() as s:  # krok zostaje przy pierwszym uruchomieniu
            rec = await s.get(StepRun, rec_id)
            if rec is not None:
                rec.agent_run_id = first.id
                await s.commit()
        verdict = {**was.to_dict(), "fix": "failed" if error or again is None else "rejected"}
        if error:
            verdict["fix_error"] = error[:300]
        return first, verdict

    async def _remember_fix(self, run_id: str, step_id: str, first_id: str, prompt: str) -> bool:
        async with self.sessionmaker() as s:
            run = await s.get(ProcessRun, run_id)
            if run is None or run.status != "running":
                return False
            st = copy.deepcopy(run.state)
            st.setdefault(STATE, {})[step_id] = {"run": first_id, "prompt": prompt}
            run.state = st
            await s.commit()
        return True
