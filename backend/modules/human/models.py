# SPDX-License-Identifier: LicenseRef-ABPM
"""Zadanie dla człowieka w trakcie procesu: pytanie agenta, akceptacja wyniku albo zadanie manualne."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import JSON, Boolean, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core import world
from app.core.db import Base, UTCDateTime, utcnow
from modules.identity import Foldered, Owned, new_id

#: ``ack``: zadanie do odhaczenia (tytuł, treść i przycisk „Zrobione”), np. powiadomienie dla grupy osób
#: ``checkpoint``: poprawki z punktu kontrolnego procesu (przyjąć, iść dalej bez zmian albo odrzucić proces)
KINDS = (
    "question",
    "approval",
    "manual",
    "review",
    "repair",
    "repair_process",
    "ack",
    "checkpoint",
)
#: zadania asystenta napraw: wznowienie z danymi (uprawnienie do uruchamiania) i zmiana procesu (do edycji)
REPAIR_KINDS = ("repair", "repair_process")


class HumanTask(Owned, Base):
    __tablename__ = "human_tasks"
    __table_args__ = (Index("ix_human_tasks_status", "status", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    #: przebieg procesu (A15) i krok — znaczniki wołającego, bez zależności modułów
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    step_id: Mapped[str] = mapped_column(String(40), nullable=False)
    #: question — agent dopytuje; approval — człowiek akceptuje albo odrzuca wynik; manual — formularz
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    #: pytanie / wynik do akceptacji / polecenie zadania manualnego (Markdown)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    #: ``forms.Form`` (tylko zadanie manualne)
    form: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: formularz podglądu: wartości wypełnione z procesu i klucze pól, które wymagają decyzji człowieka
    prefill: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    undecided: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    #: akceptacja po wyczerpaniu poprawek: człowiek przyjmuje wynik albo zatrzymuje proces
    final: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    #: podgląd: czy człowiek może odrzucić (False = jeden przycisk „Dalej”)
    allow_reject: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=sa.true(), nullable=False
    )
    #: zadanie manualne z asystentem: ``{"agent_id", "name", "color", "context"}`` (agent toru, w którym stoi krok)
    assistant: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, server_default="{}", nullable=False
    )
    #: komu przydzielono zadanie: ``{"user_ids": […], "group_ids": […], "only": bool}``; poza nimi zadanie widzą osoby
    #: z dostępem do procesu (chyba że ``only``)
    assignees: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, server_default="{}", nullable=False
    )
    #: aplikacje (ośmiornica na pulpicie) pokazują nowe zadanie jako powiadomienie systemowe
    notify: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=sa.false(), nullable=False
    )
    #: szkic odpowiedzi przed wysłaniem (``modules/human/draft.py``)
    draft: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, server_default="{}", nullable=False
    )
    #: open | done | cancelled
    status: Mapped[str] = mapped_column(String(12), default="open", nullable=False)
    #: ``{"decision": "approve"|"reject", "text": …, "values": {…}}``
    response: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: zadanie z przebiegu próbnego (moduł ``twin``): widać je i rozstrzyga się tylko w tym świecie
    world_id: Mapped[str | None] = mapped_column(String(36), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=world.now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    #: przyjęcie zadania (``claims``): kto je ma, od kiedy i kiedy ostatnio pulsował
    claimed_by: Mapped[str | None] = mapped_column(String(36))
    claimed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    claim_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class TaskResult(Owned, Foldered, Base):
    """Wynik kroku „Podgląd i akceptacja”: migawka formularza z wartościami, do przejrzenia w „Wynikach zadań”."""

    __tablename__ = "task_results"
    folder_scope = "results"
    __table_args__ = (
        Index("ix_task_results_owner", "owner_id", "created_at"),
        Index("ix_task_results_subject", "subject_value"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    step_id: Mapped[str] = mapped_column(String(40), nullable=False)
    process_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    #: folder procesu, do którego człowiek przeniósł wynik (None = folder procesu, z którego pochodzi);
    #: ``folder_id`` (własny folder) ma pierwszeństwo. ``process_name`` zawsze mówi, skąd wynik pochodzi
    shelf: Mapped[str | None] = mapped_column(String(120))
    #: ``forms.Form`` z chwili wykonania (wynik nie zmienia się razem z edytorem procesu)
    form: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: wartości pól po decyzji człowieka (klucz pola → wartość, tabela → lista wierszy)
    values: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    #: skąd pochodzi każde pole: ``[{key, label, source, step_id, step_title, part}]`` (panel „Skąd te dane”)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    #: powiązanie z biznesem: rekord obiektu (``subject_object`` to nazwa obiektu), np. Zamówienie o numerze …
    subject_object_id: Mapped[str | None] = mapped_column(String(36))
    subject_object: Mapped[str | None] = mapped_column(String(120))
    subject_key: Mapped[str | None] = mapped_column(String(40))
    subject_value: Mapped[str | None] = mapped_column(String(200))
    #: status wyniku do filtrowania (np. „Zaakceptowane”, „Odrzucone kredytowo”)
    status: Mapped[str] = mapped_column(String(60), default="", server_default="", nullable=False)
    #: małe litery: numer zamówienia, numer firmy, CreditRequestNo itd. do wyszukiwania
    search_text: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    #: opis od AI: tytuł rozpoznawczy, krótki opis i najważniejsze informacje (``[{label, value}]``), do listy wyników
    headline: Mapped[str] = mapped_column(
        String(200), default="", server_default="", nullable=False
    )
    summary: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    highlights: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, server_default="[]", nullable=False
    )
    #: nazwa i opis nadane przez człowieka, żeby wiedzieć co jest co (mają pierwszeństwo przed opisem od AI)
    custom_name: Mapped[str] = mapped_column(
        String(200), default="", server_default="", nullable=False
    )
    custom_note: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class ResultShelf(Base):
    """Własna nazwa folderu wyników jednego procesu (tylko dla tej osoby, proces zostaje bez zmian)."""

    __tablename__ = "result_shelves"

    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    process_name: Mapped[str] = mapped_column(String(120), primary_key=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
