from datetime import date, timedelta
import zlib

from fastapi.testclient import TestClient


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _demo_phone(key: str) -> str:
    return f"138{zlib.crc32(key.encode('utf-8')) % 100000000:08d}"


def _register(client: TestClient, username: str, nickname: str | None = None) -> dict:
    res = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "phone": _demo_phone(username),
            "password": "password123",
            "nickname": nickname or username,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_update_profile_and_change_password(client: TestClient):
    data = _register(client, "user_profile", "原昵称")
    token = data["access_token"]

    # Reject whitespace-only nickname
    bad_nick = client.patch("/api/auth/me", headers=_auth(token), json={"nickname": "   "})
    assert bad_nick.status_code == 422

    # Valid nickname update
    ok_nick = client.patch("/api/auth/me", headers=_auth(token), json={"nickname": "张医生妈妈"})
    assert ok_nick.status_code == 200
    assert ok_nick.json()["nickname"] == "张医生妈妈"

    # Change password validations
    wrong_old = client.post(
        "/api/auth/change-password",
        headers=_auth(token),
        json={"old_password": "wrong", "new_password": "newpass123"},
    )
    assert wrong_old.status_code == 400

    same_pw = client.post(
        "/api/auth/change-password",
        headers=_auth(token),
        json={"old_password": "password123", "new_password": "password123"},
    )
    assert same_pw.status_code == 400

    ok_pw = client.post(
        "/api/auth/change-password",
        headers=_auth(token),
        json={"old_password": "password123", "new_password": "newpass456"},
    )
    assert ok_pw.status_code == 200

    old_login = client.post(
        "/api/auth/login",
        json={"username": "user_profile", "password": "password123"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/auth/login",
        json={"username": "user_profile", "password": "newpass456"},
    )
    assert new_login.status_code == 200


def test_member_leave_family_and_admin_auto_promotion(client: TestClient):
    owner = _register(client, "fam_owner", "户主")
    member = _register(client, "fam_member", "家人")
    third = _register(client, "fam_third", "第三人")

    owner_token = owner["access_token"]
    member_token = member["access_token"]
    third_token = third["access_token"]
    owner_code = owner["user"]["family"]["invite_code"]

    # Owner adds a medicine to their family
    med_res = client.post(
        "/api/medicines",
        headers=_auth(owner_token),
        json={
            "name": "测试常备药",
            "category": "感冒解热",
            "location": "客厅药箱",
            "target_group": "成人通用",
            "min_stock": 1,
            "initial_batch": {
                "qty": 2,
                "unit": "盒",
                "expire_date": (date.today() + timedelta(days=120)).isoformat(),
            },
        },
    )
    assert med_res.status_code == 201

    # Member joins owner's family and sees the medicine
    join_res = client.post(
        "/api/family/join",
        headers=_auth(member_token),
        json={"invite_code": owner_code},
    )
    assert join_res.status_code == 200
    assert len(join_res.json()["members"]) == 2
    assert len(client.get("/api/medicines", headers=_auth(member_token)).json()) == 1

    # Member leaves owner's family -> gets a fresh personal family as admin and 0 old medicines
    leave_res = client.post(
        "/api/family/leave",
        headers=_auth(member_token),
        json={"new_family_name": "小李独立药箱"},
    )
    assert leave_res.status_code == 200
    left_fam = leave_res.json()
    assert left_fam["name"] == "小李独立药箱"
    assert left_fam["invite_code"] != owner_code
    assert len(left_fam["members"]) == 1
    assert left_fam["members"][0]["role"] == "admin"
    assert len(client.get("/api/medicines", headers=_auth(member_token)).json()) == 0

    # Leaving again when alone must fail with 400
    leave_alone = client.post("/api/family/leave", headers=_auth(member_token))
    assert leave_alone.status_code == 400

    # Re-join owner's family so owner has 2 members, then owner switches to third's family
    assert (
        client.post(
            "/api/family/join",
            headers=_auth(member_token),
            json={"invite_code": owner_code},
        ).status_code
        == 200
    )
    third_code = third["user"]["family"]["invite_code"]
    switch_res = client.post(
        "/api/family/join",
        headers=_auth(owner_token),
        json={"invite_code": third_code},
    )
    assert switch_res.status_code == 200

    # Remaining member must be auto-promoted to admin in the original family
    remaining_fam = client.get("/api/family", headers=_auth(member_token)).json()
    assert len(remaining_fam["members"]) == 1
    assert remaining_fam["members"][0]["username"] == "fam_member"
    assert remaining_fam["members"][0]["role"] == "admin"


def test_reset_invite_code_transfer_admin_and_remove_member(client: TestClient):
    admin_data = _register(client, "adm_user", "大管家")
    mem_data = _register(client, "mem_user", "小助手")
    extra_data = _register(client, "extra_user", "路人甲")

    admin_token = admin_data["access_token"]
    mem_token = mem_data["access_token"]
    extra_token = extra_data["access_token"]
    old_code = admin_data["user"]["family"]["invite_code"]
    mem_id = mem_data["user"]["id"]

    assert (
        client.post(
            "/api/family/join",
            headers=_auth(mem_token),
            json={"invite_code": old_code},
        ).status_code
        == 200
    )

    # Non-admin cannot reset code, transfer admin, or remove member
    assert client.post("/api/family/reset-invite-code", headers=_auth(mem_token)).status_code == 403
    assert (
        client.post(
            "/api/family/transfer-admin",
            headers=_auth(mem_token),
            json={"target_user_id": admin_data["user"]["id"]},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/family/members/{admin_data['user']['id']}",
            headers=_auth(mem_token),
        ).status_code
        == 403
    )

    # Admin resets invite code -> old code invalid (404), new code works
    reset_res = client.post("/api/family/reset-invite-code", headers=_auth(admin_token))
    assert reset_res.status_code == 200
    new_code = reset_res.json()["invite_code"]
    assert new_code != old_code

    assert (
        client.post(
            "/api/family/join",
            headers=_auth(extra_token),
            json={"invite_code": old_code},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/family/join",
            headers=_auth(extra_token),
            json={"invite_code": new_code},
        ).status_code
        == 200
    )

    # Admin transfers admin role to mem_user
    transfer_res = client.post(
        "/api/family/transfer-admin",
        headers=_auth(admin_token),
        json={"target_user_id": mem_id},
    )
    assert transfer_res.status_code == 200
    roles = {m["username"]: m["role"] for m in transfer_res.json()["members"]}
    assert roles["mem_user"] == "admin"
    assert roles["adm_user"] == "member"

    # New admin (mem_user) removes extra_user -> extra_user gets personal family
    remove_res = client.delete(
        f"/api/family/members/{extra_data['user']['id']}",
        headers=_auth(mem_token),
    )
    assert remove_res.status_code == 200
    assert len(remove_res.json()["members"]) == 2

    extra_me = client.get("/api/auth/me", headers=_auth(extra_token)).json()
    assert extra_me["role"] == "admin"
    assert extra_me["family"]["invite_code"] != new_code
    assert client.get("/api/medicines", headers=_auth(extra_token)).status_code == 200


def test_update_profile_avatar_lifecycle(client: TestClient):
    data = _register(client, "avatar_user", "头像测试")
    token = data["access_token"]
    assert data["user"]["avatar_url"] is None

    # 1. Set preset avatar without needing to resend nickname
    preset_url = "/static/avatars/avatar-teal.png"
    res_preset = client.patch(
        "/api/auth/me",
        headers=_auth(token),
        json={"avatar_url": preset_url},
    )
    assert res_preset.status_code == 200
    assert res_preset.json()["avatar_url"] == preset_url
    assert res_preset.json()["nickname"] == "头像测试"

    # Verify reflected in /api/auth/me and /api/family members
    me_res = client.get("/api/auth/me", headers=_auth(token))
    assert me_res.status_code == 200
    assert me_res.json()["avatar_url"] == preset_url

    fam_res = client.get("/api/family", headers=_auth(token))
    assert fam_res.status_code == 200
    assert fam_res.json()["members"][0]["avatar_url"] == preset_url

    # 2. Update with compressed JPEG base64 data URI and nickname together
    jpeg_data_uri = "data:image/jpeg;base64,/9j/4AAQSkZJRg=="
    res_data = client.patch(
        "/api/auth/me",
        headers=_auth(token),
        json={"nickname": "李护师", "avatar_url": jpeg_data_uri},
    )
    assert res_data.status_code == 200
    assert res_data.json()["nickname"] == "李护师"
    assert res_data.json()["avatar_url"] == jpeg_data_uri

    # 3. Reject invalid / unsafe avatar URLs and null nickname
    for bad_avatar in [
        "javascript:alert(1)",
        "data:image/svg+xml;base64,PHN2Zz4=",
        "/static/avatars/../secret.png",
        "data:image/jpeg;base64," + ("A" * 300010),
    ]:
        bad_res = client.patch(
            "/api/auth/me",
            headers=_auth(token),
            json={"avatar_url": bad_avatar},
        )
        assert bad_res.status_code == 422

    null_nick = client.patch("/api/auth/me", headers=_auth(token), json={"nickname": None})
    assert null_nick.status_code == 422

    # 4. Clear avatar via empty string and via null
    clear_empty = client.patch("/api/auth/me", headers=_auth(token), json={"avatar_url": ""})
    assert clear_empty.status_code == 200
    assert clear_empty.json()["avatar_url"] is None

    # Set again then clear via null
    client.patch("/api/auth/me", headers=_auth(token), json={"avatar_url": preset_url})
    clear_null = client.patch("/api/auth/me", headers=_auth(token), json={"avatar_url": None})
    assert clear_null.status_code == 200
    assert clear_null.json()["avatar_url"] is None


def test_http_method_override_for_mini_program_patch(client: TestClient):
    data = _register(client, "wx_patch_user", "微信成员")
    token = data["access_token"]

    # WeChat Mini Program wx.request sends POST + X-HTTP-Method-Override: PATCH
    me_res = client.post(
        "/api/auth/me",
        headers={**_auth(token), "X-HTTP-Method-Override": "PATCH"},
        json={
            "nickname": "小程序管理员",
            "avatar_url": "/static/avatars/avatar-teal.png",
        },
    )
    assert me_res.status_code == 200
    assert me_res.json()["nickname"] == "小程序管理员"
    assert me_res.json()["avatar_url"] == "/static/avatars/avatar-teal.png"

    fam_res = client.post(
        "/api/family",
        headers={**_auth(token), "X-HTTP-Method-Override": "PATCH"},
        json={"name": "微信测试家庭药箱"},
    )
    assert fam_res.status_code == 200
    assert fam_res.json()["name"] == "微信测试家庭药箱"

    # Unsupported override methods must be ignored (remain POST -> 405 Method Not Allowed)
    bad_override = client.post(
        "/api/auth/me",
        headers={**_auth(token), "X-HTTP-Method-Override": "TRACE"},
        json={"nickname": "不应该成功"},
    )
    assert bad_override.status_code == 405
