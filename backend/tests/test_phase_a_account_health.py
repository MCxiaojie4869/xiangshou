import base64
from datetime import date, timedelta
import zlib

from fastapi.testclient import TestClient

from app.services import captcha_service


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(
    client: TestClient,
    username: str,
    nickname: str | None = None,
    phone: str | None = None,
    email: str | None = None,
) -> dict:
    resolved_phone = phone or f"138{zlib.crc32(username.encode('utf-8')) % 100000000:08d}"
    payload = {
        "username": username,
        "phone": resolved_phone,
        "password": "password123",
        "nickname": nickname or username,
    }
    if email:
        payload["email"] = email
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def test_dual_token_refresh_and_server_logout_revocation(client: TestClient):
    reg = _register(client, "refresh_user", "双凭证用户")
    access1 = reg["access_token"]
    refresh1 = reg["refresh_token"]
    assert access1
    assert refresh1
    assert reg["expires_in"] > 0

    # Refresh token rotates pair and revokes old refresh token
    ref_res = client.post("/api/auth/refresh", json={"refresh_token": refresh1})
    assert ref_res.status_code == 200, ref_res.text
    ref_data = ref_res.json()
    access2 = ref_data["access_token"]
    refresh2 = ref_data["refresh_token"]
    assert refresh2 != refresh1

    # Reusing rotated refresh1 must fail with 401
    reuse_res = client.post("/api/auth/refresh", json={"refresh_token": refresh1})
    assert reuse_res.status_code == 401

    # Server-side logout invalidates BOTH current access token and refresh token
    out_res = client.post(
        "/api/auth/logout",
        headers=_auth(access2),
        json={"refresh_token": refresh2},
    )
    assert out_res.status_code == 200

    assert client.get("/api/auth/me", headers=_auth(access2)).status_code == 401
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh2}).status_code == 401


def test_login_lockout_and_reset_password_unlock(client: TestClient):
    _register(client, "lock_user", "锁号测试", phone="13811112222")

    # 4 bad attempts return 401, 5th bad attempt locks account with 429
    for idx in range(4):
        bad = client.post(
            "/api/auth/login",
            json={"username": "lock_user", "password": "wrong-password"},
        )
        assert bad.status_code == 401, f"attempt {idx+1}: {bad.text}"

    fifth = client.post(
        "/api/auth/login",
        json={"username": "lock_user", "password": "wrong-password"},
    )
    assert fifth.status_code == 429

    # Even with right password, locked user stays blocked until reset or expiry
    locked_right = client.post(
        "/api/auth/login",
        json={"username": "lock_user", "password": "password123"},
    )
    assert locked_right.status_code == 429

    # Reset password via verification code unlocks account immediately
    send_res = client.post(
        "/api/auth/send-code",
        json={"target": "lock_user", "purpose": "reset_password"},
    )
    assert send_res.status_code == 200, send_res.text
    dev_code = send_res.json()["dev_code"]
    assert dev_code and len(dev_code) == 6

    reset_res = client.post(
        "/api/auth/reset-password",
        json={
            "target": "lock_user",
            "code": dev_code,
            "new_password": "new_secure_password",
        },
    )
    assert reset_res.status_code == 200, reset_res.text

    ok_login = client.post(
        "/api/auth/login",
        headers={"X-Client-Type": "H5"},
        json={"username": "13811112222", "password": "new_secure_password"},
    )
    assert ok_login.status_code == 200, ok_login.text


def test_bind_contact_code_login_and_login_logs(client: TestClient):
    reg = _register(client, "contact_user", "绑定测试")
    token = reg["access_token"]
    assert reg["user"]["phone_bound"] is True
    assert reg["user"]["email_bound"] is False

    # Re-bind / update phone
    code_phone = client.post(
        "/api/auth/send-code",
        json={"target": "13922223333", "purpose": "bind_contact"},
    )
    assert code_phone.status_code == 200
    bind_phone = client.post(
        "/api/auth/bind-contact",
        headers=_auth(token),
        json={
            "contact_type": "phone",
            "target": "13922223333",
            "code": code_phone.json()["dev_code"],
        },
    )
    assert bind_phone.status_code == 200, bind_phone.text
    assert bind_phone.json()["phone_bound"] is True
    assert bind_phone.json()["phone_masked"] == "139****3333"

    # Bind email
    code_email = client.post(
        "/api/auth/send-code",
        json={"target": "ContactUser@Example.COM", "purpose": "bind_contact"},
    )
    assert code_email.status_code == 200
    bind_email = client.post(
        "/api/auth/bind-contact",
        headers=_auth(token),
        json={
            "contact_type": "email",
            "target": "ContactUser@Example.COM",
            "code": code_email.json()["dev_code"],
        },
    )
    assert bind_email.status_code == 200
    assert bind_email.json()["email_bound"] is True
    assert bind_email.json()["email_masked"] == "co***@example.com"

    # Passwordless login with code
    login_code_send = client.post(
        "/api/auth/send-code",
        json={"target": "13922223333", "purpose": "login"},
    )
    assert login_code_send.status_code == 200
    login_code_res = client.post(
        "/api/auth/login-code",
        headers={"X-Client-Type": "mp-weixin"},
        json={
            "target": "13922223333",
            "code": login_code_send.json()["dev_code"],
        },
    )
    assert login_code_res.status_code == 200, login_code_res.text

    logs_res = client.get(
        "/api/auth/login-logs",
        headers=_auth(login_code_res.json()["access_token"]),
    )
    assert logs_res.status_code == 200
    methods = [row["login_method"] for row in logs_res.json()]
    assert "register" in methods
    assert "code" in methods


def test_extended_profile_and_health_profiles_with_fefo_patient_log(client: TestClient):
    reg = _register(client, "health_owner", "陈妈妈")
    token = reg["access_token"]

    # Update extended personal profile -> syncs personal HealthProfile
    prof_res = client.patch(
        "/api/auth/me",
        headers=_auth(token),
        json={
            "nickname": "陈医生",
            "gender": "女",
            "birth_date": "1988-05-12",
            "relation_label": "妈妈",
            "bio": "关注家庭常备药管理",
        },
    )
    assert prof_res.status_code == 200, prof_res.text
    prof_data = prof_res.json()
    assert prof_data["gender"] == "女"
    assert prof_data["birth_date"] == "1988-05-12"
    assert prof_data["relation_label"] == "妈妈"
    assert prof_data["bio"] == "关注家庭常备药管理"

    hp_list = client.get("/api/health-profiles", headers=_auth(token))
    assert hp_list.status_code == 200
    assert len(hp_list.json()) == 1
    self_hp = hp_list.json()[0]
    assert self_hp["name"] == "陈医生"
    assert self_hp["relation"] == "妈妈"
    assert self_hp["is_managed"] is False

    # Registered user's personal profile cannot be deleted
    del_self = client.delete(f"/api/health-profiles/{self_hp['id']}", headers=_auth(token))
    assert del_self.status_code == 400

    # Create managed dependent profile (elder)
    create_dep = client.post(
        "/api/health-profiles",
        headers=_auth(token),
        json={
            "name": "外婆",
            "relation": "外婆（代管）",
            "gender": "女",
            "age_group": "老人慢病",
            "allergies": ["青霉素类", "青霉素类", "磺胺类"],
            "chronic_conditions": ["高血压"],
            "special_status": "慢病长期规律服药",
            "notes": "按时测血压",
        },
    )
    assert create_dep.status_code == 201, create_dep.text
    dep = create_dep.json()
    assert dep["is_managed"] is True
    assert dep["allergies"] == ["青霉素类", "磺胺类"]

    # Add medicine and FEFO take attributed to managed dependent profile
    med_res = client.post(
        "/api/medicines",
        headers=_auth(token),
        json={
            "name": "氨氯地平片",
            "category": "慢病常备",
            "location": "客厅药箱",
            "target_group": "老人慢病",
            "min_stock": 2,
            "initial_batch": {
                "qty": 14,
                "unit": "片",
                "expire_date": (date.today() + timedelta(days=180)).isoformat(),
            },
        },
    )
    assert med_res.status_code == 201
    med_id = med_res.json()["id"]

    take_res = client.post(
        f"/api/medicines/{med_id}/take",
        headers=_auth(token),
        json={"amount": 1, "patient_profile_id": dep["id"], "note": "晨起降压"},
    )
    assert take_res.status_code == 200, take_res.text
    assert take_res.json()["patient_name"] == "外婆"

    logs = client.get("/api/logs", headers=_auth(token)).json()["items"]
    out_logs = [item for item in logs if item["action_type"] == "OUT_FEFO"]
    assert len(out_logs) == 1
    assert out_logs[0]["patient_name"] == "外婆"

    # Update and delete managed dependent
    upd_dep = client.patch(
        f"/api/health-profiles/{dep['id']}",
        headers=_auth(token),
        json={"notes": "每日早晚监测"},
    )
    assert upd_dep.status_code == 200
    assert upd_dep.json()["notes"] == "每日早晚监测"

    del_dep = client.delete(f"/api/health-profiles/{dep['id']}", headers=_auth(token))
    assert del_dep.status_code == 200


def test_account_deactivation_promotes_member_and_revokes_tokens(client: TestClient):
    adm = _register(client, "deact_admin", "原户主")
    mem = _register(client, "deact_mem", "接任家人")
    code = adm["user"]["family"]["invite_code"]

    assert (
        client.post(
            "/api/family/join",
            headers=_auth(mem["access_token"]),
            json={"invite_code": code},
        ).status_code
        == 200
    )

    # Wrong password rejected
    bad_deact = client.post(
        "/api/auth/deactivate",
        headers=_auth(adm["access_token"]),
        json={"password": "wrong"},
    )
    assert bad_deact.status_code == 400

    ok_deact = client.post(
        "/api/auth/deactivate",
        headers=_auth(adm["access_token"]),
        json={"password": "password123"},
    )
    assert ok_deact.status_code == 200

    # Deactivated user tokens revoked and login blocked
    assert client.get("/api/auth/me", headers=_auth(adm["access_token"])).status_code == 401
    assert (
        client.post(
            "/api/auth/refresh",
            json={"refresh_token": adm["refresh_token"]},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"username": "deact_admin", "password": "password123"},
        ).status_code
        == 401
    )

    # Remaining member becomes admin and family only lists active member
    fam = client.get("/api/family", headers=_auth(mem["access_token"])).json()
    assert len(fam["members"]) == 1
    assert fam["members"][0]["username"] == "deact_mem"
    assert fam["members"][0]["role"] == "admin"


def test_graphic_captcha_generation_and_one_time_verification(client: TestClient):
    _register(client, "cap_user", "验证码测试", phone="13877778888")

    # Fetch captcha PNG
    cap_res = client.get("/api/auth/captcha")
    assert cap_res.status_code == 200, cap_res.text
    cap_data = cap_res.json()
    cid = cap_data["captcha_id"]
    img_url = cap_data["image_base64"]
    assert cid
    assert img_url.startswith("data:image/png;base64,")
    png_bytes = base64.b64decode(img_url.split(",", 1)[1])
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")

    # Wrong captcha rejected and consumed
    bad_login = client.post(
        "/api/auth/login",
        json={
            "username": "13877778888",
            "password": "password123",
            "captcha_id": cid,
            "captcha_code": "ZZZZ",
        },
    )
    assert bad_login.status_code == 400

    # Fresh captcha accepted (case-insensitive)
    cap_res2 = client.get("/api/auth/captcha").json()
    cid2 = cap_res2["captcha_id"]
    expected_code, _ = captcha_service._STORE[cid2]
    ok_login = client.post(
        "/api/auth/login",
        json={
            "username": "13877778888",
            "password": "password123",
            "captcha_id": cid2,
            "captcha_code": expected_code.lower(),
        },
    )
    assert ok_login.status_code == 200, ok_login.text

    # Reusing the same captcha_id fails
    reuse_login = client.post(
        "/api/auth/login",
        json={
            "username": "13877778888",
            "password": "password123",
            "captcha_id": cid2,
            "captcha_code": expected_code,
        },
    )
    assert reuse_login.status_code == 400

    # send-code with captcha
    cap_res3 = client.get("/api/auth/captcha").json()
    cid3 = cap_res3["captcha_id"]
    code3, _ = captcha_service._STORE[cid3]
    send_res = client.post(
        "/api/auth/send-code",
        json={
            "target": "13877778888",
            "purpose": "login",
            "captcha_id": cid3,
            "captcha_code": code3,
        },
    )
    assert send_res.status_code == 200, send_res.text


def test_phone_required_registration_and_phone_only_flow(client: TestClient):
    # Missing phone is rejected
    no_phone = client.post(
        "/api/auth/register",
        json={"password": "password123", "nickname": "无手机号"},
    )
    assert no_phone.status_code == 422

    # Register with phone + password only (no username supplied) using captcha
    cap = client.get("/api/auth/captcha").json()
    cid = cap["captcha_id"]
    code, _ = captcha_service._STORE[cid]
    reg_res = client.post(
        "/api/auth/register",
        json={
            "phone": "13966665555",
            "password": "password123",
            "nickname": "张妈妈",
            "captcha_id": cid,
            "captcha_code": code,
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    reg_data = reg_res.json()
    assert reg_data["user"]["username"] == "13966665555"
    assert reg_data["user"]["phone_bound"] is True
    assert reg_data["user"]["nickname"] == "张妈妈"

    # Duplicate phone rejected
    dup_res = client.post(
        "/api/auth/register",
        json={"phone": "13966665555", "password": "password123", "nickname": "张妈妈2"},
    )
    assert dup_res.status_code == 400

    # Login by phone succeeds
    login_res = client.post(
        "/api/auth/login",
        json={"username": "13966665555", "password": "password123"},
    )
    assert login_res.status_code == 200, login_res.text
