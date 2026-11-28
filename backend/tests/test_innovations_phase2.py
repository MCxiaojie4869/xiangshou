import base64
from datetime import date, timedelta
from pathlib import Path
import zlib

from fastapi.testclient import TestClient

from app.services.media_storage import LOCATION_UPLOADS_DIR, delete_location_image_file

TINY_JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00\xff\xd9"
TINY_JPEG_B64 = "data:image/jpeg;base64," + base64.b64encode(TINY_JPEG_BYTES).decode("ascii")
TINY_PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00\x00\x02\x00\x01\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
TINY_PNG_B64 = "data:image/png;base64," + base64.b64encode(TINY_PNG_BYTES).decode("ascii")


def _register(client: TestClient, username: str) -> dict[str, str]:
    phone = f"138{zlib.crc32(username.encode('utf-8')) % 100000000:08d}"
    res = client.post(
        "/api/auth/register",
        json={"username": username, "phone": phone, "password": "password123", "nickname": f"{username}管理员"},
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _url_to_path(image_url: str) -> Path:
    filename = image_url.split("/uploads/locations/", 1)[1]
    return LOCATION_UPLOADS_DIR / filename


def test_family_warning_days_preference_recalculates_batches_and_system_status(
    client: TestClient,
):
    headers = _register(client, "pref_tester")
    med_res = client.post(
        "/api/medicines",
        headers=headers,
        json={
            "name": "维C泡腾片",
            "category": "其他常备",
            "location": "客厅药箱",
            "target_group": "成人通用",
            "min_stock": 1,
            "initial_batch": {
                "qty": 2,
                "unit": "盒",
                "expire_date": (date.today() + timedelta(days=75)).isoformat(),
            },
        },
    )
    assert med_res.status_code == 201, med_res.text
    assert med_res.json()["status"] == "WARNING"

    status_res = client.get("/api/family/system-status", headers=headers)
    assert status_res.status_code == 200, status_res.text
    status_json = status_res.json()
    assert status_json["warning_days"] == 90
    assert status_json["urgent_days"] == 30
    assert status_json["family_medicine_count"] == 1
    assert status_json["app_version"] == "0.5.0"

    upd_res = client.put(
        "/api/family/preferences",
        headers=headers,
        json={"warning_days": 60},
    )
    assert upd_res.status_code == 200, upd_res.text
    assert upd_res.json()["warning_days"] == 60

    list_res = client.get("/api/medicines", headers=headers)
    assert list_res.status_code == 200
    assert list_res.json()[0]["status"] == "SAFE"

    restore_res = client.put(
        "/api/family/preferences",
        headers=headers,
        json={"warning_days": 90},
    )
    assert restore_res.status_code == 200
    list_again = client.get("/api/medicines", headers=headers)
    assert list_again.json()[0]["status"] == "WARNING"


def test_batch_expired_list_and_bulk_discard_atomicity(client: TestClient):
    headers_a = _register(client, "bulk_a")
    headers_b = _register(client, "bulk_b")
    today = date.today()

    def _create_med(headers: dict[str, str], name: str, delta_days: int) -> int:
        res = client.post(
            "/api/medicines",
            headers=headers,
            json={
                "name": name,
                "category": "感冒解热",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 1,
                "initial_batch": {
                    "qty": 2,
                    "unit": "盒",
                    "expire_date": (today + timedelta(days=delta_days)).isoformat(),
                },
            },
        )
        assert res.status_code == 201, res.text
        return res.json()["batches"][0]["id"]

    a_exp_1 = _create_med(headers_a, "过期药A1", -10)
    a_exp_2 = _create_med(headers_a, "过期药A2", -3)
    _create_med(headers_a, "安全药A3", 200)
    b_exp = _create_med(headers_b, "他家过期药B", -5)

    expired_res = client.get("/api/batches/expired", headers=headers_a)
    assert expired_res.status_code == 200, expired_res.text
    expired_items = expired_res.json()
    assert [it["batch_id"] for it in expired_items] == [a_exp_1, a_exp_2]

    bulk_res = client.post(
        "/api/batches/batch-discard",
        headers=headers_a,
        json={"batch_ids": [a_exp_1, a_exp_2, b_exp], "note": "年度大扫除清理"},
    )
    assert bulk_res.status_code == 200, bulk_res.text
    bulk_json = bulk_res.json()
    assert bulk_json["discarded_count"] == 2
    assert bulk_json["skipped_count"] == 1
    assert set(bulk_json["discarded_batch_ids"]) == {a_exp_1, a_exp_2}

    assert client.get("/api/batches/expired", headers=headers_a).json() == []
    logs_res = client.get("/api/logs?action_type=DISCARD", headers=headers_a)
    assert logs_res.status_code == 200
    assert logs_res.json()["total"] == 2

    # B's expired batch remains untouched
    b_expired = client.get("/api/batches/expired", headers=headers_b).json()
    assert [it["batch_id"] for it in b_expired] == [b_exp]


def test_location_photos_upsert_replace_cleanup_and_delete(client: TestClient):
    headers = _register(client, "loc_photo_user")
    created_urls: list[str] = []
    try:
        up1 = client.put(
            "/api/family/location-photos",
            headers=headers,
            json={
                "location_name": "客厅药箱",
                "image_base64": TINY_JPEG_B64,
                "note": "电视柜左侧第二层",
            },
        )
        assert up1.status_code == 200, up1.text
        first_url = up1.json()["image_url"]
        created_urls.append(first_url)
        assert first_url.startswith("/uploads/locations/")
        assert up1.json()["note"] == "电视柜左侧第二层"
        assert _url_to_path(first_url).exists()
        assert client.get(first_url).status_code == 200

        list_res = client.get("/api/family/location-photos", headers=headers)
        assert list_res.status_code == 200
        assert len(list_res.json()) == 1
        assert list_res.json()[0]["location_name"] == "客厅药箱"

        up2 = client.put(
            "/api/family/location-photos",
            headers=headers,
            json={"location_name": "客厅药箱", "image_base64": TINY_PNG_B64},
        )
        assert up2.status_code == 200, up2.text
        second_url = up2.json()["image_url"]
        created_urls.append(second_url)
        assert second_url != first_url
        assert second_url.endswith(".png")
        assert not _url_to_path(first_url).exists()
        assert _url_to_path(second_url).exists()

        del_res = client.delete(
            "/api/family/location-photos",
            headers=headers,
            params={"location_name": "客厅药箱"},
        )
        assert del_res.status_code == 200, del_res.text
        assert not _url_to_path(second_url).exists()
        assert client.get("/api/family/location-photos", headers=headers).json() == []
    finally:
        for url in created_urls:
            delete_location_image_file(url)
