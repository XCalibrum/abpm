# SPDX-License-Identifier: LicenseRef-ABPM
"""API audytu: przegląd i eksport (uprawnienie ``audit.read``)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeparam import OptUtc
from app.deps import db_session, page_params
from modules.audit import service
from modules.audit.models import ActorType
from modules.identity import Permission, Principal
from modules.identity.deps import require

router = APIRouter(prefix="/audit", tags=["audit"])
EXPORT_LIMIT = 50_000


def _query(
    action: str | None = None,
    actor_id: str | None = None,
    actor_type: str | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    run_id: str | None = None,
    outcome: str | None = None,
    since: OptUtc = None,
    until: OptUtc = None,
) -> service.AuditQuery:
    return service.AuditQuery(
        action=action,
        actor_id=actor_id,
        actor_type=actor_type,
        target_type=target_type,
        target_id=target_id,
        run_id=run_id,
        outcome=outcome,
        since=since,
        until=until,
    )


@router.get("")
async def list_audit(
    q: service.AuditQuery = Depends(_query),
    limit: int = 50,
    offset: int = 0,
    _: Principal = Depends(require(Permission.AUDIT_READ)),
    s: AsyncSession = Depends(db_session),
) -> dict[str, Any]:
    limit, offset = page_params(limit, offset)
    rows, total = await service.query(s, q, limit=limit, offset=offset)
    return {"items": [service.to_dict(r) for r in rows], "total": total}


@router.get("/export")
async def export_audit(
    format: Literal["json", "csv"] = "json",
    q: service.AuditQuery = Depends(_query),
    p: Principal = Depends(require(Permission.AUDIT_READ)),
    s: AsyncSession = Depends(db_session),
) -> Response:
    rows, total = await service.query(s, q, limit=EXPORT_LIMIT)
    truncated = total > len(rows)
    service.record(
        s,
        action="audit.export",
        actor_type=ActorType.USER,
        actor_id=p.user_id,
        data={"format": format, "rows": len(rows), "total": total},
    )
    await s.commit()
    # ucięcie eksportu (limit wierszy) musi być widoczne dla pobierającego
    headers = {"X-Export-Truncated": "1" if truncated else "0"}
    if format == "csv":
        return Response(
            service.export_csv(rows),
            media_type="text/csv; charset=utf-8",
            headers={**headers, "Content-Disposition": 'attachment; filename="audit.csv"'},
        )
    return Response(
        service.export_json(rows),
        media_type="application/json",
        headers={**headers, "Content-Disposition": 'attachment; filename="audit.json"'},
    )
