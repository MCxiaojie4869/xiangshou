from datetime import date, timedelta


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_end_to_end_api_flow(client):
    today = date.today()

    # 1. Health check
    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"

    # 2. Register admin -> login -> /api/auth/me -> /api/family
    reg_admin = client.post(
        "/api/auth/register",
        json={
            "username": "alice",
            "phone": "13800010001",
            "password": "password123",
            "nickname": "Alice",
        },
    )
    assert reg_admin.status_code == 201
    admin_data = reg_admin.json()
    admin_token = admin_data["access_token"]
    invite_code = admin_data["user"]["family"]["invite_code"]
    assert admin_data["user"]["role"] == "admin"
    assert len(invite_code) == 6

    login_admin = client.post(
        "/api/auth/login",
        json={"username": "alice", "password": "password123"},
    )
    assert login_admin.status_code == 200

    me_res = client.get("/api/auth/me", headers=_auth_header(admin_token))
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "alice"

    fam_res = client.get("/api/family", headers=_auth_header(admin_token))
    assert fam_res.status_code == 200
    assert len(fam_res.json()["members"]) == 1

    # 3. Register member -> join admin's family via invite code; outsider remains isolated
    reg_member = client.post(
        "/api/auth/register",
        json={
            "username": "bob",
            "phone": "13800010002",
            "password": "password123",
            "nickname": "Bob",
        },
    )
    assert reg_member.status_code == 201
    member_token = reg_member.json()["access_token"]

    join_res = client.post(
        "/api/family/join",
        json={"invite_code": invite_code},
        headers=_auth_header(member_token),
    )
    assert join_res.status_code == 200
    assert len(join_res.json()["members"]) == 2
    assert any(m["username"] == "bob" and m["role"] == "member" for m in join_res.json()["members"])

    reg_outsider = client.post(
        "/api/auth/register",
        json={
            "username": "charlie",
            "phone": "13800010003",
            "password": "password123",
            "nickname": "Charlie",
        },
    )
    assert reg_outsider.status_code == 201
    outsider_token = reg_outsider.json()["access_token"]

    # 4. Create medicine with initial batch (unopened SAFE), then append an expired batch & another batch
    create_med = client.post(
        "/api/medicines",
        headers=_auth_header(admin_token),
        json={
            "name": "玻璃酸钠滴眼液",
            "barcode": "6901234560028",
            "approval_number": "国药准字H20150001",
            "category": "五官眼科",
            "location": "冰箱冷藏层",
            "target_group": "成人通用",
            "min_stock": 2,
            "initial_batch": {
                "qty": 2,
                "unit": "支",
                "expire_date": (today + timedelta(days=300)).isoformat(),
                "note": "新购滴眼液",
            },
        },
    )
    assert create_med.status_code == 201
    med_detail = create_med.json()
    med_id = med_detail["id"]
    first_batch_id = med_detail["batches"][0]["id"]
    assert med_detail["status"] == "SAFE"
    assert med_detail["available_qty"] == 2.0

    # Add second SAFE batch (earlier package expiry than first batch, used to verify FEFO + open conversion)
    add_batch_2 = client.post(
        f"/api/medicines/{med_id}/batches",
        headers=_auth_header(member_token),
        json={
            "qty": 2,
            "unit": "支",
            "expire_date": (today + timedelta(days=180)).isoformat(),
            "note": "成员补充批号",
        },
    )
    assert add_batch_2.status_code == 201
    second_batch_id = add_batch_2.json()["id"]

    # Add an already expired batch
    add_expired_batch = client.post(
        f"/api/medicines/{med_id}/batches",
        headers=_auth_header(admin_token),
        json={
            "qty": 1,
            "unit": "支",
            "expire_date": (today - timedelta(days=5)).isoformat(),
            "note": "旧批号已过期",
        },
    )
    assert add_expired_batch.status_code == 201
    expired_batch_id = add_expired_batch.json()["id"]
    assert add_expired_batch.json()["status"] == "EXPIRED"

    # Family member sees the medicine, outsider gets 404
    member_list = client.get(
        "/api/medicines",
        params={"keyword": "玻璃酸钠", "category": "五官眼科", "location": "冰箱冷藏层", "target_group": "成人通用"},
        headers=_auth_header(member_token),
    )
    assert member_list.status_code == 200
    assert len(member_list.json()) == 1
    assert member_list.json()[0]["status"] == "EXPIRED"

    outsider_detail = client.get(f"/api/medicines/{med_id}", headers=_auth_header(outsider_token))
    assert outsider_detail.status_code == 404

    # Detail batches sorted by effective_expire_date ASC
    detail_before_open = client.get(f"/api/medicines/{med_id}", headers=_auth_header(member_token))
    assert detail_before_open.status_code == 200
    assert [b["id"] for b in detail_before_open.json()["batches"]] == [
        expired_batch_id,
        second_batch_id,
        first_batch_id,
    ]

    # 5. Attempting to open an EXPIRED batch must fail with 400
    open_expired = client.post(
        f"/api/batches/{expired_batch_id}/open",
        headers=_auth_header(admin_token),
        json={"open_shelf_days": 28},
    )
    assert open_expired.status_code == 400

    # 6. Mark first_batch (+300d) as opened 20 days ago with 28-day shelf life -> effective +8d URGENT
    open_first = client.post(
        f"/api/batches/{first_batch_id}/open",
        headers=_auth_header(member_token),
        json={
            "opened_at": (today - timedelta(days=20)).isoformat(),
            "open_shelf_days": 28,
        },
    )
    assert open_first.status_code == 200
    opened_json = open_first.json()
    assert opened_json["status"] == "URGENT"
    assert opened_json["effective_expire_date"] == (today + timedelta(days=8)).isoformat()
    assert opened_json["remaining_days"] == 8

    # 7. FEFO take 3 units -> skips expired_batch, takes 2 from opened first_batch (+8d) then 1 from second_batch (+180d)
    take_res = client.post(
        f"/api/medicines/{med_id}/take",
        headers=_auth_header(member_token),
        json={"amount": 3, "note": "日常滴眼取用"},
    )
    assert take_res.status_code == 200
    take_json = take_res.json()
    assert take_json["total_deducted"] == 3.0
    assert take_json["remaining_available_qty"] == 1.0
    assert [d["batch_id"] for d in take_json["deductions"]] == [first_batch_id, second_batch_id]
    assert [d["deducted"] for d in take_json["deductions"]] == [2.0, 1.0]

    # 8. Discard expired batch -> qty == 0
    discard_res = client.post(
        f"/api/batches/{expired_batch_id}/discard",
        headers=_auth_header(admin_token),
        json={"note": "清理过期滴眼液"},
    )
    assert discard_res.status_code == 200
    assert discard_res.json()["qty"] == 0.0

    # 9. Verify dashboard, restock (available_qty=1 <= min_stock=2), and logs
    dashboard_res = client.get("/api/medicines/dashboard", headers=_auth_header(admin_token))
    assert dashboard_res.status_code == 200
    dash = dashboard_res.json()
    assert dash["total_medicines"] == 1
    assert dash["active_batches"] == 1
    assert dash["safe_count"] == 1
    assert dash["expired_count"] == 0
    assert dash["low_stock_count"] == 1
    assert dash["categories"] == ["五官眼科"]
    assert dash["locations"] == ["冰箱冷藏层"]

    restock_res = client.get("/api/medicines/restock", headers=_auth_header(member_token))
    assert restock_res.status_code == 200
    restock_items = restock_res.json()
    assert len(restock_items) == 1
    assert restock_items[0]["id"] == med_id
    assert restock_items[0]["available_qty"] == 1.0
    assert restock_items[0]["shortage"] == 1.0

    logs_res = client.get("/api/logs", headers=_auth_header(admin_token))
    assert logs_res.status_code == 200
    logs_data = logs_res.json()
    action_types = [item["action_type"] for item in logs_data["items"]]
    assert "IN" in action_types
    assert "OPEN" in action_types
    assert "OUT_FEFO" in action_types
    assert "DISCARD" in action_types

    # 10. Deleting medicine preserves usage_logs (batch_id becomes null)
    del_res = client.delete(f"/api/medicines/{med_id}", headers=_auth_header(admin_token))
    assert del_res.status_code == 200

    logs_after_del = client.get("/api/logs", headers=_auth_header(admin_token))
    assert logs_after_del.status_code == 200
    assert logs_after_del.json()["total"] == logs_data["total"]
