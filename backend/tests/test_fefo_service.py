from datetime import date, timedelta

from fastapi import HTTPException
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.batch import Batch
from app.models.family import Family
from app.models.medicine import Medicine
from app.models.usage_log import UsageLog
from app.models.user import User
from app.security import hash_password
from app.services.expiry_engine import (
    STATUS_EXPIRED,
    STATUS_SAFE,
    STATUS_URGENT,
    STATUS_WARNING,
)
from app.services.fefo_service import execute_fefo_take


def _create_med_fixture(db: Session) -> tuple[User, Medicine]:
    family = Family(name="测试家庭", invite_code="TST001")
    db.add(family)
    db.flush()

    user = User(
        username="tester",
        password_hash=hash_password("123456"),
        nickname="测试员",
        family_id=family.id,
        role="admin",
    )
    db.add(user)
    db.flush()

    med = Medicine(
        family_id=family.id,
        name="布洛芬缓释胶囊",
        category="感冒解热",
        location="客厅药箱",
        target_group="成人通用",
        min_stock=2,
    )
    db.add(med)
    db.flush()
    return user, med


def test_fefo_deducts_across_batches_and_skips_expired(db_session: Session):
    today = date(2026, 6, 1)
    user, med = _create_med_fixture(db_session)

    expired_batch = Batch(
        med_id=med.id,
        qty=5.0,
        unit="粒",
        expire_date=today - timedelta(days=3),
        status=STATUS_EXPIRED,
    )
    later_safe_batch = Batch(
        med_id=med.id,
        qty=10.0,
        unit="粒",
        expire_date=today + timedelta(days=200),
        status=STATUS_SAFE,
    )
    sooner_urgent_batch = Batch(
        med_id=med.id,
        qty=4.0,
        unit="粒",
        expire_date=today + timedelta(days=10),
        status=STATUS_URGENT,
    )
    middle_warning_batch = Batch(
        med_id=med.id,
        qty=6.0,
        unit="粒",
        expire_date=today + timedelta(days=45),
        status=STATUS_WARNING,
    )
    db_session.add_all([expired_batch, later_safe_batch, sooner_urgent_batch, middle_warning_batch])
    db_session.commit()

    result = execute_fefo_take(
        db=db_session,
        medicine=med,
        user=user,
        amount=7.0,
        note="头痛取药",
        today=today,
    )

    assert result["requested_amount"] == 7.0
    assert result["total_deducted"] == 7.0
    assert result["remaining_available_qty"] == 13.0
    assert [d["batch_id"] for d in result["deductions"]] == [
        sooner_urgent_batch.id,
        middle_warning_batch.id,
    ]
    assert [d["deducted"] for d in result["deductions"]] == [4.0, 3.0]

    db_session.refresh(expired_batch)
    db_session.refresh(sooner_urgent_batch)
    db_session.refresh(middle_warning_batch)
    db_session.refresh(later_safe_batch)

    assert expired_batch.qty == 5.0
    assert sooner_urgent_batch.qty == 0.0
    assert middle_warning_batch.qty == 3.0
    assert later_safe_batch.qty == 10.0

    logs = db_session.scalars(
        select(UsageLog).where(UsageLog.action_type == "OUT_FEFO").order_by(UsageLog.id.asc())
    ).all()
    assert len(logs) == 2
    assert logs[0].batch_id == sooner_urgent_batch.id
    assert logs[0].delta == -4.0
    assert logs[1].batch_id == middle_warning_batch.id
    assert logs[1].delta == -3.0


def test_fefo_prioritizes_opened_batch_with_earlier_effective_date(db_session: Session):
    today = date(2026, 6, 1)
    user, med = _create_med_fixture(db_session)

    # Unopened batch expires in 60 days
    unopened_batch = Batch(
        med_id=med.id,
        qty=2.0,
        unit="瓶",
        expire_date=today + timedelta(days=60),
        status=STATUS_WARNING,
    )
    # Package expires in 300 days, but opened 20 days ago with 28-day shelf life -> effective in 8 days
    opened_batch = Batch(
        med_id=med.id,
        qty=1.0,
        unit="瓶",
        expire_date=today + timedelta(days=300),
        opened_at=today - timedelta(days=20),
        open_shelf_days=28,
        status=STATUS_URGENT,
    )
    db_session.add_all([unopened_batch, opened_batch])
    db_session.commit()

    result = execute_fefo_take(db=db_session, medicine=med, user=user, amount=1.0, today=today)
    assert len(result["deductions"]) == 1
    assert result["deductions"][0]["batch_id"] == opened_batch.id
    assert result["deductions"][0]["effective_expire_date"] == today + timedelta(days=8)

    db_session.refresh(opened_batch)
    db_session.refresh(unopened_batch)
    assert opened_batch.qty == 0.0
    assert unopened_batch.qty == 2.0


def test_fefo_tie_breaker_uses_smaller_batch_id(db_session: Session):
    today = date(2026, 6, 1)
    user, med = _create_med_fixture(db_session)
    same_date = today + timedelta(days=40)

    first_batch = Batch(med_id=med.id, qty=2.0, unit="盒", expire_date=same_date, status=STATUS_WARNING)
    second_batch = Batch(med_id=med.id, qty=2.0, unit="盒", expire_date=same_date, status=STATUS_WARNING)
    db_session.add_all([first_batch, second_batch])
    db_session.commit()

    result = execute_fefo_take(db=db_session, medicine=med, user=user, amount=1.0, today=today)
    assert result["deductions"][0]["batch_id"] == first_batch.id

    db_session.refresh(first_batch)
    db_session.refresh(second_batch)
    assert first_batch.qty == 1.0
    assert second_batch.qty == 2.0


def test_fefo_insufficient_non_expired_stock_rolls_back(db_session: Session):
    today = date(2026, 6, 1)
    user, med = _create_med_fixture(db_session)

    expired_batch = Batch(
        med_id=med.id,
        qty=10.0,
        unit="粒",
        expire_date=today - timedelta(days=1),
        status=STATUS_EXPIRED,
    )
    valid_batch = Batch(
        med_id=med.id,
        qty=3.0,
        unit="粒",
        expire_date=today + timedelta(days=100),
        status=STATUS_SAFE,
    )
    db_session.add_all([expired_batch, valid_batch])
    db_session.commit()

    with pytest.raises(HTTPException) as exc_info:
        execute_fefo_take(db=db_session, medicine=med, user=user, amount=5.0, today=today)

    assert exc_info.value.status_code == 400
    assert "可用余量不足" in exc_info.value.detail

    db_session.refresh(expired_batch)
    db_session.refresh(valid_batch)
    assert expired_batch.qty == 10.0
    assert valid_batch.qty == 3.0
    assert db_session.scalars(select(UsageLog)).all() == []
