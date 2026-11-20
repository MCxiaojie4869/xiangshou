from datetime import date, timedelta

import pytest

from app.services.expiry_engine import (
    STATUS_EXPIRED,
    STATUS_SAFE,
    STATUS_URGENT,
    STATUS_WARNING,
    compute_effective_expire_date,
    compute_expiry_info,
)


@pytest.mark.parametrize(
    ("remaining_days", "expected_status"),
    [
        (-5, STATUS_EXPIRED),
        (0, STATUS_EXPIRED),
        (1, STATUS_URGENT),
        (30, STATUS_URGENT),
        (31, STATUS_WARNING),
        (90, STATUS_WARNING),
        (91, STATUS_SAFE),
    ],
)
def test_unopened_status_boundaries(remaining_days: int, expected_status: str):
    today = date(2026, 6, 1)
    expire_date = today + timedelta(days=remaining_days)

    effective, actual_remaining, status = compute_expiry_info(
        expire_date=expire_date,
        today=today,
    )

    assert effective == expire_date
    assert actual_remaining == remaining_days
    assert status == expected_status


def test_opened_shelf_life_shortens_effective_date():
    today = date(2026, 6, 1)
    expire_date = today + timedelta(days=300)
    opened_at = today - timedelta(days=20)
    open_shelf_days = 28

    effective, remaining_days, status = compute_expiry_info(
        expire_date=expire_date,
        opened_at=opened_at,
        open_shelf_days=open_shelf_days,
        today=today,
    )

    assert effective == opened_at + timedelta(days=28)
    assert remaining_days == 8
    assert status == STATUS_URGENT


def test_opened_shelf_life_capped_by_package_expire_date():
    today = date(2026, 6, 1)
    expire_date = today + timedelta(days=10)
    opened_at = today
    open_shelf_days = 90

    effective, remaining_days, status = compute_expiry_info(
        expire_date=expire_date,
        opened_at=opened_at,
        open_shelf_days=open_shelf_days,
        today=today,
    )

    assert effective == expire_date
    assert remaining_days == 10
    assert status == STATUS_URGENT


def test_partial_open_fields_fall_back_to_package_expire_date():
    today = date(2026, 6, 1)
    expire_date = today + timedelta(days=45)

    assert compute_effective_expire_date(expire_date, opened_at=today, open_shelf_days=None) == expire_date
    assert compute_effective_expire_date(expire_date, opened_at=None, open_shelf_days=28) == expire_date

    effective, remaining_days, status = compute_expiry_info(
        expire_date=expire_date,
        opened_at=today,
        open_shelf_days=None,
        today=today,
    )
    assert effective == expire_date
    assert remaining_days == 45
    assert status == STATUS_WARNING
