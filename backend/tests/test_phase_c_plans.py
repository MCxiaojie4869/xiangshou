from datetime import date, timedelta
import zlib

from fastapi.testclient import TestClient


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(client: TestClient, username: str) -> dict:
    phone = f"138{zlib.crc32(username.encode('utf-8')) % 100000000:08d}"
    res = client.post(
        "/api/auth/register",
        json={"username": username, "phone": phone, "password": "password123", "nickname": username},
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_medication_plan_lifecycle_and_fefo_checkin(client: TestClient):
    auth = _register(client, "plan_user_1")
    token = auth["access_token"]

    # Create health profile
    hp_res = client.post(
        "/api/health-profiles",
        headers=_auth(token),
        json={
            "name": "张爷爷",
            "relation": "爷爷",
            "age_group": "老人慢病",
            "allergies": ["磺胺类"],
            "is_managed": True,
        },
    )
    assert hp_res.status_code == 201, hp_res.text
    hp_id = hp_res.json()["id"]

    # Create medicine with far-expiry batch (5) and add near-expiry batch (1) -> FEFO takes near-expiry first
    med_res = client.post(
        "/api/medicines",
        headers=_auth(token),
        json={
            "name": "苯磺酸氨氯地平片",
            "category": "慢病常备",
            "location": "老人卧室药盒",
            "target_group": "老人慢病",
            "min_stock": 2,
            "initial_batch": {
                "qty": 5,
                "unit": "片",
                "expire_date": (date.today() + timedelta(days=180)).isoformat(),
            },
        },
    )
    assert med_res.status_code == 201, med_res.text
    med_id = med_res.json()["id"]

    near_batch_res = client.post(
        f"/api/medicines/{med_id}/batches",
        headers=_auth(token),
        json={
            "qty": 1,
            "unit": "片",
            "expire_date": (date.today() + timedelta(days=20)).isoformat(),
        },
    )
    assert near_batch_res.status_code == 201, near_batch_res.text
    near_batch_id = near_batch_res.json()["id"]

    # Create daily plan
    plan_res = client.post(
        "/api/plans",
        headers=_auth(token),
        json={
            "med_id": med_id,
            "patient_profile_id": hp_id,
            "title": "每日早餐后降压药",
            "dose_amount": 1,
            "dose_unit": "片",
            "time_slot": "08:00",
            "frequency": "每日一次",
            "note": "温水送服",
        },
    )
    assert plan_res.status_code == 201, plan_res.text
    plan_data = plan_res.json()
    plan_id = plan_data["id"]
    assert plan_data["patient_name"] == "张爷爷"
    assert plan_data["medicine_available_qty"] == 6.0
    assert plan_data["checked_in_today"] is False
    assert plan_data["streak_days"] == 0

    # List today plans
    today_res = client.get("/api/plans/today", headers=_auth(token))
    assert today_res.status_code == 200
    today_body = today_res.json()
    assert today_body["total_active"] == 1
    assert today_body["completed_count"] == 0
    assert today_body["pending_count"] == 1

    # Check in today -> deducts 1 from near-expiry batch via FEFO
    ck_res = client.post(
        f"/api/plans/{plan_id}/checkin",
        headers=_auth(token),
        json={"deduct_stock": True},
    )
    assert ck_res.status_code == 200, ck_res.text
    ck_body = ck_res.json()
    assert ck_body["deducted_amount"] == 1.0
    assert ck_body["remaining_available_qty"] == 5.0
    assert ck_body["deductions"][0]["batch_id"] == near_batch_id
    assert ck_body["plan"]["checked_in_today"] is True
    assert ck_body["plan"]["streak_days"] == 1

    # Verify UsageLog captured patient name & OUT_FEFO
    logs_res = client.get("/api/logs?action_type=OUT_FEFO", headers=_auth(token))
    assert logs_res.status_code == 200
    items = logs_res.json()["items"]
    assert len(items) == 1
    assert items[0]["patient_name"] == "张爷爷"
    assert items[0]["delta"] == -1.0

    # Duplicate check-in same day rejected cleanly without deducting more stock
    dup_res = client.post(
        f"/api/plans/{plan_id}/checkin",
        headers=_auth(token),
        json={"deduct_stock": True},
    )
    assert dup_res.status_code == 409
    med_detail = client.get(f"/api/medicines/{med_id}", headers=_auth(token)).json()
    assert med_detail["available_qty"] == 5.0

    # Pause plan -> hidden from active list, visible when include_inactive=true
    pause_res = client.patch(
        f"/api/plans/{plan_id}",
        headers=_auth(token),
        json={"is_active": False},
    )
    assert pause_res.status_code == 200
    assert pause_res.json()["is_active"] is False

    active_only = client.get("/api/plans/today", headers=_auth(token)).json()
    assert active_only["total_active"] == 0
    assert len(active_only["plans"]) == 0

    all_plans = client.get("/api/plans/today?include_inactive=true", headers=_auth(token)).json()
    assert len(all_plans["plans"]) == 1

    # Delete plan
    del_res = client.delete(f"/api/plans/{plan_id}", headers=_auth(token))
    assert del_res.status_code == 200
    assert client.get("/api/plans/today?include_inactive=true", headers=_auth(token)).json()["plans"] == []


def test_medication_plan_checkin_insufficient_stock_and_non_deduct_fallback(client: TestClient):
    auth = _register(client, "plan_user_2")
    token = auth["access_token"]

    med_res = client.post(
        "/api/medicines",
        headers=_auth(token),
        json={
            "name": "阿司匹林肠溶片",
            "category": "慢病常备",
            "location": "老人卧室药盒",
            "target_group": "老人慢病",
            "min_stock": 2,
            "initial_batch": {
                "qty": 0.5,
                "unit": "片",
                "expire_date": (date.today() + timedelta(days=120)).isoformat(),
            },
        },
    )
    assert med_res.status_code == 201
    med_id = med_res.json()["id"]

    plan_id = client.post(
        "/api/plans",
        headers=_auth(token),
        json={"med_id": med_id, "dose_amount": 2, "dose_unit": "片"},
    ).json()["id"]

    # Check-in requiring 2 when only 0.5 available -> 400 and remains unchecked
    fail_res = client.post(
        f"/api/plans/{plan_id}/checkin",
        headers=_auth(token),
        json={"deduct_stock": True},
    )
    assert fail_res.status_code == 400
    today_after_fail = client.get("/api/plans/today", headers=_auth(token)).json()
    assert today_after_fail["completed_count"] == 0
    assert today_after_fail["plans"][0]["checked_in_today"] is False

    # Fallback check-in without stock deduction succeeds cleanly
    ok_res = client.post(
        f"/api/plans/{plan_id}/checkin",
        headers=_auth(token),
        json={"deduct_stock": False, "note": "暂未扣减药箱库存"},
    )
    assert ok_res.status_code == 200, ok_res.text
    body = ok_res.json()
    assert body["deducted_amount"] == 0.0
    assert body["remaining_available_qty"] == 0.5
    assert body["plan"]["checked_in_today"] is True


def test_medication_plan_permissions_self_vs_managed_vs_other_member(client: TestClient):
    # Admin registers and sets up family + personal profile + managed elder profile
    admin_auth = _register(client, "perm_admin")
    admin_token = admin_auth["access_token"]
    fam_res = client.get("/api/family", headers=_auth(admin_token))
    assert fam_res.status_code == 200
    invite_code = fam_res.json()["invite_code"]

    # Member registers and joins Admin's family
    member_auth = _register(client, "perm_member")
    member_token = member_auth["access_token"]
    join_res = client.post(
        "/api/family/join",
        headers=_auth(member_token),
        json={"invite_code": invite_code},
    )
    assert join_res.status_code == 200

    # Ensure personal health profiles for both via GET /api/health-profiles + 1 managed elder profile
    admin_profiles = client.get("/api/health-profiles", headers=_auth(admin_token)).json()
    admin_hp = next(p for p in admin_profiles if p["user_id"] == admin_auth["user"]["id"])

    member_profiles = client.get("/api/health-profiles", headers=_auth(member_token)).json()
    member_hp = next(p for p in member_profiles if p["user_id"] == member_auth["user"]["id"])

    elder_hp = client.post(
        "/api/health-profiles",
        headers=_auth(admin_token),
        json={"name": "张爷爷", "relation": "爷爷", "age_group": "老人慢病"},
    ).json()
    assert admin_hp["is_managed"] is False
    assert member_hp["is_managed"] is False
    assert elder_hp["is_managed"] is True

    # Create a family medicine
    med_id = client.post(
        "/api/medicines",
        headers=_auth(admin_token),
        json={
            "name": "氯雷他定片",
            "category": "抗过敏",
            "location": "客厅药箱",
            "target_group": "成人通用",
            "min_stock": 1,
            "initial_batch": {
                "qty": 10,
                "unit": "片",
                "expire_date": (date.today() + timedelta(days=180)).isoformat(),
            },
        },
    ).json()["id"]

    # Member creates a personal plan for themselves
    member_plan = client.post(
        "/api/plans",
        headers=_auth(member_token),
        json={"med_id": med_id, "patient_profile_id": member_hp["id"], "title": "成员抗过敏药"},
    ).json()
    assert member_plan["ownership_type"] == "self"
    assert member_plan["can_checkin"] is True

    # Admin creates a personal plan and a managed elder plan
    admin_plan = client.post(
        "/api/plans",
        headers=_auth(admin_token),
        json={"med_id": med_id, "patient_profile_id": admin_hp["id"], "title": "管理员个人药"},
    ).json()
    elder_plan = client.post(
        "/api/plans",
        headers=_auth(admin_token),
        json={"med_id": med_id, "patient_profile_id": elder_hp["id"], "title": "爷爷降压药"},
    ).json()

    # Non-admin member cannot assign a plan to Admin's personal profile
    forbidden_create = client.post(
        "/api/plans",
        headers=_auth(member_token),
        json={"med_id": med_id, "patient_profile_id": admin_hp["id"], "title": "替管理员建"},
    )
    assert forbidden_create.status_code == 403

    # Non-admin member cannot delete Admin's personal plan
    forbidden_del = client.delete(
        f"/api/plans/{admin_plan['id']}",
        headers=_auth(member_token),
    )
    assert forbidden_del.status_code == 403

    # Admin views today's plans: cannot check in for Member's personal plan (403)
    admin_today = client.get("/api/plans/today", headers=_auth(admin_token)).json()
    assert admin_today["total_active"] == 3
    assert admin_today["actionable_total"] == 2
    by_id = {item["id"]: item for item in admin_today["plans"]}
    assert by_id[member_plan["id"]]["ownership_type"] == "other_member"
    assert by_id[member_plan["id"]]["can_checkin"] is False
    assert "本人打卡" in (by_id[member_plan["id"]]["checkin_hint"] or "")

    admin_cross_ck = client.post(
        f"/api/plans/{member_plan['id']}/checkin",
        headers=_auth(admin_token),
        json={"deduct_stock": True},
    )
    assert admin_cross_ck.status_code == 403

    # Member checks in for their own personal plan -> 200
    member_self_ck = client.post(
        f"/api/plans/{member_plan['id']}/checkin",
        headers=_auth(member_token),
        json={"deduct_stock": True},
    )
    assert member_self_ck.status_code == 200
    assert member_self_ck.json()["plan"]["checked_in_by_name"] == member_auth["user"]["nickname"]

    # Member CAN assist checking in for managed elder plan -> 200 & logs who assisted
    member_elder_ck = client.post(
        f"/api/plans/{elder_plan['id']}/checkin",
        headers=_auth(member_token),
        json={"deduct_stock": True},
    )
    assert member_elder_ck.status_code == 200
    assert member_elder_ck.json()["plan"]["ownership_type"] == "managed"
    assert member_elder_ck.json()["plan"]["checked_in_by_name"] == member_auth["user"]["nickname"]

    # Duplicate check-in by Admin on already assisted elder plan returns 409
    dup_elder_ck = client.post(
        f"/api/plans/{elder_plan['id']}/checkin",
        headers=_auth(admin_token),
        json={"deduct_stock": True},
    )
    assert dup_elder_ck.status_code == 409
