from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.batch import Batch
from app.models.usage_log import UsageLog
from app.models.user import User
from app.schemas.usage_log import UsageLogListResponse, UsageLogOut
from app.security import get_current_user

router = APIRouter(prefix="/api/logs", tags=["Logs"])


@router.get("", response_model=UsageLogListResponse)
def list_usage_logs(
    action_type: str | None = Query(default=None),
    med_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UsageLogListResponse:
    """Query family inventory logs ordered newest-first with optional filters."""
    stmt = select(UsageLog).where(UsageLog.family_id == current_user.family_id)

    if action_type and action_type.strip():
        stmt = stmt.where(UsageLog.action_type == action_type.strip().upper())

    if med_id is not None:
        stmt = stmt.join(UsageLog.batch).where(Batch.med_id == med_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    logs = db.scalars(
        stmt.options(
            joinedload(UsageLog.user),
            joinedload(UsageLog.batch).joinedload(Batch.medicine),
        )
        .order_by(UsageLog.created_at.desc(), UsageLog.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    items: list[UsageLogOut] = []
    for log in logs:
        batch = log.batch
        medicine = batch.medicine if batch is not None else None
        items.append(
            UsageLogOut(
                id=log.id,
                family_id=log.family_id,
                batch_id=log.batch_id,
                med_id=batch.med_id if batch is not None else None,
                medicine_name=medicine.name if medicine is not None else None,
                unit=batch.unit if batch is not None else None,
                user_id=log.user_id,
                user_nickname=log.user.nickname if log.user is not None else "未知用户",
                patient_name=log.patient_name,
                action_type=log.action_type,
                delta=log.delta,
                note=log.note,
                created_at=log.created_at,
            )
        )

    return UsageLogListResponse(total=total, items=items)
