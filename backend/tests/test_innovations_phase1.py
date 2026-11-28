from datetime import date, timedelta
import zlib

from fastapi.testclient import TestClient


def _register(client: TestClient, username: str) -> dict[str, str]:
    phone = f"138{zlib.crc32(username.encode('utf-8')) % 100000000:08d}"
    res = client.post(
        "/api/auth/register",
        json={"username": username, "phone": phone, "password": "password123", "nickname": "测试管理员"},
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_emergency_card_aggregates_allergies_plans_and_7d_intakes_with_isolation(
    client: TestClient,
):
    headers_a = _register(client, "er_family_a")
    headers_b = _register(client, "er_family_b")

    elder_res = client.post(
        "/api/health-profiles",
        headers=headers_a,
        json={
            "name": "张爷爷",
            "relation": "爷爷（代管）",
            "gender": "男",
            "age_group": "老人慢病",
            "allergies": ["青霉素类", "磺胺类"],
            "chronic_conditions": ["高血压"],
            "special_status": "慢病长期规律服药",
            "notes": "随身带备用药",
        },
    )
    assert elder_res.status_code == 201, elder_res.text
    elder_id = elder_res.json()["id"]

    kid_res = client.post(
        "/api/health-profiles",
        headers=headers_a,
        json={
            "name": "乐乐",
            "relation": "孙子（代管）",
            "gender": "男",
            "age_group": "儿童专用",
            "allergies": [],
            "chronic_conditions": [],
        },
    )
    assert kid_res.status_code == 201, kid_res.text
    kid_id = kid_res.json()["id"]

    med_bp_res = client.post(
        "/api/medicines",
        headers=headers_a,
        json={
            "name": "氨氯地平片",
            "category": "慢病常备",
            "location": "客厅药箱",
            "target_group": "老人慢病",
            "min_stock": 5,
            "initial_batch": {
                "qty": 28,
                "unit": "片",
                "expire_date": (date.today() + timedelta(days=180)).isoformat(),
            },
        },
    )
    assert med_bp_res.status_code == 201, med_bp_res.text
    med_bp_id = med_bp_res.json()["id"]

    med_kid_res = client.post(
        "/api/medicines",
        headers=headers_a,
        json={
            "name": "小儿退热贴",
            "category": "感冒解热",
            "location": "儿童药抽屉",
            "target_group": "儿童专用",
            "min_stock": 2,
            "initial_batch": {
                "qty": 6,
                "unit": "贴",
                "expire_date": (date.today() + timedelta(days=180)).isoformat(),
            },
        },
    )
    assert med_kid_res.status_code == 201, med_kid_res.text
    med_kid_id = med_kid_res.json()["id"]

    plan_res = client.post(
        "/api/plans",
        headers=headers_a,
        json={
            "med_id": med_bp_id,
            "patient_profile_id": elder_id,
            "dose_amount": 1,
            "dose_unit": "片",
            "time_slot": "07:30",
            "frequency": "每日一次",
        },
    )
    assert plan_res.status_code == 201, plan_res.text

    take_elder = client.post(
        f"/api/medicines/{med_bp_id}/take",
        headers=headers_a,
        json={"amount": 1, "patient_profile_id": elder_id, "note": "清晨降压"},
    )
    assert take_elder.status_code == 200, take_elder.text

    take_kid = client.post(
        f"/api/medicines/{med_kid_id}/take",
        headers=headers_a,
        json={"amount": 1, "patient_profile_id": kid_id, "note": "物理降温"},
    )
    assert take_kid.status_code == 200, take_kid.text

    card_res = client.get(f"/api/health-profiles/{elder_id}/emergency-card", headers=headers_a)
    assert card_res.status_code == 200, card_res.text
    card = card_res.json()
    assert card["profile"]["name"] == "张爷爷"
    assert card["profile"]["allergies"] == ["青霉素类", "磺胺类"]
    assert card["profile"]["chronic_conditions"] == ["高血压"]
    assert len(card["active_plans"]) == 1
    assert card["active_plans"][0]["medicine_name"] == "氨氯地平片"
    assert len(card["recent_intakes_7d"]) == 1
    assert card["recent_intakes_7d"][0]["medicine_name"] == "氨氯地平片"
    assert "青霉素类、磺胺类" in card["copy_text"]
    assert "小儿退热贴" not in card["copy_text"]

    # Cross-family isolation
    other_res = client.get(f"/api/health-profiles/{elder_id}/emergency-card", headers=headers_b)
    assert other_res.status_code == 404


def test_cabinet_analytics_timeline_buckets_categories_and_adherence(client: TestClient):
    headers = _register(client, "analytics_owner")
    today = date.today()

    specs = [
        ("过期药膏", "外伤消毒", "急救盒", today - timedelta(days=5), None, None),
        ("急效眼药", "五官科", "冰箱冷藏", today + timedelta(days=12), today, 15),
        ("临期退烧", "感冒解热", "客厅药箱", today + timedelta(days=45), None, None),
        ("备用胃药", "消化肠胃", "客厅药箱", today + timedelta(days=75), None, None),
    ]
    med_ids: list[int] = []
    for name, cat, loc, exp, opened_at, shelf in specs:
        batch_payload = {
            "qty": 3,
            "unit": "盒",
            "expire_date": exp.isoformat(),
        }
        if opened_at is not None and shelf is not None:
            batch_payload["opened_at"] = opened_at.isoformat()
            batch_payload["open_shelf_days"] = shelf

        res = client.post(
            "/api/medicines",
            headers=headers,
            json={
                "name": name,
                "category": cat,
                "location": loc,
                "target_group": "成人通用",
                "min_stock": 1,
                "initial_batch": batch_payload,
            },
        )
        assert res.status_code == 201, res.text
        med_ids.append(res.json()["id"])

    # Create a daily plan and check in today
    plan_res = client.post(
        "/api/plans",
        headers=headers,
        json={"med_id": med_ids[2], "dose_amount": 1, "time_slot": "08:00"},
    )
    assert plan_res.status_code == 201, plan_res.text
    plan_id = plan_res.json()["id"]

    checkin_res = client.post(
        f"/api/plans/{plan_id}/checkin",
        headers=headers,
        json={"deduct_stock": False},
    )
    assert checkin_res.status_code == 200, checkin_res.text

    analytics_res = client.get("/api/medicines/analytics", headers=headers)
    assert analytics_res.status_code == 200, analytics_res.text
    data = analytics_res.json()

    assert data["total_medicines"] == 4
    assert data["active_batches"] == 4
    assert data["expired_count"] == 1
    assert data["urgent_count"] == 1
    assert data["warning_count"] == 2
    assert data["opened_batch_count"] == 1

    buckets = {b["key"]: b for b in data["timeline_buckets"]}
    assert buckets["expired"]["count"] == 1
    assert buckets["within_30d"]["count"] == 1
    assert buckets["days_31_60"]["count"] == 1
    assert buckets["days_61_90"]["count"] == 1
    assert buckets["within_30d"]["items"][0]["is_opened"] is True

    assert len(data["category_stats"]) == 4
    assert len(data["location_stats"]) == 3
    assert data["location_stats"][0]["location"] == "客厅药箱"
    assert data["location_stats"][0]["medicine_count"] == 2
    assert data["adherence_7d_completed"] >= 1
    assert data["adherence_7d_rate"] >= 1
