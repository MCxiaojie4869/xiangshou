from datetime import date, timedelta
import zlib

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.scripts.seed_catalog import seed_catalog_data
from app.services.ai_recognize import _extract_ocr_hints
from app.services.catalog_matcher import match_catalog_candidates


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


def _create_med(
    client: TestClient,
    token: str,
    *,
    name: str,
    category: str = "感冒解热",
    target_group: str = "成人通用",
    days: int = 180,
) -> int:
    res = client.post(
        "/api/medicines",
        headers=_auth(token),
        json={
            "name": name,
            "category": category,
            "location": "客厅药箱",
            "target_group": target_group,
            "min_stock": 1,
            "initial_batch": {
                "qty": 5,
                "unit": "盒",
                "expire_date": (date.today() + timedelta(days=days)).isoformat(),
            },
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_catalog_matcher_brand_and_vitamin_guard():
    with SessionLocal() as db:
        seed_catalog_data(db=db, reset=True)

        # Spaced barcode & dosage-line extraction
        ocr_text = "星鲨\n维生素E软胶囊\n100毫克X60粒\n6 905863 100949"
        barcode, _, hint_name = _extract_ocr_hints(ocr_text)
        assert barcode == "6905863100949"
        assert hint_name == "维生素E软胶囊"

        # Vitamin E must NOT high-confidence mismatch Vitamin D3 (score >= 75)
        vit_candidates = match_catalog_candidates(db, query_name="维生素E软胶囊", top_k=3)
        if vit_candidates:
            assert not (
                vit_candidates[0]["name"] == "维生素D3滴剂"
                and vit_candidates[0]["score"] >= 75.0
            )

        # Short 2-char brand word must NOT score >= 75 against 星鲨维D
        brand_candidates = match_catalog_candidates(db, query_name="星鲨", top_k=3)
        if brand_candidates:
            assert brand_candidates[0]["score"] < 75.0

        # Real standard drugs still match strongly
        ibu = match_catalog_candidates(db, query_name="布洛芬缓释胶囊", top_k=3)
        assert ibu and ibu[0]["name"] == "布洛芬缓释胶囊" and ibu[0]["score"] >= 95.0


def test_ai_chat_grounded_in_cabinet_and_strips_hallucinations(
    client: TestClient,
    monkeypatch,
):
    reg = _register(client, "ai_chat_user")
    token = reg["access_token"]

    med_id = _create_med(client, token, name="布洛芬缓释胶囊", category="感冒解热")
    hp_res = client.post(
        "/api/health-profiles",
        headers=_auth(token),
        json={
            "name": "小宝",
            "relation": "儿子",
            "age_group": "儿童专用",
            "allergies": ["青霉素类"],
            "chronic_conditions": [],
        },
    )
    assert hp_res.status_code == 201
    hp_id = hp_res.json()["id"]

    # 1. Mock mode symptom match
    monkeypatch.setattr("app.services.ai_assistant.settings.AI_RECOGNIZE_MODE", "mock")
    chat_mock = client.post(
        "/api/ai/chat",
        headers=_auth(token),
        json={"question": "发烧头疼家里有什么药能用？", "patient_profile_id": hp_id},
    )
    assert chat_mock.status_code == 200, chat_mock.text
    mock_body = chat_mock.json()
    assert mock_body["mode"] == "mock"
    assert "免责声明" in mock_body["disclaimer"]
    assert any(m["id"] == med_id for m in mock_body["referenced_medicines"])
    assert any("儿童" in alert for alert in mock_body["safety_alerts"])

    # 2. Monkeypatched live DeepSeek mode must strip non-existent / unowned medicine IDs
    async def fake_deepseek(_messages):
        return {
            "answer": "家里有布洛芬缓释胶囊，位于客厅药箱。",
            "recommended_medicine_ids": [med_id, 999999],
            "safety_alerts": ["儿童请先核对儿科剂量"],
            "need_doctor": False,
        }

    monkeypatch.setattr("app.services.ai_assistant.settings.AI_RECOGNIZE_MODE", "pipeline")
    monkeypatch.setattr("app.services.ai_assistant.settings.DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setattr("app.services.ai_assistant._call_deepseek_json", fake_deepseek)

    chat_live = client.post(
        "/api/ai/chat",
        headers=_auth(token),
        json={"question": "发烧怎么办"},
    )
    assert chat_live.status_code == 200, chat_live.text
    live_body = chat_live.json()
    assert live_body["mode"] == "deepseek"
    assert [m["id"] for m in live_body["referenced_medicines"]] == [med_id]
    assert "免责声明" in live_body["disclaimer"]


def test_ai_safety_check_overlap_allergy_and_safe_cases(
    client: TestClient,
    monkeypatch,
):
    monkeypatch.setattr("app.services.ai_assistant.settings.AI_RECOGNIZE_MODE", "mock")
    reg = _register(client, "ai_safety_user")
    token = reg["access_token"]

    m_999 = _create_med(client, token, name="999感冒灵颗粒", category="感冒解热")
    m_tn = _create_med(client, token, name="泰诺酚麻美敏片", category="感冒解热")
    m_amox = _create_med(client, token, name="阿莫西林胶囊", category="抗生素")
    m_safe = _create_med(client, token, name="蒙脱石散", category="肠胃消化")

    hp_res = client.post(
        "/api/health-profiles",
        headers=_auth(token),
        json={
            "name": "过敏成员",
            "relation": "家人",
            "age_group": "儿童专用",
            "allergies": ["青霉素类"],
            "chronic_conditions": [],
        },
    )
    hp_id = hp_res.json()["id"]

    # Duplicate acetaminophen overlap -> danger
    overlap = client.post(
        "/api/ai/safety-check",
        headers=_auth(token),
        json={"medicine_ids": [m_999, m_tn]},
    )
    assert overlap.status_code == 200
    assert overlap.json()["risk_level"] == "danger"
    assert any("对乙酰氨基酚" in f["title"] for f in overlap.json()["findings"])

    # Penicillin allergy conflict -> danger
    allergy = client.post(
        "/api/ai/safety-check",
        headers=_auth(token),
        json={"medicine_ids": [m_amox], "patient_profile_id": hp_id},
    )
    assert allergy.status_code == 200
    assert allergy.json()["risk_level"] == "danger"
    assert any("过敏" in f["title"] for f in allergy.json()["findings"])

    # Safe single med without patient conflict -> safe
    safe_res = client.post(
        "/api/ai/safety-check",
        headers=_auth(token),
        json={"medicine_ids": [m_safe]},
    )
    assert safe_res.status_code == 200
    assert safe_res.json()["risk_level"] == "safe"


def test_ai_read_leaflet_saves_to_medicine_and_cabinet_report(
    client: TestClient,
    monkeypatch,
):
    monkeypatch.setattr("app.services.ai_assistant.settings.AI_RECOGNIZE_MODE", "mock")
    reg = _register(client, "ai_leaflet_user")
    token = reg["access_token"]

    med_id = _create_med(client, token, name="布洛芬缓释胶囊", category="感冒解热")

    read_res = client.post(
        "/api/ai/read-leaflet",
        headers=_auth(token),
        json={
            "medicine_id": med_id,
            "save_to_medicine": True,
            "mock_sample": "布洛芬",
        },
    )
    assert read_res.status_code == 200, read_res.text
    body = read_res.json()
    assert body["saved_to_medicine"] is True
    assert "疼痛" in body["summary"]["indications"]
    assert "免责声明" in body["disclaimer"]

    detail_res = client.get(f"/api/medicines/{med_id}", headers=_auth(token))
    assert detail_res.status_code == 200
    assert detail_res.json()["leaflet_summary"] is not None
    assert "疼痛" in detail_res.json()["leaflet_summary"]["indications"]

    report_res = client.post("/api/ai/cabinet-report", headers=_auth(token))
    assert report_res.status_code == 200
    rep = report_res.json()
    assert rep["health_score"] == 100
    assert len(rep["highlights"]) >= 1
    assert "免责声明" in rep["disclaimer"]
