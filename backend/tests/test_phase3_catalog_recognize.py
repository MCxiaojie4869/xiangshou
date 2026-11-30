from datetime import date, timedelta
import zlib

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.models.batch import Batch
from app.models.medicine import Medicine
from app.scripts import seed_catalog as seed_catalog_module
import app.services.ai_recognize as ai_recognize_module
import app.services.catalog_matcher as catalog_matcher_module
from app.services.ai_recognize import validate_and_normalize_expire_date
from app.services.catalog_matcher import match_catalog_candidates
from app.services.expiry_engine import STATUS_EXPIRED, STATUS_SAFE


def _register_and_auth(client: TestClient, username: str = "phase3user") -> dict[str, str]:
    phone = f"138{zlib.crc32(username.encode('utf-8')) % 100000000:08d}"
    res = client.post(
        "/api/auth/register",
        json={"username": username, "phone": phone, "password": "password123", "nickname": "测试用户"},
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _seed_test_catalog(db_session: Session, monkeypatch) -> dict[str, int]:
    monkeypatch.setattr(seed_catalog_module, "init_db", lambda: None)
    return seed_catalog_module.seed_catalog_data(db=db_session, reset=True)


def test_seed_catalog_creates_150_unique_entries_and_is_idempotent(
    db_session: Session,
    monkeypatch,
):
    expected_count = len(seed_catalog_module.CATALOG_ITEMS)
    assert expected_count >= 1000

    first = _seed_test_catalog(db_session, monkeypatch)
    assert first["inserted"] == expected_count
    assert first["total"] == expected_count

    second = seed_catalog_module.seed_catalog_data(db=db_session, reset=False)
    assert second["inserted"] == 0
    assert second["skipped"] == expected_count
    assert second["total"] == expected_count

    eye_drop = match_catalog_candidates(db_session, barcode="6901234560028", top_k=1)
    assert len(eye_drop) == 1
    assert eye_drop[0]["name"] == "玻璃酸钠滴眼液"
    assert eye_drop[0]["default_open_shelf_days"] == 28


def test_catalog_matcher_exact_and_fuzzy_aliases(db_session: Session, monkeypatch):
    _seed_test_catalog(db_session, monkeypatch)

    by_barcode = match_catalog_candidates(db_session, barcode="6901234561015", top_k=3)
    assert by_barcode[0]["name"] == "感冒灵颗粒"
    assert by_barcode[0]["score"] == 100.0

    by_approval = match_catalog_candidates(db_session, approval_number="国药准字H10900089", top_k=3)
    assert by_approval[0]["name"] == "布洛芬缓释胶囊"
    assert by_approval[0]["score"] == 99.0

    for alias_query, expected in [
        ("芬必得", "布洛芬缓释胶囊"),
        ("999感冒灵", "感冒灵颗粒"),
        ("美林", "美林布洛芬混悬液"),
        ("海露", "玻璃酸钠滴眼液"),
    ]:
        matches = match_catalog_candidates(db_session, query_name=alias_query, top_k=3)
        assert len(matches) >= 1
        assert len(matches) <= 3
        assert matches[0]["name"] == expected


def test_barcode_lookup_4_tiers(client: TestClient, db_session: Session, monkeypatch):
    _seed_test_catalog(db_session, monkeypatch)
    headers = _register_and_auth(client, username="barcode_tester")

    # Create a family medicine with barcode 6901234560028
    create_res = client.post(
        "/api/medicines",
        headers=headers,
        json={
            "name": "玻璃酸钠滴眼液",
            "barcode": "6901234560028",
            "approval_number": "国药准字H20150001",
            "category": "五官眼科",
            "location": "冰箱冷藏层",
            "target_group": "成人通用",
            "min_stock": 1,
            "initial_batch": {
                "qty": 1,
                "unit": "支",
                "expire_date": (date.today() + timedelta(days=120)).isoformat(),
            },
        },
    )
    assert create_res.status_code == 201
    med_id = create_res.json()["id"]

    # Tier 1: FAMILY hit
    fam_res = client.get("/api/catalog/barcode/6901234560028", headers=headers)
    assert fam_res.status_code == 200
    fam_json = fam_res.json()
    assert fam_json["found"] is True
    assert fam_json["source"] == "FAMILY"
    assert fam_json["matched_medicine_id"] == med_id
    assert fam_json["location"] == "冰箱冷藏层"
    assert fam_json["default_open_shelf_days"] == 28

    # Tier 2: CATALOG hit
    cat_res = client.get("/api/catalog/barcode/6901234561015", headers=headers)
    assert cat_res.status_code == 200
    cat_json = cat_res.json()
    assert cat_json["found"] is True
    assert cat_json["source"] == "CATALOG"
    assert cat_json["name"] == "感冒灵颗粒"
    assert cat_json["matched_medicine_id"] is None

    # Tier 3: External API_CACHE hit -> cached to DrugCatalog
    class FakeResp:
        status_code = 200

        def json(self):
            return {
                "data": {
                    "goodsName": "外部缓存新药片",
                    "approval_number": "国药准字H99990001",
                    "category": "感冒解热",
                    "unit": "盒",
                }
            }

    monkeypatch.setattr(settings, "BARCODE_API_URL", "https://mock.barcode.local/{code}")
    monkeypatch.setattr(catalog_matcher_module.httpx, "get", lambda *a, **kw: FakeResp())

    api_res = client.get("/api/catalog/barcode/6909998887776", headers=headers)
    assert api_res.status_code == 200
    api_json = api_res.json()
    assert api_json["found"] is True
    assert api_json["source"] == "API_CACHE"
    assert api_json["name"] == "外部缓存新药片"

    # Second call hits local CATALOG cache without external call
    monkeypatch.setattr(settings, "BARCODE_API_URL", "")
    cached_res = client.get("/api/catalog/barcode/6909998887776", headers=headers)
    assert cached_res.status_code == 200
    assert cached_res.json()["source"] == "CATALOG"

    # Tier 4: NOT_FOUND
    miss_res = client.get("/api/catalog/barcode/6999999999999", headers=headers)
    assert miss_res.status_code == 200
    assert miss_res.json()["found"] is False
    assert miss_res.json()["source"] == "NOT_FOUND"


def test_recognize_box_mock_presets_and_upload(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    _seed_test_catalog(db_session, monkeypatch)
    headers = _register_and_auth(client, username="ai_mock_user")
    monkeypatch.setattr(settings, "AI_RECOGNIZE_MODE", "mock")

    # 1. eye_drop sample
    res_eye = client.post(
        "/api/recognize/box",
        headers=headers,
        json={"image_base64": "data:image/jpeg;base64,/9j/4AAQSkZJRg==", "mock_sample": "eye_drop"},
    )
    assert res_eye.status_code == 200
    eye_json = res_eye.json()
    assert eye_json["mode"] == "mock"
    assert eye_json["fields"]["name"]["value"] == "玻璃酸钠滴眼液"
    assert eye_json["fields"]["name"]["verified_by_catalog"] is True
    assert eye_json["fields"]["open_shelf_days"]["value"] == 28
    assert eye_json["fields"]["expire_date"]["value"] is not None
    assert eye_json["fields"]["expire_date"]["confidence"] == "medium"

    # 2. blur_expiry sample (alias + anti-hallucination missing date)
    res_blur = client.post(
        "/api/recognize/box",
        headers=headers,
        json={"image_base64": "data:image/jpeg;base64,/9j/4AAQSkZJRg==", "mock_sample": "blur_expiry"},
    )
    assert res_blur.status_code == 200
    blur_json = res_blur.json()
    assert blur_json["fields"]["name"]["value"] == "布洛芬缓释胶囊"
    assert blur_json["fields"]["name"]["verified_by_catalog"] is True
    assert blur_json["fields"]["expire_date"]["value"] is None
    assert blur_json["fields"]["expire_date"]["confidence"] == "low"
    assert len(blur_json["warnings"]) >= 1

    # 3. multipart upload endpoint
    upload_res = client.post(
        "/api/recognize/box/upload",
        headers=headers,
        data={"mock_sample": "new_otc"},
        files={"file": ("999.jpg", b"\xff\xd8\xff\xe0dummy-jpeg", "image/jpeg")},
    )
    assert upload_res.status_code == 200
    assert upload_res.json()["fields"]["name"]["value"] == "感冒灵颗粒"


def test_anti_hallucination_date_validation_and_mocked_single_pipeline(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    _seed_test_catalog(db_session, monkeypatch)
    headers = _register_and_auth(client, username="ai_pipeline_user")

    # Direct validator checks
    norm, conf, _ = validate_and_normalize_expire_date("2027.5.1")
    assert norm == "2027-05-01"
    assert conf == "medium"

    bad_norm, bad_conf, _ = validate_and_normalize_expire_date("2027-05")
    assert bad_norm is None
    assert bad_conf == "low"

    inv_norm, inv_conf, _ = validate_and_normalize_expire_date("2027-02-30")
    assert inv_norm is None
    assert inv_conf == "low"

    hal_norm, hal_conf, hal_warn = validate_and_normalize_expire_date(
        "2029-01-01",
        raw_ocr_text="布洛芬 有效期至 2027-08-15",
        require_ocr_evidence=True,
    )
    assert hal_norm is None
    assert hal_conf == "low"
    assert "防幻觉" in (hal_warn or "")

    # Single mode without API key returns 400
    monkeypatch.setattr(settings, "AI_RECOGNIZE_MODE", "single")
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", "")
    missing_key_res = client.post(
        "/api/recognize/box",
        headers=headers,
        json={"image_base64": "data:image/jpeg;base64,/9j/4AAQSkZJRg=="},
    )
    assert missing_key_res.status_code == 400

    # Pipeline mode with mocked Qwen OCR & DeepSeek returning hallucinated year 2031
    monkeypatch.setattr(settings, "AI_RECOGNIZE_MODE", "pipeline")
    monkeypatch.setattr(settings, "QWEN_API_KEY", "test-qwen-key")
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", "test-ds-key")

    async def fake_qwen_ocr(_url: str) -> str:
        return "开瑞坦 氯雷他定片\n国药准字H20040129\n有效期至：模糊不清"

    async def fake_deepseek_json(_msgs: list[dict]) -> dict:
        return {
            "name": "氯雷他定片",
            "barcode": "6901234560158",
            "approval_number": "国药准字H20040129",
            "category": "抗过敏",
            "target_group": "成人通用",
            "unit": "片",
            "expire_date": "2031-06-01",  # Hallucinated year not in OCR text
        }

    monkeypatch.setattr(ai_recognize_module, "_call_qwen_ocr", fake_qwen_ocr)
    monkeypatch.setattr(ai_recognize_module, "_call_deepseek_json", fake_deepseek_json)

    pipe_res = client.post(
        "/api/recognize/box",
        headers=headers,
        json={"image_base64": "data:image/jpeg;base64,/9j/4AAQSkZJRg=="},
    )
    assert pipe_res.status_code == 200
    pipe_json = pipe_res.json()
    assert pipe_json["mode"] == "pipeline"
    assert pipe_json["fields"]["name"]["value"] == "氯雷他定片"
    assert pipe_json["fields"]["name"]["verified_by_catalog"] is True
    assert pipe_json["fields"]["expire_date"]["value"] is None
    assert pipe_json["fields"]["expire_date"]["confidence"] == "low"
    assert any("防幻觉" in w for w in pipe_json["warnings"])


def test_recognize_box_multi_image_pipeline_merge(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    _seed_test_catalog(db_session, monkeypatch)
    headers = _register_and_auth(client, username="ai_multi_user")

    monkeypatch.setattr(settings, "AI_RECOGNIZE_MODE", "pipeline")
    monkeypatch.setattr(settings, "QWEN_API_KEY", "test-qwen-key")
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", "test-ds-key")

    ocr_calls: list[str] = []

    async def fake_qwen_ocr(url: str) -> str:
        ocr_calls.append(url)
        if "front" in url:
            return "芬必得\n布洛芬缓释胶囊\n0.3g×20粒"
        return "有效期至：2027-08-15\n国药准字H10900089\n6901234560011"

    async def fake_deepseek_json(_msgs: list[dict]) -> dict:
        return {
            "name": "布洛芬缓释胶囊",
            "barcode": "6901234560011",
            "approval_number": "国药准字H10900089",
            "category": "感冒解热",
            "target_group": "成人通用",
            "unit": "粒",
            "expire_date": "2027-08-15",
        }

    monkeypatch.setattr(ai_recognize_module, "_call_qwen_ocr", fake_qwen_ocr)
    monkeypatch.setattr(ai_recognize_module, "_call_deepseek_json", fake_deepseek_json)

    res = client.post(
        "/api/recognize/box",
        headers=headers,
        json={
            "images_base64": [
                "data:image/jpeg;base64,front_img_001",
                "data:image/jpeg;base64,side_img_002",
            ]
        },
    )
    assert res.status_code == 200, res.text
    assert len(ocr_calls) == 2
    body = res.json()
    assert body["mode"] == "pipeline"
    assert "【照片1】" in body["raw_ocr_text"] and "【照片2】" in body["raw_ocr_text"]
    assert body["fields"]["name"]["value"] == "布洛芬缓释胶囊"
    assert body["fields"]["name"]["verified_by_catalog"] is True
    assert body["fields"]["barcode"]["value"] == "6901234560011"
    assert body["fields"]["expire_date"]["value"] == "2027-08-15"
    assert body["fields"]["expire_date"]["confidence"] == "medium"

    # Reject >3 images
    too_many = client.post(
        "/api/recognize/box",
        headers=headers,
        json={
            "images_base64": [
                "data:image/jpeg;base64,img_000001",
                "data:image/jpeg;base64,img_000002",
                "data:image/jpeg;base64,img_000003",
                "data:image/jpeg;base64,img_000004",
            ]
        },
    )
    assert too_many.status_code == 422


def test_recognize_box_pipeline_rejects_svg_and_handles_upstream_error(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    _seed_test_catalog(db_session, monkeypatch)
    headers = _register_and_auth(client, username="ai_err_guard")

    monkeypatch.setattr(settings, "AI_RECOGNIZE_MODE", "pipeline")
    monkeypatch.setattr(settings, "QWEN_API_KEY", "test-qwen-key")
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", "test-ds-key")

    svg_res = client.post(
        "/api/recognize/box",
        headers=headers,
        json={"images_base64": ["data:image/svg+xml;charset=utf-8,<svg></svg>"]},
    )
    assert svg_res.status_code == 400
    assert "SVG" in svg_res.json()["detail"]

    class _FailingCompletions:
        async def create(self, **_kwargs):
            raise RuntimeError("upstream bad request")

    class _FailingChat:
        completions = _FailingCompletions()

    class _FailingOpenAI:
        def __init__(self, **_kwargs):
            self.chat = _FailingChat()

    monkeypatch.setattr(ai_recognize_module, "AsyncOpenAI", _FailingOpenAI)
    err_res = client.post(
        "/api/recognize/box",
        headers=headers,
        json={"images_base64": ["data:image/jpeg;base64,/9j/4AAQSkZJRg=="]},
    )
    assert err_res.status_code == 502
    assert "视觉 OCR" in err_res.json()["detail"]


def test_scheduler_manual_refresh_updates_stale_batch(client: TestClient, db_session: Session):
    headers = _register_and_auth(client, username="sched_tester")

    me = client.get("/api/auth/me", headers=headers).json()
    med = Medicine(
        family_id=me["family_id"],
        name="陈旧效期测试药",
        category="感冒解热",
        location="客厅药箱",
        target_group="成人通用",
        min_stock=1,
    )
    db_session.add(med)
    db_session.flush()

    stale_batch = Batch(
        med_id=med.id,
        qty=2.0,
        unit="盒",
        expire_date=date.today() - timedelta(days=2),
        status=STATUS_SAFE,  # Intentionally stale
    )
    db_session.add(stale_batch)
    db_session.commit()

    status_res = client.get("/api/batches/scheduler-status", headers=headers)
    assert status_res.status_code == 200
    assert status_res.json()["schedule"] == "每日 00:05"

    refresh_res = client.post("/api/batches/refresh-status", headers=headers)
    assert refresh_res.status_code == 200
    refresh_json = refresh_res.json()
    assert refresh_json["scanned_batches"] >= 1
    assert refresh_json["updated_batches"] >= 1
    assert refresh_json["status_summary"]["EXPIRED"] >= 1

    db_session.expire_all()
    refreshed_batch = db_session.get(Batch, stale_batch.id)
    assert refreshed_batch is not None
    assert refreshed_batch.status == STATUS_EXPIRED


def test_barcode_scan_image_extracts_69_code_and_dedups(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    _seed_test_catalog(db_session, monkeypatch)
    headers = _register_and_auth(client, username="barcode_photo_ok")

    monkeypatch.setattr(settings, "AI_RECOGNIZE_MODE", "pipeline")
    monkeypatch.setattr(settings, "QWEN_API_KEY", "test-key")

    async def _fake_ocr(_image_url: str, custom_instruction: str | None = None) -> str:
        _ = custom_instruction
        return "6 901234 561015"

    monkeypatch.setattr(ai_recognize_module, "_call_qwen_ocr", _fake_ocr)

    res = client.post(
        "/api/catalog/barcode/scan-image",
        headers=headers,
        json={"image_base64": "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEASABIAAD/"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["found"] is True
    assert body["barcode"] == "6901234561015"
    assert body["source"] == "CATALOG"


def test_barcode_scan_image_returns_422_when_not_detected(
    client: TestClient,
    monkeypatch,
):
    headers = _register_and_auth(client, username="barcode_photo_missing")

    monkeypatch.setattr(settings, "AI_RECOGNIZE_MODE", "pipeline")
    monkeypatch.setattr(settings, "QWEN_API_KEY", "test-key")

    async def _fake_ocr_none(_image_url: str, custom_instruction: str | None = None) -> str:
        _ = custom_instruction
        return "NONE"

    monkeypatch.setattr(ai_recognize_module, "_call_qwen_ocr", _fake_ocr_none)

    res = client.post(
        "/api/catalog/barcode/scan-image",
        headers=headers,
        json={"image_base64": "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEASABIAAD/"},
    )
    assert res.status_code == 422
