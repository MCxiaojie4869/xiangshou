import base64
from pathlib import Path
import zlib

from fastapi.testclient import TestClient

from app.services.media_storage import MEDICINE_UPLOADS_DIR, delete_medicine_image_file

TINY_JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00`\x00`\x00\x00\xff\xd9"
TINY_JPEG_B64 = "data:image/jpeg;base64," + base64.b64encode(TINY_JPEG_BYTES).decode("ascii")
TINY_PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00\x00\x02\x00\x01\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
TINY_PNG_B64 = "data:image/png;base64," + base64.b64encode(TINY_PNG_BYTES).decode("ascii")


def _register_user(client: TestClient, username: str = "photo_tester") -> dict[str, str]:
    phone = f"138{zlib.crc32(username.encode('utf-8')) % 100000000:08d}"
    res = client.post(
        "/api/auth/register",
        json={"username": username, "phone": phone, "password": "password123", "nickname": "照片测试员"},
    )
    assert res.status_code == 201, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _url_to_path(image_url: str) -> Path:
    filename = image_url.split("/uploads/medicines/", 1)[1]
    return MEDICINE_UPLOADS_DIR / filename


def test_medicine_photo_upload_validation_and_static_serving(client: TestClient):
    headers = _register_user(client, "photo_upload_user")
    uploaded_urls: list[str] = []
    try:
        bad_svg = client.post(
            "/api/medicines/upload-photo",
            headers=headers,
            json={"image_base64": "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="},
        )
        assert bad_svg.status_code == 400

        bad_magic = client.post(
            "/api/medicines/upload-photo",
            headers=headers,
            json={"image_base64": "data:image/jpeg;base64," + base64.b64encode(b"not-an-image").decode()},
        )
        assert bad_magic.status_code == 400

        up_res = client.post(
            "/api/medicines/upload-photo",
            headers=headers,
            json={"image_base64": TINY_JPEG_B64},
        )
        assert up_res.status_code == 200, up_res.text
        image_url = up_res.json()["image_url"]
        uploaded_urls.append(image_url)
        assert image_url.startswith("/uploads/medicines/")
        assert _url_to_path(image_url).exists()

        static_res = client.get(image_url)
        assert static_res.status_code == 200
        assert static_res.content == TINY_JPEG_BYTES
    finally:
        for u in uploaded_urls:
            delete_medicine_image_file(u)


def test_medicine_photo_annotations_crud_plan_propagation_and_cleanup(client: TestClient):
    headers = _register_user(client, "photo_crud_user")
    created_urls: list[str] = []
    try:
        up_res = client.post(
            "/api/medicines/upload-photo",
            headers=headers,
            json={"image_base64": TINY_JPEG_B64},
        )
        assert up_res.status_code == 200
        first_url = up_res.json()["image_url"]
        created_urls.append(first_url)

        pins = [
            {"id": "pin-1", "x": 32.5, "y": 48.0, "label": "红笔画圈·饭后吃", "color": "red", "scale": 1.35},
            {"id": "pin-2", "x": 70.0, "y": 25.0, "label": "爸爸常用", "color": "blue"},
        ]
        create_res = client.post(
            "/api/medicines",
            headers=headers,
            json={
                "name": "999感冒灵颗粒",
                "category": "感冒解热",
                "location": "客厅药箱",
                "target_group": "成人通用",
                "min_stock": 1,
                "image_url": first_url,
                "photo_annotations": pins,
                "initial_batch": {
                    "qty": 2,
                    "unit": "盒",
                    "expire_date": "2028-08-31",
                },
            },
        )
        assert create_res.status_code == 201, create_res.text
        med = create_res.json()
        med_id = med["id"]
        assert med["image_url"] == first_url
        assert len(med["photo_annotations"]) == 2
        assert med["photo_annotations"][0]["label"] == "红笔画圈·饭后吃"
        assert med["photo_annotations"][0]["scale"] == 1.35
        assert med["photo_annotations"][1]["scale"] == 1.0

        # Verify list endpoint returns thumbnail + annotations
        list_res = client.get("/api/medicines", headers=headers)
        assert list_res.status_code == 200
        assert list_res.json()[0]["image_url"] == first_url
        assert len(list_res.json()[0]["photo_annotations"]) == 2

        # Verify plans endpoint carries medicine_image_url & medicine_photo_annotations
        plan_res = client.post(
            "/api/plans",
            headers=headers,
            json={"med_id": med_id, "dose_amount": 1, "time_slot": "08:00"},
        )
        assert plan_res.status_code == 201, plan_res.text
        plan_json = plan_res.json()
        assert plan_json["medicine_image_url"] == first_url
        assert len(plan_json["medicine_photo_annotations"]) == 2

        # Update pins only, preserving photo
        upd_pins = [{"id": "pin-3", "x": 50.0, "y": 50.0, "label": "一次1袋", "color": "teal", "scale": 0.85}]
        pin_res = client.put(
            f"/api/medicines/{med_id}/photo",
            headers=headers,
            json={"photo_annotations": upd_pins},
        )
        assert pin_res.status_code == 200
        assert pin_res.json()["image_url"] == first_url
        assert pin_res.json()["photo_annotations"][0]["color"] == "teal"
        assert pin_res.json()["photo_annotations"][0]["scale"] == 0.85

        # Replace photo directly via base64 -> old file deleted, new file saved
        replace_res = client.put(
            f"/api/medicines/{med_id}/photo",
            headers=headers,
            json={"image_base64": TINY_PNG_B64, "photo_annotations": upd_pins},
        )
        assert replace_res.status_code == 200, replace_res.text
        second_url = replace_res.json()["image_url"]
        created_urls.append(second_url)
        assert second_url != first_url
        assert second_url.endswith(".png")
        assert not _url_to_path(first_url).exists()
        assert _url_to_path(second_url).exists()

        # Delete medicine -> remaining photo file deleted
        del_res = client.delete(f"/api/medicines/{med_id}", headers=headers)
        assert del_res.status_code == 200
        assert not _url_to_path(second_url).exists()
    finally:
        for u in created_urls:
            delete_medicine_image_file(u)
