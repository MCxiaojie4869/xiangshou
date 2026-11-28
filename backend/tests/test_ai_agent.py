from datetime import date, timedelta
from types import SimpleNamespace
import zlib

from fastapi.testclient import TestClient

from app.schemas.recognize import (
    RecognizeBoxResponse,
    RecognizeFieldOut,
    RecognizeFieldsOut,
)
from app.scripts.seed_catalog import seed_catalog_data
from app.services.media_storage import delete_medicine_image_file


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(client: TestClient, username: str) -> dict:
    phone = f"139{zlib.crc32(username.encode('utf-8')) % 100000000:08d}"
    res = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "phone": phone,
            "password": "password123",
            "nickname": username,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _create_med(
    client: TestClient,
    token: str,
    *,
    name: str,
    category: str = "感冒解热",
    location: str = "客厅药箱",
    target_group: str = "成人通用",
    qty: float = 4,
    days: int = 180,
) -> dict:
    res = client.post(
        "/api/medicines",
        headers=_auth(token),
        json={
            "name": name,
            "category": category,
            "location": location,
            "target_group": target_group,
            "min_stock": 1,
            "initial_batch": {
                "qty": qty,
                "unit": "盒",
                "expire_date": (date.today() + timedelta(days=days)).isoformat(),
            },
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _make_llm_reply(content: str, tool_calls: list[tuple[str, str]] | None = None):
    tcs = [
        SimpleNamespace(
            id=f"call_{idx}_{name}",
            function=SimpleNamespace(name=name, arguments=args_json),
        )
        for idx, (name, args_json) in enumerate(tool_calls or [])
    ]
    return SimpleNamespace(content=content, tool_calls=tcs)


def test_agent_readonly_tools_loop(client: TestClient, monkeypatch):
    reg = _register(client, "agent_read_user")
    token = reg["access_token"]
    med = _create_med(client, token, name="布洛芬缓释胶囊", category="感冒解热", days=15)

    turns = iter(
        [
            _make_llm_reply(
                "",
                [
                    ("search_medicines", '{"keyword": "发烧"}'),
                    ("get_expiry_and_restock_alerts", "{}"),
                ],
            ),
            _make_llm_reply("家里客厅药箱还有布洛芬缓释胶囊（剩 4 盒），注意它快临期了。"),
        ]
    )

    async def fake_llm(_messages, _tools):
        return next(turns)

    monkeypatch.setattr("app.services.ai_agent._call_agent_llm", fake_llm)

    res = client.post(
        "/api/ai/agent/turn",
        headers=_auth(token),
        json={"message": "家里发烧药还有啥，顺便看看有没有快过期的"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["mode"] == "deepseek-agent"
    assert len(data["tool_traces"]) == 2
    assert any(m["id"] == med["id"] for m in data["referenced_medicines"])
    assert data["pending_actions"] == []


def test_agent_add_medicine_draft_anti_hallucination_and_execute(
    client: TestClient,
    db_session,
    monkeypatch,
):
    seed_catalog_data(db=db_session, reset=True)
    reg = _register(client, "agent_add_user")
    token = reg["access_token"]

    # Round 1: LLM passes partial year-month and empty location -> must NOT fabricate date/location
    turns1 = iter(
        [
            _make_llm_reply(
                "",
                [
                    (
                        "propose_add_medicine_or_batch",
                        '{"name": "布洛芬缓释胶囊", "qty": 2, "expire_date": "2027-10", "location": ""}',
                    )
                ],
            ),
            _make_llm_reply("已为您生成布洛芬缓释胶囊的入库确认卡，请补充完整日期和存放位置。"),
        ]
    )

    async def fake_llm_1(_messages, _tools):
        return next(turns1)

    monkeypatch.setattr("app.services.ai_agent._call_agent_llm", fake_llm_1)

    turn_res = client.post(
        "/api/ai/agent/turn",
        headers=_auth(token),
        json={"message": "刚买了2盒布洛芬，2027年10月到期"},
    )
    assert turn_res.status_code == 200, turn_res.text
    body = turn_res.json()
    assert len(body["pending_actions"]) == 1
    action = body["pending_actions"][0]
    assert action["action_type"] == "add_medicine_or_batch"
    assert action["payload"]["mode"] == "create_medicine"
    assert action["payload"]["category"] == "感冒解热"
    assert action["payload"]["expire_date"] == ""
    assert action["payload"]["location"] == ""
    assert "expire_date" in action["missing_fields"]
    assert "location" in action["missing_fields"]
    assert action["risk_level"] == "caution"

    # Execute after user fills date + location
    exec_payload = dict(action["payload"])
    exec_payload["expire_date"] = (date.today() + timedelta(days=365)).isoformat()
    exec_payload["location"] = "主卧床头抽屉"
    exec_res = client.post(
        "/api/ai/agent/execute",
        headers=_auth(token),
        json={"action_type": "add_medicine_or_batch", "payload": exec_payload},
    )
    assert exec_res.status_code == 200, exec_res.text
    created_med_id = exec_res.json()["medicine_id"]
    assert created_med_id is not None

    # Round 2: Same medicine -> auto detects existing family medicine and switches to append_batch
    turns2 = iter(
        [
            _make_llm_reply(
                "",
                [
                    (
                        "propose_add_medicine_or_batch",
                        f'{{"name": "布洛芬缓释胶囊", "qty": 1, "expire_date": "{(date.today() + timedelta(days=400)).isoformat()}"}}',
                    )
                ],
            ),
            _make_llm_reply("家里已有该药，已准备好追加新批次确认卡。"),
        ]
    )

    async def fake_llm_2(_messages, _tools):
        return next(turns2)

    monkeypatch.setattr("app.services.ai_agent._call_agent_llm", fake_llm_2)

    turn_res2 = client.post(
        "/api/ai/agent/turn",
        headers=_auth(token),
        json={"message": "又买了一盒布洛芬"},
    )
    assert turn_res2.status_code == 200, turn_res2.text
    act2 = turn_res2.json()["pending_actions"][0]
    assert act2["payload"]["mode"] == "append_batch"
    assert act2["payload"]["matched_medicine_id"] == created_med_id

    exec_res2 = client.post(
        "/api/ai/agent/execute",
        headers=_auth(token),
        json={"action_type": "add_medicine_or_batch", "payload": act2["payload"]},
    )
    assert exec_res2.status_code == 200, exec_res2.text

    detail = client.get(f"/api/medicines/{created_med_id}", headers=_auth(token))
    assert detail.status_code == 200
    assert detail.json()["available_qty"] == 3.0
    assert len(detail.json()["batches"]) == 2


def test_agent_take_fefo_allergy_warning_and_execute(client: TestClient, monkeypatch):
    reg = _register(client, "agent_fefo_user")
    token = reg["access_token"]
    _create_med(client, token, name="阿莫西林胶囊", category="呼吸止咳", qty=2)
    safe_med = _create_med(client, token, name="连花清瘟胶囊", category="感冒解热", qty=3)

    hp_res = client.post(
        "/api/health-profiles",
        headers=_auth(token),
        json={
            "name": "乐乐",
            "relation": "孩子",
            "age_group": "儿童专用",
            "allergies": ["青霉素类"],
            "chronic_conditions": [],
        },
    )
    assert hp_res.status_code == 201

    # Allergy conflict must flag risk_level='danger'
    turns_danger = iter(
        [
            _make_llm_reply(
                "",
                [
                    (
                        "propose_take_medicine_fefo",
                        '{"medicine_name": "阿莫西林胶囊", "amount": 1, "patient_name": "乐乐"}',
                    )
                ],
            ),
            _make_llm_reply("注意：乐乐有青霉素类过敏史，请勿确认使用阿莫西林！"),
        ]
    )

    async def fake_llm_danger(_messages, _tools):
        return next(turns_danger)

    monkeypatch.setattr("app.services.ai_agent._call_agent_llm", fake_llm_danger)
    res_danger = client.post(
        "/api/ai/agent/turn",
        headers=_auth(token),
        json={"message": "给乐乐吃 1 盒阿莫西林"},
    )
    assert res_danger.status_code == 200
    act_danger = res_danger.json()["pending_actions"][0]
    assert act_danger["risk_level"] == "danger"
    assert any("过敏" in w for w in act_danger["warnings"])

    # Safe FEFO execute deducts stock
    turns_ok = iter(
        [
            _make_llm_reply(
                "",
                [('propose_take_medicine_fefo', '{"medicine_name": "连花清瘟胶囊", "amount": 1}')],
            ),
            _make_llm_reply("已准备连花清瘟胶囊用药登记卡。"),
        ]
    )

    async def fake_llm_ok(_messages, _tools):
        return next(turns_ok)

    monkeypatch.setattr("app.services.ai_agent._call_agent_llm", fake_llm_ok)
    res_ok = client.post(
        "/api/ai/agent/turn",
        headers=_auth(token),
        json={"message": "吃了一盒连花清瘟"},
    )
    assert res_ok.status_code == 200
    act_ok = res_ok.json()["pending_actions"][0]
    exec_take = client.post(
        "/api/ai/agent/execute",
        headers=_auth(token),
        json={"action_type": "take_medicine_fefo", "payload": act_ok["payload"]},
    )
    assert exec_take.status_code == 200, exec_take.text
    detail_safe = client.get(f"/api/medicines/{safe_med['id']}", headers=_auth(token)).json()
    assert detail_safe["available_qty"] == 2.0


def test_agent_move_location_and_mark_opened_and_isolation(
    client: TestClient,
    monkeypatch,
):
    reg_a = _register(client, "agent_iso_a")
    token_a = reg_a["access_token"]
    med_a = _create_med(client, token_a, name="玻璃酸钠滴眼液", category="五官眼科", location="客厅药箱", days=200)
    batch_a_id = med_a["batches"][0]["id"]

    reg_b = _register(client, "agent_iso_b")
    token_b = reg_b["access_token"]

    turns = iter(
        [
            _make_llm_reply(
                "",
                [
                    (
                        "propose_move_medicine_location",
                        '{"medicine_name": "玻璃酸钠滴眼液", "target_location": "冰箱冷藏层"}',
                    ),
                    (
                        "propose_mark_batch_opened",
                        '{"medicine_name": "玻璃酸钠滴眼液", "open_shelf_days": 28}',
                    ),
                ],
            ),
            _make_llm_reply("已起草换位置与标记开封两张确认卡。"),
        ]
    )

    async def fake_llm(_messages, _tools):
        return next(turns)

    monkeypatch.setattr("app.services.ai_agent._call_agent_llm", fake_llm)
    res = client.post(
        "/api/ai/agent/turn",
        headers=_auth(token_a),
        json={"message": "把滴眼液移到冰箱冷藏层并标记今天开封"},
    )
    assert res.status_code == 200, res.text
    actions = res.json()["pending_actions"]
    assert len(actions) == 2

    move_act = actions[0]
    open_act = actions[1]

    # Cross-family user B must receive 404 when attempting to execute on user A's IDs
    for act in (move_act, open_act):
        forbidden = client.post(
            "/api/ai/agent/execute",
            headers=_auth(token_b),
            json={"action_type": act["action_type"], "payload": act["payload"]},
        )
        assert forbidden.status_code == 404

    # Owner A executes both actions
    r_move = client.post(
        "/api/ai/agent/execute",
        headers=_auth(token_a),
        json={"action_type": "move_medicine_location", "payload": move_act["payload"]},
    )
    assert r_move.status_code == 200
    r_open = client.post(
        "/api/ai/agent/execute",
        headers=_auth(token_a),
        json={"action_type": "mark_batch_opened", "payload": open_act["payload"]},
    )
    assert r_open.status_code == 200

    detail_a = client.get(f"/api/medicines/{med_a['id']}", headers=_auth(token_a)).json()
    assert detail_a["location"] == "冰箱冷藏层"
    assert detail_a["batches"][0]["id"] == batch_a_id
    assert detail_a["batches"][0]["open_shelf_days"] == 28


def test_agent_photo_recognition_draft_fallback(client: TestClient, monkeypatch):
    reg = _register(client, "agent_vision_user")
    token = reg["access_token"]

    async def fake_recognize(*, db, family_id, image_base64):
        return RecognizeBoxResponse(
            mode="pipeline",
            stages=["stage1_qwen_vl_ocr", "stage2_catalog_top3_match"],
            raw_ocr_text="板蓝根颗粒\n有效期至2027-09-12",
            fields=RecognizeFieldsOut(
                name=RecognizeFieldOut(value="板蓝根颗粒", confidence="high", verified_by_catalog=True),
                barcode=RecognizeFieldOut(value="6901234569999", confidence="high", verified_by_catalog=True),
                approval_number=RecognizeFieldOut(value="国药准字Z44020001", confidence="high", verified_by_catalog=True),
                category=RecognizeFieldOut(value="感冒解热", confidence="high", verified_by_catalog=True),
                target_group=RecognizeFieldOut(value="成人通用", confidence="high", verified_by_catalog=True),
                unit=RecognizeFieldOut(value="袋", confidence="high", verified_by_catalog=True),
                expire_date=RecognizeFieldOut(value="2027-09-12", confidence="medium", verified_by_catalog=False),
                open_shelf_days=RecognizeFieldOut(value=None, confidence="low", verified_by_catalog=False),
                qty=RecognizeFieldOut(value=1, confidence="medium", verified_by_catalog=False),
            ),
            candidates=[],
            warnings=[],
            matched_family_medicine_id=None,
            matched_family_location=None,
            matched_family_min_stock=None,
        )

    async def fake_llm_no_tool(_messages, _tools):
        return _make_llm_reply("已识别药盒信息，请核对下方卡片并填写存放位置后确认入库。")

    monkeypatch.setattr("app.services.ai_agent.recognize_medicine_box", fake_recognize)
    monkeypatch.setattr("app.services.ai_agent._call_agent_llm", fake_llm_no_tool)

    res = client.post(
        "/api/ai/agent/turn",
        headers=_auth(token),
        json={
            "message": "帮我录一下这张药盒图",
            "image_base64": "data:image/jpeg;base64,ZmFrZQ==",
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert any(t["kind"] == "vision" for t in body["tool_traces"])
    assert len(body["pending_actions"]) == 1
    act = body["pending_actions"][0]
    assert act["payload"]["name"] == "板蓝根颗粒"
    assert act["payload"]["expire_date"] == "2027-09-12"
    assert act["payload"]["has_uploaded_photo"] is True
    assert "location" in act["missing_fields"]


def test_agent_does_not_mismatch_same_dosage_form(client: TestClient, db_session, monkeypatch):
    seed_catalog_data(db=db_session, reset=True)
    reg = _register(client, "agent_dosage_guard")
    token = reg["access_token"]
    _create_med(client, token, name="布地奈德鼻喷雾剂", category="五官眼科")

    turns = iter(
        [
            _make_llm_reply(
                "",
                [
                    (
                        "propose_add_medicine_or_batch",
                        '{"name": "生理海盐水洗鼻喷雾", "qty": 1, "unit": "瓶", "location": "客厅药箱", "category": "五官眼科"}',
                    )
                ],
            ),
            _make_llm_reply("已准备生理海盐水洗鼻喷雾的入库确认卡，请补充有效期。"),
        ]
    )

    async def fake_llm(_messages, _tools):
        return next(turns)

    monkeypatch.setattr("app.services.ai_agent._call_agent_llm", fake_llm)
    res = client.post(
        "/api/ai/agent/turn",
        headers=_auth(token),
        json={"message": "新买了一瓶生理海盐水洗鼻喷雾，放客厅药箱"},
    )
    assert res.status_code == 200, res.text
    act = res.json()["pending_actions"][0]
    assert act["payload"]["mode"] == "create_medicine"
    assert act["payload"]["name"] == "生理海盐水洗鼻喷雾"
    assert act["payload"]["barcode"] == ""
    assert act["payload"]["approval_number"] == ""


def test_agent_execute_add_and_append_with_uploaded_photo(client: TestClient):
    reg = _register(client, "agent_photo_exec")
    token = reg["access_token"]
    tiny_png_b64 = (
        "data:image/png;base64,"
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    )
    future_exp = (date.today() + timedelta(days=300)).isoformat()
    created_urls: list[str] = []

    try:
        # 1. Create new medicine with uploaded photo
        res_create = client.post(
            "/api/ai/agent/execute",
            headers=_auth(token),
            json={
                "action_type": "add_medicine_or_batch",
                "payload": {
                    "mode": "create_medicine",
                    "name": "带图新建感冒药",
                    "category": "感冒解热",
                    "location": "客厅药箱",
                    "target_group": "成人通用",
                    "qty": 1,
                    "unit": "盒",
                    "expire_date": future_exp,
                    "save_uploaded_photo": True,
                    "image_base64": tiny_png_b64,
                },
            },
        )
        assert res_create.status_code == 200, res_create.text
        med_with_photo_id = res_create.json()["medicine_id"]
        detail1 = client.get(f"/api/medicines/{med_with_photo_id}", headers=_auth(token)).json()
        assert detail1["image_url"] and detail1["image_url"].startswith("/uploads/medicines/")
        orig_img_url = detail1["image_url"]
        created_urls.append(orig_img_url)

        # 2. Append batch with uploaded photo on medicine that ALREADY has a photo -> preserves existing image, 200 OK
        res_append_existing = client.post(
            "/api/ai/agent/execute",
            headers=_auth(token),
            json={
                "action_type": "add_medicine_or_batch",
                "payload": {
                    "mode": "append_batch",
                    "matched_medicine_id": med_with_photo_id,
                    "qty": 2,
                    "unit": "盒",
                    "expire_date": future_exp,
                    "save_uploaded_photo": True,
                    "image_base64": tiny_png_b64,
                },
            },
        )
        assert res_append_existing.status_code == 200, res_append_existing.text
        detail1_after = client.get(f"/api/medicines/{med_with_photo_id}", headers=_auth(token)).json()
        assert detail1_after["available_qty"] == 3.0
        assert detail1_after["image_url"] == orig_img_url

        # 3. Append batch with uploaded photo on medicine WITHOUT a photo -> saves photo and sets image_url
        no_photo_med = _create_med(client, token, name="原本无图连花清瘟", category="感冒解热")
        res_append_no_photo = client.post(
            "/api/ai/agent/execute",
            headers=_auth(token),
            json={
                "action_type": "add_medicine_or_batch",
                "payload": {
                    "mode": "append_batch",
                    "matched_medicine_id": no_photo_med["id"],
                    "qty": 1,
                    "unit": "盒",
                    "expire_date": future_exp,
                    "save_uploaded_photo": True,
                    "image_base64": tiny_png_b64,
                },
            },
        )
        assert res_append_no_photo.status_code == 200, res_append_no_photo.text
        detail2_after = client.get(f"/api/medicines/{no_photo_med['id']}", headers=_auth(token)).json()
        assert detail2_after["available_qty"] == 5.0
        assert detail2_after["image_url"] and detail2_after["image_url"].startswith("/uploads/medicines/")
        created_urls.append(detail2_after["image_url"])
    finally:
        for url in created_urls:
            delete_medicine_image_file(url)


def test_agent_multi_photo_upload_and_photo_index(client: TestClient, monkeypatch):
    reg = _register(client, "agent_multi_photo")
    token = reg["access_token"]
    captured_images: list[str] = []

    async def fake_recognize(*, db, family_id, images_base64=None, image_base64=None):
        if images_base64:
            captured_images.extend(images_base64)
        return RecognizeBoxResponse(
            mode="pipeline",
            stages=["stage1_qwen_vl_ocr", "stage2_catalog_top3_match"],
            raw_ocr_text="【照片1】\n连花清瘟胶囊 有效期至2027-08-01\n\n【照片2】\n美林布洛芬混悬液 有效期至2027-09-01",
            fields=RecognizeFieldsOut(
                name=RecognizeFieldOut(value="连花清瘟胶囊", confidence="high", verified_by_catalog=True),
                barcode=RecognizeFieldOut(value=None, confidence="low", verified_by_catalog=False),
                approval_number=RecognizeFieldOut(value=None, confidence="low", verified_by_catalog=False),
                category=RecognizeFieldOut(value="感冒解热", confidence="high", verified_by_catalog=True),
                target_group=RecognizeFieldOut(value="成人通用", confidence="high", verified_by_catalog=True),
                unit=RecognizeFieldOut(value="盒", confidence="high", verified_by_catalog=True),
                expire_date=RecognizeFieldOut(value="2027-08-01", confidence="medium", verified_by_catalog=False),
                open_shelf_days=RecognizeFieldOut(value=None, confidence="low", verified_by_catalog=False),
                qty=RecognizeFieldOut(value=1, confidence="medium", verified_by_catalog=False),
            ),
            candidates=[],
            warnings=[],
            matched_family_medicine_id=None,
            matched_family_location=None,
            matched_family_min_stock=None,
        )

    turns = iter(
        [
            _make_llm_reply(
                "",
                [
                    (
                        "propose_add_medicine_or_batch",
                        '{"name": "连花清瘟胶囊", "qty": 1, "unit": "盒", "expire_date": "2027-08-01", "location": "客厅药箱", "photo_index": 1}',
                    ),
                    (
                        "propose_add_medicine_or_batch",
                        '{"name": "美林布洛芬混悬液", "qty": 1, "unit": "瓶", "expire_date": "2027-09-01", "location": "儿童药箱", "photo_index": 2}',
                    ),
                ],
            ),
            _make_llm_reply("已为您识别并生成 2 张入库确认卡，分别关联对应照片，请确认。"),
        ]
    )

    async def fake_llm(_messages, _tools):
        return next(turns)

    monkeypatch.setattr("app.services.ai_agent.recognize_medicine_box", fake_recognize)
    monkeypatch.setattr("app.services.ai_agent._call_agent_llm", fake_llm)

    res = client.post(
        "/api/ai/agent/turn",
        headers=_auth(token),
        json={
            "message": "刚买的两盒药放药箱",
            "images_base64": [
                "data:image/jpeg;base64,aW1nMQ==",
                "data:image/jpeg;base64,aW1nMg==",
            ],
        },
    )
    assert res.status_code == 200, res.text
    assert len(captured_images) == 2
    actions = res.json()["pending_actions"]
    assert len(actions) == 2
    assert actions[0]["payload"]["photo_index"] == 1
    assert actions[1]["payload"]["photo_index"] == 2
    assert actions[0]["payload"]["has_uploaded_photo"] is True

    # Over 6 images rejected by schema validation
    too_many = client.post(
        "/api/ai/agent/turn",
        headers=_auth(token),
        json={
            "message": "批量录药",
            "images_base64": [f"data:image/jpeg;base64,a{i}" for i in range(7)],
        },
    )
    assert too_many.status_code == 422
