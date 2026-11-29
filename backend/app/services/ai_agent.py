import asyncio
from datetime import date, datetime
from difflib import SequenceMatcher
import json
import re
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status
from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import settings
from app.models.batch import Batch
from app.models.health_profile import HealthProfile
from app.models.medicine import Medicine
from app.models.usage_log import UsageLog
from app.models.user import User
from app.routers.batches import get_family_warning_days
from app.services.ai_assistant import (
    DOCTOR_RED_FLAGS,
    MEDICAL_DISCLAIMER,
    QTY_EPSILON,
    SYMPTOM_RULES,
    _check_allergy_for_medicine,
    _parse_json_list,
    _resolve_patient_profile,
    _summarize_cabinet_inventory,
    _to_ref_med,
)
from app.services.ai_recognize import (
    _call_qwen_ocr,
    _normalize_image_data_url,
    recognize_medicine_box,
    validate_and_normalize_expire_date,
)
from app.services.catalog_matcher import match_catalog_candidates, normalize_text
from app.services.expiry_engine import (
    STATUS_EXPIRED,
    compute_expiry_info,
    sync_batch_status,
)
from app.services.fefo_service import execute_fefo_take
from app.services.media_storage import save_medicine_image_base64

PRESET_CATEGORIES = (
    "感冒解热",
    "呼吸止咳",
    "消化肠胃",
    "五官眼科",
    "口腔咽喉",
    "皮肤用药",
    "外伤消毒",
    "抗过敏",
    "慢病常备",
    "儿童常备",
    "维生素营养",
    "其他常备",
)

TARGET_GROUPS = ("成人通用", "儿童专用", "老人慢病")

NAV_TARGET_MAP: dict[str, dict[str, str]] = {
    "emergency_card": {
        "title": "就医速览急救卡",
        "subtitle": "查看过敏史、慢病与近 7 天用药流水",
        "url": "/pages/emergency-card/index",
        "nav_type": "navigateTo",
    },
    "restock": {
        "title": "补货采购清单",
        "subtitle": "查看低库存预警与缺货药品",
        "url": "/pages/restock/index",
        "nav_type": "reLaunch",
    },
    "plans": {
        "title": "用药提醒计划",
        "subtitle": "管理每日用药打卡与服药时间",
        "url": "/pages/plans/index",
        "nav_type": "navigateTo",
    },
    "analytics": {
        "title": "效期轴与健康报表",
        "subtitle": "查看未来 90 天到期分布与按时依从率",
        "url": "/pages/analytics/index",
        "nav_type": "navigateTo",
    },
    "family_space": {
        "title": "家庭共享成员与档案",
        "subtitle": "维护成员过敏史、慢病与邀请码",
        "url": "/pages/family-space/index",
        "nav_type": "navigateTo",
    },
    "medicine_form": {
        "title": "手工录入药品档案",
        "subtitle": "打开完整手工建档表单",
        "url": "/pages/medicine-form/index?mode=create",
        "nav_type": "navigateTo",
    },
}

AGENT_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_medicines",
            "description": (
                "查询当前家庭药箱的实时库存。支持按药名、症状关键词（如发烧/咳嗽/拉肚子/过敏）、"
                "分类或存放位置检索，只返回真实存在的数据。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {
                        "type": "string",
                        "description": "药名、症状词或用途关键词，如 '布洛芬'、'发烧'、'拉肚子'",
                    },
                    "category": {
                        "type": "string",
                        "description": "可选分类名称，如 '感冒解热'、'消化肠胃'",
                    },
                    "location": {
                        "type": "string",
                        "description": "可选存放位置名称",
                    },
                    "only_available": {
                        "type": "boolean",
                        "description": "是否仅返回未过期且可用余量大于 0 的药品，默认 true",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_expiry_and_restock_alerts",
            "description": "汇总当前家庭药箱中已过期、即将临期/紧急到期以及低于补货预警线的药品清单。",
            "parameters": {
                "type": "object",
                "properties": {
                    "include_expired": {"type": "boolean"},
                    "include_expiring": {"type": "boolean"},
                    "include_low_stock": {"type": "boolean"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "navigate_to_page",
            "description": "当用户想打开或跳转到箱守的某个功能页面时，生成一键直达跳转卡片。",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "enum": list(NAV_TARGET_MAP.keys()),
                        "description": "目标页面标识",
                    },
                    "reason": {
                        "type": "string",
                        "description": "展示在卡片上的说明",
                    },
                },
                "required": ["target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_add_medicine_or_batch",
            "description": (
                "为用户生成一张「药品入库 / 追加批次」确认卡片（不会直接改库，需用户确认后落库）。"
                "注意：如果用户未说明完整年月日有效期，expire_date 必须留空或传 null，严禁猜测编造日期；"
                "如果新建药品且用户未说明存放位置，location 必须留空，严禁默认填客厅药箱。"
                "若一次对话提及多个药品，请连续多次调用本工具分别为每个药品生成确认卡。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "药品名称"},
                    "qty": {"type": "number", "description": "入库数量，默认 1"},
                    "unit": {"type": "string", "description": "库存单位，如 盒/瓶/支/粒"},
                    "expire_date": {
                        "type": "string",
                        "description": "完整包装有效期 YYYY-MM-DD；未给出具体日时不要编造，留空即可",
                    },
                    "location": {
                        "type": "string",
                        "description": "存放位置名称；若用户未明确说出则留空，由用户在确认卡补充",
                    },
                    "category": {
                        "type": "string",
                        "description": f"症状分类，优先从 {', '.join(PRESET_CATEGORIES)} 中选用或自定义",
                    },
                    "target_group": {
                        "type": "string",
                        "enum": list(TARGET_GROUPS),
                    },
                    "is_opened": {"type": "boolean"},
                    "open_shelf_days": {"type": "integer"},
                    "barcode": {"type": "string"},
                    "approval_number": {"type": "string"},
                    "note": {"type": "string"},
                    "photo_index": {
                        "type": "integer",
                        "description": "当用户上传多张照片时，该药品对应的照片序号（1-based，如 1 表示第 1 张，默认 1）",
                    },
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_take_medicine_fefo",
            "description": (
                "为用户生成一张「用药登记（FEFO 自动优先消耗快到期批号）」确认卡片。"
                "会自动核查该成员的过敏史与人群适配风险。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "medicine_name": {"type": "string", "description": "服用的药品名称"},
                    "amount": {"type": "number", "description": "取用数量，默认 1"},
                    "patient_name": {"type": "string", "description": "本次用药成员姓名（若提及）"},
                    "note": {"type": "string", "description": "用药备注"},
                },
                "required": ["medicine_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_move_medicine_location",
            "description": "为用户生成一张「调整药品存放位置」确认卡片。",
            "parameters": {
                "type": "object",
                "properties": {
                    "medicine_name": {"type": "string", "description": "要移动的药品名称"},
                    "target_location": {
                        "type": "string",
                        "description": "目标存放位置名称；若未明确说明可留空让用户在卡片选择",
                    },
                },
                "required": ["medicine_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_mark_batch_opened",
            "description": "为用户生成一张「标记开封与效期折算」确认卡片（适用于滴眼液、糖浆、消毒液等开封缩期场景）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "medicine_name": {"type": "string", "description": "开封的药品名称"},
                    "open_shelf_days": {"type": "integer", "description": "开封后有效天数（如滴眼液 28 天）"},
                    "opened_at": {"type": "string", "description": "开封日期 YYYY-MM-DD，默认今天"},
                    "note": {"type": "string", "description": "备注"},
                },
                "required": ["medicine_name"],
            },
        },
    },
]

_ISO_SLASH_RE = re.compile(r"^\s*(20\d{2})[-./年](\d{1,2})[-./月](\d{1,2})[日号]?\s*$")
_YEAR_MONTH_RE = re.compile(r"^\s*(20\d{2})[-./年](\d{1,2})月?\s*$")


async def _call_agent_llm(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
) -> Any:
    """Call configured DeepSeek LLM with native OpenAI tool calling."""
    if not settings.DEEPSEEK_API_KEY.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="未配置 DEEPSEEK_API_KEY，请在 backend/.env 中配置后使用 AI 管家",
        )
    client = AsyncOpenAI(
        base_url=settings.DEEPSEEK_BASE_URL,
        api_key=settings.DEEPSEEK_API_KEY,
        timeout=settings.AI_REQUEST_TIMEOUT,
    )
    try:
        resp = await client.chat.completions.create(
            model=settings.DEEPSEEK_MODEL,
            temperature=0.1,
            messages=messages,
            tools=tools,
            tool_choice="auto",
        )
        return resp.choices[0].message
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI 管家大模型调用失败（{type(exc).__name__}），请稍后重试",
        ) from exc


def _normalize_agent_date(raw_value: Any) -> tuple[str, str | None]:
    """Return strictly validated YYYY-MM-DD string or '' plus optional warning."""
    if raw_value is None or not isinstance(raw_value, str):
        return "", None
    cleaned = raw_value.strip()
    if not cleaned:
        return "", None
    m = _ISO_SLASH_RE.match(cleaned)
    if m:
        try:
            parsed = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return parsed.isoformat(), None
        except ValueError:
            return "", f"「{cleaned}」不是有效日期，请在卡片中核对选择包装有效期"
    ym = _YEAR_MONTH_RE.match(cleaned)
    if ym:
        return "", f"仅提及「{cleaned}」缺少具体哪一天，请对照药盒在卡片中补全年月日"
    return "", f"「{cleaned}」日期格式不完整，请在卡片中补全 YYYY-MM-DD 包装有效期"


_DOSAGE_TOKENS = (
    "缓释胶囊",
    "软胶囊",
    "硬胶囊",
    "胶囊",
    "分散片",
    "肠溶片",
    "泡腾片",
    "咀嚼片",
    "含片",
    "片",
    "颗粒",
    "口服液",
    "口服溶液",
    "混悬液",
    "糖浆",
    "洗鼻喷雾",
    "鼻喷雾剂",
    "喷雾剂",
    "喷雾",
    "滴眼液",
    "眼膏",
    "软膏",
    "乳膏",
    "凝胶",
    "滴剂",
    "洗剂",
    "消毒液",
)


def _strip_dosage_tokens(value: str) -> str:
    core = normalize_text(value)
    for tok in _DOSAGE_TOKENS:
        core = core.replace(tok, "")
    return core


def _names_share_active_core(query_name: str, target_name: str, aliases: list[str] | None = None) -> bool:
    q_core = _strip_dosage_tokens(query_name)
    if len(q_core) < 2:
        q_core = normalize_text(query_name)
    for cand_text in [target_name, *(aliases or [])]:
        t_core = _strip_dosage_tokens(cand_text)
        if len(t_core) < 2:
            t_core = normalize_text(cand_text)
        if not q_core or not t_core:
            continue
        if q_core in t_core or t_core in q_core:
            return True
        if len(set(q_core) & set(t_core)) >= 2:
            return True
    return False


def _is_confident_catalog_match(query_name: str, cand: dict[str, Any]) -> bool:
    match_type = str(cand.get("match_type") or "")
    if match_type in {"barcode", "approval_number", "name_exact", "alias_exact"}:
        return True
    if float(cand.get("score") or 0.0) < 88.0:
        return False
    return _names_share_active_core(
        query_name,
        str(cand.get("name") or ""),
        list(cand.get("aliases") or []),
    )


def _find_family_medicine(
    db: Session,
    family_id: int,
    *,
    name: str | None = None,
    barcode: str | None = None,
) -> Medicine | None:
    """Fuzzy match an existing Medicine inside the family scope."""
    meds = list(
        db.scalars(
            select(Medicine)
            .options(selectinload(Medicine.batches))
            .where(Medicine.family_id == family_id)
            .order_by(Medicine.id.asc())
        ).all()
    )
    if not meds:
        return None

    clean_code = (barcode or "").strip()
    if clean_code:
        for med in meds:
            if med.barcode and med.barcode.strip() == clean_code:
                return med

    clean_name = (name or "").strip()
    if not clean_name:
        return None
    norm_q = normalize_text(clean_name)
    if not norm_q:
        return None

    for med in meds:
        if normalize_text(med.name) == norm_q:
            return med

    scored: list[tuple[float, Medicine]] = []
    for med in meds:
        norm_t = normalize_text(med.name)
        if not norm_t:
            continue
        if norm_q in norm_t or norm_t in norm_q:
            ratio = 0.85 + 0.14 * (min(len(norm_q), len(norm_t)) / max(len(norm_q), len(norm_t)))
        elif _names_share_active_core(clean_name, med.name):
            ratio = SequenceMatcher(None, norm_q, norm_t).ratio()
        else:
            continue
        if ratio >= 0.55:
            scored.append((ratio, med))

    if not scored:
        return None
    scored.sort(key=lambda item: (-item[0], item[1].id))
    return scored[0][1]


def _find_profile_by_name_or_id(
    profiles: list[HealthProfile],
    patient_name: str | None,
    fallback_id: int | None,
) -> HealthProfile | None:
    clean = (patient_name or "").strip()
    if clean:
        for p in profiles:
            if p.name == clean or clean in p.name or clean in p.relation:
                return p
    if fallback_id is not None:
        for p in profiles:
            if p.id == fallback_id:
                return p
    return None


def _build_add_medicine_action(
    *,
    db: Session,
    family_id: int,
    raw_args: dict[str, Any],
    has_uploaded_photo: bool = False,
    photo_count: int = 0,
) -> dict[str, Any]:
    name = str(raw_args.get("name") or "").strip()
    if not name:
        return {"ok": False, "error": "缺少药品名称 name"}

    raw_barcode = str(raw_args.get("barcode") or "").strip() or None
    raw_approval = str(raw_args.get("approval_number") or "").strip() or None
    candidates = match_catalog_candidates(
        db,
        barcode=raw_barcode,
        approval_number=raw_approval,
        query_name=name,
        top_k=1,
    )
    top_cat = (
        candidates[0]
        if candidates and _is_confident_catalog_match(name, candidates[0])
        else None
    )

    resolved_name = name
    if top_cat and float(top_cat["score"]) >= 90.0:
        resolved_name = str(top_cat["name"])

    existing = _find_family_medicine(
        db,
        family_id,
        name=resolved_name,
        barcode=raw_barcode or (top_cat["barcode"] if top_cat else None),
    )

    category = str(raw_args.get("category") or "").strip()
    if not category:
        category = str(top_cat["category"]) if top_cat else "其他常备"

    target_group = str(raw_args.get("target_group") or "").strip()
    if target_group not in TARGET_GROUPS:
        target_group = (
            str(top_cat["target_group"])
            if top_cat and top_cat.get("target_group") in TARGET_GROUPS
            else "成人通用"
        )

    unit = str(raw_args.get("unit") or "").strip()
    if not unit:
        unit = str(top_cat["default_unit"]) if top_cat else "盒"

    try:
        qty = float(raw_args.get("qty") or 1)
        if qty <= 0:
            qty = 1.0
    except (TypeError, ValueError):
        qty = 1.0
    qty = round(qty, 4)

    expire_date, date_warn = _normalize_agent_date(raw_args.get("expire_date"))
    location = str(raw_args.get("location") or "").strip()
    mode = "append_batch" if existing is not None else "create_medicine"
    if existing is not None and not location:
        location = existing.location

    open_shelf_days: int | None = None
    if raw_args.get("open_shelf_days") is not None:
        try:
            days_val = int(raw_args["open_shelf_days"])
            if days_val > 0:
                open_shelf_days = days_val
        except (TypeError, ValueError):
            pass
    if open_shelf_days is None and top_cat and top_cat.get("default_open_shelf_days"):
        open_shelf_days = int(top_cat["default_open_shelf_days"])

    is_opened = bool(raw_args.get("is_opened", False))
    opened_at = date.today().isoformat() if is_opened else ""

    missing_fields: list[str] = []
    warnings: list[str] = []
    if date_warn:
        warnings.append(date_warn)
    if not expire_date:
        missing_fields.append("expire_date")
    if mode == "create_medicine" and not location:
        missing_fields.append("location")
    if top_cat:
        warnings.append(f"已匹配标准药库「{top_cat['name']}」自动补全档案字段")

    action_id = f"act_{uuid4().hex[:10]}"
    title = (
        f"追加新批次：{existing.name}"
        if existing is not None
        else f"入库新药品：{resolved_name}"
    )
    summary_parts = [f"{qty:g} {unit}"]
    if location:
        summary_parts.append(f"📍 {location}")
    if expire_date:
        summary_parts.append(f"效期至 {expire_date}")
    if missing_fields:
        missing_labels = [
            "包装有效期" if f == "expire_date" else "存放位置"
            for f in missing_fields
        ]
        summary_parts.append(f"需在卡片补充：{'、'.join(missing_labels)}")

    effective_has_photo = has_uploaded_photo or photo_count > 0
    try:
        photo_idx = int(raw_args.get("photo_index") or 1)
    except (TypeError, ValueError):
        photo_idx = 1
    photo_idx = max(1, min(photo_count, photo_idx)) if photo_count > 0 else max(1, photo_idx)

    payload = {
        "mode": mode,
        "matched_medicine_id": existing.id if existing is not None else None,
        "matched_medicine_name": existing.name if existing is not None else None,
        "name": existing.name if existing is not None else resolved_name,
        "category": existing.category if existing is not None else category,
        "location": location,
        "target_group": existing.target_group if existing is not None else target_group,
        "qty": qty,
        "unit": unit,
        "expire_date": expire_date,
        "min_stock": existing.min_stock if existing is not None else 1,
        "is_opened": is_opened,
        "opened_at": opened_at or date.today().isoformat(),
        "open_shelf_days": open_shelf_days or 28,
        "barcode": (existing.barcode if existing else None) or raw_barcode or (top_cat["barcode"] if top_cat else None) or "",
        "approval_number": (existing.approval_number if existing else None) or raw_approval or (top_cat["approval_number"] if top_cat else None) or "",
        "note": str(raw_args.get("note") or "").strip(),
        "has_uploaded_photo": effective_has_photo,
        "save_uploaded_photo": effective_has_photo,
        "photo_index": photo_idx,
    }

    return {
        "ok": True,
        "action": {
            "action_id": action_id,
            "action_type": "add_medicine_or_batch",
            "title": title,
            "summary": " · ".join(summary_parts),
            "payload": payload,
            "missing_fields": missing_fields,
            "warnings": warnings,
            "risk_level": "caution" if missing_fields else "normal",
        },
        "trace_summary": title,
    }


def _build_take_medicine_action(
    *,
    db: Session,
    family_id: int,
    profiles: list[HealthProfile],
    fallback_patient_id: int | None,
    raw_args: dict[str, Any],
) -> dict[str, Any]:
    med_name = str(raw_args.get("medicine_name") or "").strip()
    med = _find_family_medicine(db, family_id, name=med_name)
    if med is None:
        return {"ok": False, "error": f"家庭药箱中未找到名称类似「{med_name}」的药品"}

    today = date.today()
    warning_days = get_family_warning_days(db, family_id)
    if med.batches:
        sync_results = [sync_batch_status(b, today=today, warning_days=warning_days) for b in med.batches]
        if any(item[3] for item in sync_results):
            db.commit()

    eligible: list[tuple[Batch, date]] = []
    for batch in med.batches:
        eff_date, _, current_status = compute_expiry_info(
            batch.expire_date,
            batch.opened_at,
            batch.open_shelf_days,
            today=today,
            warning_days=warning_days,
        )
        if batch.qty > QTY_EPSILON and current_status != STATUS_EXPIRED:
            eligible.append((batch, eff_date))
    eligible.sort(key=lambda item: (item[1], item[0].id))

    available_qty = round(sum(item[0].qty for item in eligible), 4)
    if available_qty <= QTY_EPSILON or not eligible:
        return {"ok": False, "error": f"「{med.name}」当前没有未过期的可用库存（不可进行普通取用）"}

    try:
        amount = float(raw_args.get("amount") or 1)
        if amount <= 0:
            amount = 1.0
    except (TypeError, ValueError):
        amount = 1.0
    amount = round(min(amount, available_qty), 4)

    patient = _find_profile_by_name_or_id(
        profiles,
        str(raw_args.get("patient_name") or ""),
        fallback_patient_id,
    )

    warnings: list[str] = []
    risk_level = "normal"
    if patient is not None:
        allergies = _parse_json_list(patient.allergies)
        conflict = _check_allergy_for_medicine(allergies, med.name, med.category)
        if conflict:
            warnings.append(f"{patient.name} 高风险过敏提醒：{conflict}")
            risk_level = "danger"
        if patient.age_group == "儿童专用" and med.target_group != "儿童专用":
            warnings.append(
                f"「{med.name}」标示为「{med.target_group}」，儿童（{patient.name}）使用前请核对儿科剂量！"
            )
            if risk_level == "normal":
                risk_level = "caution"
        elif med.target_group != "成人通用" and patient.age_group != med.target_group:
            warnings.append(
                f"「{med.name}」适用于「{med.target_group}」，与成员「{patient.age_group}」不完全一致"
            )
            if risk_level == "normal":
                risk_level = "caution"

    first_batch, first_eff = eligible[0]
    unit = first_batch.unit
    note = str(raw_args.get("note") or "").strip()

    return {
        "ok": True,
        "action": {
            "action_id": f"act_{uuid4().hex[:10]}",
            "action_type": "take_medicine_fefo",
            "title": f"用药登记 (FEFO)：{med.name}",
            "summary": (
                f"扣减 {amount:g} {unit} · 优先批号 #{first_batch.id}"
                f"（效期至 {first_eff.isoformat()}）"
            ),
            "payload": {
                "med_id": med.id,
                "medicine_name": med.name,
                "location": med.location,
                "available_qty": available_qty,
                "unit": unit,
                "amount": amount,
                "patient_profile_id": patient.id if patient is not None else None,
                "patient_name": patient.name if patient is not None else None,
                "next_batch_id": first_batch.id,
                "next_batch_expire": first_eff.isoformat(),
                "note": note,
            },
            "missing_fields": [],
            "warnings": warnings,
            "risk_level": risk_level,
        },
        "trace_summary": f"起草用药登记：{med.name} {amount:g} {unit}",
    }


def _build_move_location_action(
    *,
    db: Session,
    family_id: int,
    raw_args: dict[str, Any],
) -> dict[str, Any]:
    med_name = str(raw_args.get("medicine_name") or "").strip()
    med = _find_family_medicine(db, family_id, name=med_name)
    if med is None:
        return {"ok": False, "error": f"家庭药箱中未找到名称类似「{med_name}」的药品"}

    target_loc = str(raw_args.get("target_location") or "").strip()
    missing_fields = ["location"] if not target_loc else []

    return {
        "ok": True,
        "action": {
            "action_id": f"act_{uuid4().hex[:10]}",
            "action_type": "move_medicine_location",
            "title": f"调整存放位置：{med.name}",
            "summary": (
                f"📍 {med.location} → {target_loc}"
                if target_loc
                else f"当前位置：📍 {med.location} · 请选择目标存放位置"
            ),
            "payload": {
                "med_id": med.id,
                "medicine_name": med.name,
                "from_location": med.location,
                "target_location": target_loc,
            },
            "missing_fields": missing_fields,
            "warnings": [],
            "risk_level": "caution" if missing_fields else "normal",
        },
        "trace_summary": f"起草换位置：{med.name}",
    }


def _build_mark_opened_action(
    *,
    db: Session,
    family_id: int,
    raw_args: dict[str, Any],
) -> dict[str, Any]:
    med_name = str(raw_args.get("medicine_name") or "").strip()
    med = _find_family_medicine(db, family_id, name=med_name)
    if med is None:
        return {"ok": False, "error": f"家庭药箱中未找到名称类似「{med_name}」的药品"}

    today = date.today()
    warning_days = get_family_warning_days(db, family_id)
    candidates: list[tuple[int, date, Batch]] = []
    for batch in med.batches:
        eff_date, _, current_status = compute_expiry_info(
            batch.expire_date,
            batch.opened_at,
            batch.open_shelf_days,
            today=today,
            warning_days=warning_days,
        )
        if batch.qty > QTY_EPSILON and current_status != STATUS_EXPIRED:
            priority = 0 if batch.opened_at is None else 1
            candidates.append((priority, eff_date, batch))

    if not candidates:
        return {"ok": False, "error": f"「{med.name}」暂无可标记开封的未过期在库批次"}

    candidates.sort(key=lambda item: (item[0], item[1], item[2].id))
    chosen_batch = candidates[0][2]

    shelf_days: int | None = None
    if raw_args.get("open_shelf_days") is not None:
        try:
            v = int(raw_args["open_shelf_days"])
            if v > 0:
                shelf_days = v
        except (TypeError, ValueError):
            pass
    if shelf_days is None:
        cat_match = match_catalog_candidates(db, query_name=med.name, top_k=1)
        if cat_match and cat_match[0].get("default_open_shelf_days"):
            shelf_days = int(cat_match[0]["default_open_shelf_days"])
    if shelf_days is None:
        shelf_days = chosen_batch.open_shelf_days or 28

    opened_at_str, date_warn = _normalize_agent_date(raw_args.get("opened_at"))
    opened_date = date.fromisoformat(opened_at_str) if opened_at_str else today
    eff_preview, _, _ = compute_expiry_info(
        chosen_batch.expire_date,
        opened_date,
        shelf_days,
        today=today,
        warning_days=warning_days,
    )
    warnings: list[str] = [date_warn] if date_warn else []
    if chosen_batch.opened_at is not None:
        warnings.append(f"批次 #{chosen_batch.id} 曾于 {chosen_batch.opened_at.isoformat()} 标记过开封，确认将更新开封参数")

    return {
        "ok": True,
        "action": {
            "action_id": f"act_{uuid4().hex[:10]}",
            "action_type": "mark_batch_opened",
            "title": f"标记开封折算：{med.name}",
            "summary": (
                f"批次 #{chosen_batch.id} · 开封后 {shelf_days} 天有效"
                f" · 折算截止 {eff_preview.isoformat()}"
            ),
            "payload": {
                "med_id": med.id,
                "medicine_name": med.name,
                "batch_id": chosen_batch.id,
                "batch_expire_date": chosen_batch.expire_date.isoformat(),
                "opened_at": opened_date.isoformat(),
                "open_shelf_days": shelf_days,
                "preview_effective_expire_date": eff_preview.isoformat(),
                "note": str(raw_args.get("note") or "").strip(),
            },
            "missing_fields": [],
            "warnings": warnings,
            "risk_level": "caution" if warnings else "normal",
        },
        "trace_summary": f"起草标记开封：{med.name}（{shelf_days}天）",
    }


def _run_search_medicines(
    inv: dict[str, Any],
    raw_args: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
    keyword = str(raw_args.get("keyword") or "").strip()
    category = str(raw_args.get("category") or "").strip()
    location = str(raw_args.get("location") or "").strip()
    only_available = bool(raw_args.get("only_available", True))

    symptom_drugs: list[str] = []
    if keyword:
        for sym_keys, drug_keys, _ in SYMPTOM_RULES:
            if any(sk in keyword for sk in sym_keys):
                symptom_drugs.extend(drug_keys)

    matched: list[dict[str, Any]] = []
    for med in inv["med_views"]:
        if only_available and not med["is_usable"]:
            continue
        if category and category not in med["category"]:
            continue
        if location and location not in med["location"]:
            continue
        if keyword:
            haystack = f"{med['name']} {med['category']} {med['location']} {med['target_group']}"
            kw_hit = keyword in haystack or med["name"] in keyword
            sym_hit = any(dk in haystack for dk in symptom_drugs)
            if not (kw_hit or sym_hit):
                continue
        matched.append(med)

    limited = matched[:6]
    trace_label = keyword or category or location or "全部在库"
    return (
        {
            "count": len(limited),
            "medicines": limited,
        },
        [_to_ref_med(m) for m in limited],
        f"按「{trace_label}」找到 {len(limited)} 种药品",
    )


def _run_expiry_alerts(
    inv: dict[str, Any],
    raw_args: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
    inc_exp = bool(raw_args.get("include_expired", True))
    inc_warn = bool(raw_args.get("include_expiring", True))
    inc_low = bool(raw_args.get("include_low_stock", True))

    refs: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for med in inv["med_views"]:
        hit = (
            (inc_exp and med["expired_batch_count"] > 0)
            or (inc_warn and med["status"] in {"URGENT", "WARNING"})
            or (inc_low and med["available_qty"] <= float(med["min_stock"]) + QTY_EPSILON)
        )
        if hit and med["id"] not in seen_ids:
            seen_ids.add(med["id"])
            refs.append(_to_ref_med(med))

    summary_parts = [
        f"已过期 {len(inv['expired_med_names'])} 种",
        f"紧急临期 {len(inv['urgent_med_names'])} 种",
        f"需补货 {len(inv['low_stock_names'])} 种",
    ]
    return (
        {
            "expired_meds": inv["expired_med_names"],
            "urgent_meds": inv["urgent_med_names"],
            "low_stock_meds": inv["low_stock_names"],
            "health_score": inv["health_score"],
        },
        refs[:6],
        "、".join(summary_parts),
    )


def _build_vision_fallback_action(
    db: Session,
    family_id: int,
    rec_res: Any,
) -> dict[str, Any] | None:
    """Ensure uploaded box photos always produce an editable add-medicine draft if LLM omitted it."""
    fields = rec_res.fields
    med_name = str(fields.name.value or "").strip()
    if not med_name:
        return None
    raw_args = {
        "name": med_name,
        "qty": float(fields.qty.value or 1),
        "unit": str(fields.unit.value or "盒"),
        "expire_date": str(fields.expire_date.value or ""),
        "location": rec_res.matched_family_location or "",
        "category": str(fields.category.value or ""),
        "target_group": str(fields.target_group.value or ""),
        "barcode": str(fields.barcode.value or ""),
        "approval_number": str(fields.approval_number.value or ""),
        "open_shelf_days": fields.open_shelf_days.value,
    }
    res = _build_add_medicine_action(
        db=db,
        family_id=family_id,
        raw_args=raw_args,
        has_uploaded_photo=True,
    )
    return res["action"] if res.get("ok") else None


def _build_system_prompt(
    *,
    inv: dict[str, Any],
    profiles: list[HealthProfile],
    focus_patient: HealthProfile | None,
) -> str:
    locations = sorted({m["location"] for m in inv["med_views"] if m.get("location")})
    profile_lines = [
        f"- {p.name}（{p.relation}，{p.age_group}，过敏：{','.join(_parse_json_list(p.allergies)) or '无'}，慢病：{','.join(_parse_json_list(p.chronic_conditions)) or '无'}）"
        for p in profiles
    ]
    return (
        "你是「箱守」家庭智能药箱 AI 管家（Agent 模式）。今天日期是 "
        f"{inv['today']}。\n"
        f"当前家庭已有存放位置：{locations if locations else '（新药箱暂无已建位置）'}。\n"
        f"当前关注用药人：{focus_patient.name if focus_patient else '全家通用'}。\n"
        "家庭成员健康档案：\n"
        + ("\n".join(profile_lines) if profile_lines else "（暂未建立成员档案）")
        + "\n\n【工作规范】\n"
        "1. 查家里有没有某药、症状推荐用药、效期或补货状态时，必须调用只读工具获取真实库存后再作答，严禁凭空编造家里有某个药。\n"
        "2. 当用户表达要【录药/新买药/补批次】、【记录喝了或吃了药】、【把某药换个位置】、【标记某药刚开封】时，调用对应的 `propose_*` 工具起草确认卡。\n"
        "3. `propose_*` 工具只是生成可编辑确认卡片，并不会真的写库；因此在最终回复中要明确告诉用户“已生成确认卡片，核对/补齐后点击确认即可生效”，绝不能假称已经入库或已经扣减。\n"
        "4. 严禁猜测或编造包装有效期（若只说了某年某月未说几号，或根本没说，expire_date 传空）；新药若用户没明确说出存放位置，location 传空，让用户在确认卡中自选或填写。\n"
        "5. 用户一句中提到多种药时，请依次为每种药调用工具；回答简洁温和，面向家庭长辈与家长。"
    )


async def run_agent_turn(
    *,
    db: Session,
    family_id: int,
    message: str,
    image_base64: str | None = None,
    images_base64: list[str] | None = None,
    patient_profile_id: int | None = None,
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Execute one live DeepSeek tool-calling turn with optional single/multi box photo OCR recognition."""
    inv = _summarize_cabinet_inventory(db, family_id)
    profiles = list(
        db.scalars(
            select(HealthProfile)
            .where(HealthProfile.family_id == family_id)
            .order_by(HealthProfile.id.asc())
        ).all()
    )
    focus_patient = _resolve_patient_profile(db, family_id, patient_profile_id)

    resolved_images: list[str] = []
    seen_imgs: set[str] = set()
    for raw_img in [*(images_base64 or []), *( [image_base64] if image_base64 else [] )]:
        cleaned = (raw_img or "").strip()
        if cleaned and cleaned not in seen_imgs:
            seen_imgs.add(cleaned)
            resolved_images.append(cleaned)
    resolved_images = resolved_images[:6]

    tool_traces: list[dict[str, Any]] = []
    ref_meds_by_id: dict[int, dict[str, Any]] = {}
    pending_actions: list[dict[str, Any]] = []
    nav_links: list[dict[str, Any]] = []
    safety_alerts: list[str] = []

    vision_result = None
    vision_context = ""
    photo_count = len(resolved_images)
    if photo_count == 1:
        vision_result = await recognize_medicine_box(
            db=db,
            family_id=family_id,
            image_base64=resolved_images[0],
        )
    elif 2 <= photo_count <= 3:
        vision_result = await recognize_medicine_box(
            db=db,
            family_id=family_id,
            images_base64=resolved_images,
        )
    elif photo_count >= 4:
        if not settings.QWEN_API_KEY.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="多图视觉识别需要配置 QWEN_API_KEY，请在 backend/.env 中配置后重试",
            )
        ocr_texts = await asyncio.gather(
            *[_call_qwen_ocr(_normalize_image_data_url(u)) for u in resolved_images]
        )
        merged_ocr = "\n\n".join(
            f"【照片{idx + 1}】\n{(txt or '').strip()}"
            for idx, txt in enumerate(ocr_texts)
        )
        tool_traces.append(
            {
                "tool_name": "recognize_medicine_box",
                "label": "多图视觉识别",
                "summary": f"已解析 {photo_count} 张药盒实拍图",
                "kind": "vision",
            }
        )
        vision_context = (
            f"\n\n【用户上传了 {photo_count} 张药盒实拍图，逐图 OCR 原文如下】\n"
            f"{merged_ocr}\n"
            "注意：如果多张照片属于同一药盒的不同面，请融合各面信息只调用 1 次 propose_add_medicine_or_batch 生成完整确认卡；"
            f"如果照片包含多种不同药品，请分别为每种药调用一次 propose_add_medicine_or_batch，并填入对应照片序号 photo_index（1~{photo_count}）。"
        )

    if vision_result is not None:
        f = vision_result.fields
        tool_traces.append(
            {
                "tool_name": "recognize_medicine_box",
                "label": "多图视觉识别" if photo_count > 1 else "药盒视觉识别",
                "summary": (
                    f"共 {photo_count} 张图，初筛命中「{f.name.value or '未知药盒'}」"
                    if photo_count > 1
                    else f"识别到「{f.name.value or '未知药盒'}」"
                ),
                "kind": "vision",
            }
        )
        vision_payload: dict[str, Any] = {
            "photo_count": photo_count,
            "recognized_name": f.name.value,
            "barcode": f.barcode.value,
            "approval_number": f.approval_number.value,
            "category": f.category.value,
            "target_group": f.target_group.value,
            "unit": f.unit.value,
            "expire_date": f.expire_date.value,
            "open_shelf_days": f.open_shelf_days.value,
            "matched_family_medicine_id": vision_result.matched_family_medicine_id,
            "matched_family_location": vision_result.matched_family_location,
            "warnings": vision_result.warnings,
        }
        if photo_count > 1 and vision_result.raw_ocr_text:
            vision_payload["multi_photo_ocr_text"] = vision_result.raw_ocr_text
        multi_hint = (
            f"若这 {photo_count} 张图是同一药盒不同面，请融合全部信息生成 1 张确认卡；"
            f"若包含多种不同药品，请分别为每种药调用 propose_add_medicine_or_batch 并标注 photo_index (1~{photo_count})。"
            if photo_count > 1
            else "请优先结合用户附言生成入库确认卡。"
        )
        vision_context = (
            f"\n\n【用户上传了 {photo_count} 张药盒实拍图，系统视觉识别结果如下。{multi_hint}】\n"
            + json.dumps(vision_payload, ensure_ascii=False)
        )

    user_content = (message.strip() or f"请识别这 {max(1, photo_count)} 张药盒照片并帮我准备入库确认卡。") + vision_context
    need_doctor = any(flag in (message or "") for flag in DOCTOR_RED_FLAGS)

    llm_messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": _build_system_prompt(
                inv=inv,
                profiles=profiles,
                focus_patient=focus_patient,
            ),
        }
    ]
    for item in (history or [])[-8:]:
        role = item.get("role")
        content = (item.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            llm_messages.append({"role": role, "content": content[:800]})
    llm_messages.append({"role": "user", "content": user_content})

    final_answer = ""
    for _ in range(4):
        assistant_msg = await _call_agent_llm(llm_messages, AGENT_TOOLS)
        msg_content = (getattr(assistant_msg, "content", None) or "").strip()
        tool_calls = list(getattr(assistant_msg, "tool_calls", None) or [])

        serialized_assistant: dict[str, Any] = {
            "role": "assistant",
            "content": msg_content,
        }
        if tool_calls:
            serialized_assistant["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments or "{}",
                    },
                }
                for tc in tool_calls
            ]
        llm_messages.append(serialized_assistant)

        if not tool_calls:
            final_answer = msg_content
            break

        for tc in tool_calls:
            fn_name = tc.function.name
            try:
                raw_args = json.loads(tc.function.arguments or "{}")
                if not isinstance(raw_args, dict):
                    raw_args = {}
            except Exception:
                raw_args = {}

            tool_output: dict[str, Any]
            if fn_name == "search_medicines":
                tool_output, refs, trace_sum = _run_search_medicines(inv, raw_args)
                for r in refs:
                    ref_meds_by_id[r["id"]] = r
                tool_traces.append(
                    {
                        "tool_name": fn_name,
                        "label": "检索家庭药箱",
                        "summary": trace_sum,
                        "kind": "read",
                    }
                )
            elif fn_name == "get_expiry_and_restock_alerts":
                tool_output, refs, trace_sum = _run_expiry_alerts(inv, raw_args)
                for r in refs:
                    ref_meds_by_id[r["id"]] = r
                tool_traces.append(
                    {
                        "tool_name": fn_name,
                        "label": "巡检效期与缺货",
                        "summary": trace_sum,
                        "kind": "read",
                    }
                )
            elif fn_name == "navigate_to_page":
                target_key = str(raw_args.get("target") or "").strip()
                meta = NAV_TARGET_MAP.get(target_key)
                if meta is None:
                    tool_output = {"ok": False, "error": f"不支持的页面标识：{target_key}"}
                else:
                    link = {
                        "title": meta["title"],
                        "subtitle": str(raw_args.get("reason") or meta["subtitle"]).strip(),
                        "url": meta["url"],
                        "nav_type": meta["nav_type"],
                    }
                    nav_links.append(link)
                    tool_output = {"ok": True, "nav_link": link}
                    tool_traces.append(
                        {
                            "tool_name": fn_name,
                            "label": "生成页面直达卡",
                            "summary": meta["title"],
                            "kind": "read",
                        }
                    )
            elif fn_name == "propose_add_medicine_or_batch":
                res = _build_add_medicine_action(
                    db=db,
                    family_id=family_id,
                    raw_args=raw_args,
                    has_uploaded_photo=photo_count > 0,
                    photo_count=photo_count,
                )
                if res.get("ok"):
                    pending_actions.append(res["action"])
                    tool_traces.append(
                        {
                            "tool_name": fn_name,
                            "label": "起草入库确认卡",
                            "summary": res["trace_summary"],
                            "kind": "action",
                        }
                    )
                    tool_output = {"ok": True, "draft": res["action"]}
                else:
                    tool_output = res
            elif fn_name == "propose_take_medicine_fefo":
                res = _build_take_medicine_action(
                    db=db,
                    family_id=family_id,
                    profiles=profiles,
                    fallback_patient_id=patient_profile_id,
                    raw_args=raw_args,
                )
                if res.get("ok"):
                    pending_actions.append(res["action"])
                    safety_alerts.extend(res["action"]["warnings"])
                    tool_traces.append(
                        {
                            "tool_name": fn_name,
                            "label": "起草用药登记卡",
                            "summary": res["trace_summary"],
                            "kind": "action",
                        }
                    )
                    tool_output = {"ok": True, "draft": res["action"]}
                else:
                    tool_output = res
            elif fn_name == "propose_move_medicine_location":
                res = _build_move_location_action(
                    db=db,
                    family_id=family_id,
                    raw_args=raw_args,
                )
                if res.get("ok"):
                    pending_actions.append(res["action"])
                    tool_traces.append(
                        {
                            "tool_name": fn_name,
                            "label": "起草换位置确认卡",
                            "summary": res["trace_summary"],
                            "kind": "action",
                        }
                    )
                    tool_output = {"ok": True, "draft": res["action"]}
                else:
                    tool_output = res
            elif fn_name == "propose_mark_batch_opened":
                res = _build_mark_opened_action(
                    db=db,
                    family_id=family_id,
                    raw_args=raw_args,
                )
                if res.get("ok"):
                    pending_actions.append(res["action"])
                    tool_traces.append(
                        {
                            "tool_name": fn_name,
                            "label": "起草标记开封卡",
                            "summary": res["trace_summary"],
                            "kind": "action",
                        }
                    )
                    tool_output = {"ok": True, "draft": res["action"]}
                else:
                    tool_output = res
            else:
                tool_output = {"ok": False, "error": f"未知工具：{fn_name}"}

            llm_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(tool_output, ensure_ascii=False),
                }
            )

    if vision_result is not None and not any(
        act["action_type"] == "add_medicine_or_batch" for act in pending_actions
    ):
        fallback_act = _build_vision_fallback_action(db, family_id, vision_result)
        if fallback_act is not None:
            pending_actions.append(fallback_act)
            tool_traces.append(
                {
                    "tool_name": "propose_add_medicine_or_batch",
                    "label": "起草入库确认卡",
                    "summary": fallback_act["title"],
                    "kind": "action",
                }
            )

    if not final_answer:
        if pending_actions:
            final_answer = "已为您准备好操作确认卡片，核对或补齐标注项目后点击确认即可生效。"
        elif nav_links:
            final_answer = "已为您准备功能入口卡片，点击即可直达对应页面。"
        elif ref_meds_by_id:
            final_answer = "已为您检索到以下家庭药箱在库药品，可点击卡片查看详情。"
        else:
            final_answer = "已完成查询，如需继续录入、取用或调整位置，请直接告诉我。"

    if focus_patient is not None:
        allergies = _parse_json_list(focus_patient.allergies)
        for ref in ref_meds_by_id.values():
            conflict = _check_allergy_for_medicine(allergies, ref["name"], ref["category"])
            if conflict:
                safety_alerts.append(f"{focus_patient.name} 禁用「{ref['name']}」：{conflict}")

    return {
        "answer": final_answer,
        "tool_traces": tool_traces,
        "referenced_medicines": list(ref_meds_by_id.values())[:6],
        "pending_actions": pending_actions,
        "nav_links": nav_links,
        "safety_alerts": list(dict.fromkeys(safety_alerts)),
        "need_doctor": need_doctor,
        "mode": "deepseek-agent",
        "disclaimer": MEDICAL_DISCLAIMER,
    }


def _parse_iso_date_strict(raw_val: Any, field_label: str) -> date:
    if not isinstance(raw_val, str) or not raw_val.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"请填写{field_label}",
        )
    normalized, _, _ = validate_and_normalize_expire_date(raw_val)
    if normalized is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_label}格式不正确（请使用 YYYY-MM-DD）",
        )
    return date.fromisoformat(normalized)


def execute_agent_action(
    *,
    db: Session,
    current_user: User,
    action_type: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Validate and execute a user-confirmed AI agent action inside family boundaries."""
    family_id = current_user.family_id
    warning_days = get_family_warning_days(db, family_id)

    if action_type == "add_medicine_or_batch":
        mode = str(payload.get("mode") or "create_medicine")
        expire_date = _parse_iso_date_strict(payload.get("expire_date"), "包装有效期")
        try:
            qty = round(float(payload.get("qty") or 0), 4)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="入库数量格式无效") from exc
        if qty <= 0:
            raise HTTPException(status_code=400, detail="入库数量必须大于 0")
        unit = str(payload.get("unit") or "").strip() or "盒"

        is_opened = bool(payload.get("is_opened", False))
        opened_at: date | None = None
        open_shelf_days: int | None = None
        if is_opened:
            opened_at = (
                _parse_iso_date_strict(payload.get("opened_at"), "开封日期")
                if payload.get("opened_at")
                else date.today()
            )
            try:
                open_shelf_days = int(payload.get("open_shelf_days") or 0)
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=400, detail="开封有效天数无效") from exc
            if open_shelf_days <= 0:
                raise HTTPException(status_code=400, detail="开封后有效天数必须大于 0")

        raw_image_b64 = (
            payload["image_base64"].strip()
            if payload.get("save_uploaded_photo")
            and isinstance(payload.get("image_base64"), str)
            and payload["image_base64"].strip()
            else None
        )

        note = str(payload.get("note") or "").strip()

        if mode == "append_batch" and payload.get("matched_medicine_id"):
            med = db.scalar(
                select(Medicine).where(
                    Medicine.id == int(payload["matched_medicine_id"]),
                    Medicine.family_id == family_id,
                )
            )
            if med is None:
                raise HTTPException(status_code=404, detail="关联药品不存在或无权访问")
            if raw_image_b64 and not med.image_url:
                med.image_url = save_medicine_image_base64(raw_image_b64, family_id)
            _, _, initial_status = compute_expiry_info(
                expire_date=expire_date,
                opened_at=opened_at,
                open_shelf_days=open_shelf_days,
                warning_days=warning_days,
            )
            batch = Batch(
                med_id=med.id,
                qty=qty,
                unit=unit,
                expire_date=expire_date,
                opened_at=opened_at,
                open_shelf_days=open_shelf_days,
                status=initial_status,
            )
            db.add(batch)
            db.flush()
            db.add(
                UsageLog(
                    family_id=family_id,
                    batch_id=batch.id,
                    user_id=current_user.id,
                    action_type="IN",
                    delta=qty,
                    note=note or f"AI 管家追加批次入库：{med.name}",
                )
            )
            db.commit()
            return {
                "ok": True,
                "action_type": action_type,
                "message": f"已为「{med.name}」追加 {qty:g} {unit} 新批次",
                "medicine_id": med.id,
                "medicine_name": med.name,
                "batch_id": batch.id,
                "detail_summary": f"位置：📍 {med.location} · 效期至 {expire_date.isoformat()}",
            }

        med_name = str(payload.get("name") or "").strip()
        location = str(payload.get("location") or "").strip()
        if not med_name:
            raise HTTPException(status_code=400, detail="请填写药品名称")
        if not location:
            raise HTTPException(status_code=400, detail="请填写或选择药箱存放位置")
        if len(location) > 50:
            raise HTTPException(status_code=400, detail="存放位置请控制在 50 字以内")

        category = str(payload.get("category") or "").strip() or "其他常备"
        target_group = str(payload.get("target_group") or "").strip()
        if target_group not in TARGET_GROUPS:
            target_group = "成人通用"
        try:
            min_stock = max(0, int(payload.get("min_stock") or 1))
        except (TypeError, ValueError):
            min_stock = 1

        barcode = str(payload.get("barcode") or "").strip() or None
        approval_number = str(payload.get("approval_number") or "").strip() or None
        image_url_to_save = (
            save_medicine_image_base64(raw_image_b64, family_id)
            if raw_image_b64
            else None
        )

        med = Medicine(
            family_id=family_id,
            name=med_name,
            barcode=barcode,
            approval_number=approval_number,
            category=category,
            location=location,
            target_group=target_group,
            min_stock=min_stock,
            image_url=image_url_to_save,
        )
        db.add(med)
        db.flush()

        _, _, initial_status = compute_expiry_info(
            expire_date=expire_date,
            opened_at=opened_at,
            open_shelf_days=open_shelf_days,
            warning_days=warning_days,
        )
        batch = Batch(
            med_id=med.id,
            qty=qty,
            unit=unit,
            expire_date=expire_date,
            opened_at=opened_at,
            open_shelf_days=open_shelf_days,
            status=initial_status,
        )
        db.add(batch)
        db.flush()
        db.add(
            UsageLog(
                family_id=family_id,
                batch_id=batch.id,
                user_id=current_user.id,
                action_type="IN",
                delta=qty,
                note=note or f"AI 管家建档入库：{med.name}",
            )
        )
        db.commit()
        return {
            "ok": True,
            "action_type": action_type,
            "message": f"已将「{med.name}」（{qty:g} {unit}）录入药箱",
            "medicine_id": med.id,
            "medicine_name": med.name,
            "batch_id": batch.id,
            "detail_summary": f"📍 {med.location} · 效期至 {expire_date.isoformat()}",
        }

    if action_type == "take_medicine_fefo":
        med_id = int(payload.get("med_id") or 0)
        med = db.scalar(
            select(Medicine).where(Medicine.id == med_id, Medicine.family_id == family_id)
        )
        if med is None:
            raise HTTPException(status_code=404, detail="药品不存在或无权操作")
        try:
            amount = float(payload.get("amount") or 0)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="取用数量格式无效") from exc

        patient_profile = None
        if payload.get("patient_profile_id"):
            patient_profile = _resolve_patient_profile(
                db, family_id, int(payload["patient_profile_id"])
            )

        res = execute_fefo_take(
            db=db,
            medicine=med,
            user=current_user,
            amount=amount,
            note=str(payload.get("note") or "").strip() or None,
            patient_profile=patient_profile,
        )
        who = f"{res['patient_name']} · " if res.get("patient_name") else ""
        return {
            "ok": True,
            "action_type": action_type,
            "message": f"{who}已按 FEFO 扣减「{med.name}」{res['total_deducted']:g}，剩余可用 {res['remaining_available_qty']:g}",
            "medicine_id": med.id,
            "medicine_name": med.name,
            "detail_summary": f"优先批号已完成扣减",
        }

    if action_type == "move_medicine_location":
        med_id = int(payload.get("med_id") or 0)
        med = db.scalar(
            select(Medicine).where(Medicine.id == med_id, Medicine.family_id == family_id)
        )
        if med is None:
            raise HTTPException(status_code=404, detail="药品不存在或无权操作")
        target_loc = str(payload.get("target_location") or "").strip()
        if not target_loc:
            raise HTTPException(status_code=400, detail="请填写或选择目标存放位置")
        if len(target_loc) > 50:
            raise HTTPException(status_code=400, detail="存放位置请控制在 50 字以内")
        old_loc = med.location
        med.location = target_loc
        db.commit()
        return {
            "ok": True,
            "action_type": action_type,
            "message": f"已将「{med.name}」从「{old_loc}」移至「{target_loc}」",
            "medicine_id": med.id,
            "medicine_name": med.name,
            "detail_summary": f"📍 当前存放：{target_loc}",
        }

    if action_type == "mark_batch_opened":
        batch_id = int(payload.get("batch_id") or 0)
        batch = db.scalar(
            select(Batch)
            .options(joinedload(Batch.medicine))
            .where(Batch.id == batch_id)
        )
        if batch is None or batch.medicine is None or batch.medicine.family_id != family_id:
            raise HTTPException(status_code=404, detail="批次不存在或无权操作")

        _, _, current_status, status_changed = sync_batch_status(
            batch, warning_days=warning_days
        )
        if batch.qty <= QTY_EPSILON:
            if status_changed:
                db.commit()
            raise HTTPException(status_code=400, detail="该批次库存已为 0，无法标记开封")
        if current_status == STATUS_EXPIRED:
            if status_changed:
                db.commit()
            raise HTTPException(status_code=400, detail="该批次已过期，禁止开封取用")

        opened_at = (
            _parse_iso_date_strict(payload.get("opened_at"), "首次开封日期")
            if payload.get("opened_at")
            else date.today()
        )
        try:
            open_shelf_days = int(payload.get("open_shelf_days") or 0)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="开封后有效天数无效") from exc
        if open_shelf_days <= 0:
            raise HTTPException(status_code=400, detail="开封后有效天数必须大于 0")

        batch.opened_at = opened_at
        batch.open_shelf_days = open_shelf_days
        eff_date, _, _, _ = sync_batch_status(batch, warning_days=warning_days)

        db.add(
            UsageLog(
                family_id=family_id,
                batch_id=batch.id,
                user_id=current_user.id,
                action_type="OPEN",
                delta=0.0,
                note=str(payload.get("note") or "").strip()
                or f"AI 管家标记开封，开封后有效 {open_shelf_days} 天",
            )
        )
        db.commit()
        return {
            "ok": True,
            "action_type": action_type,
            "message": f"已标记「{batch.medicine.name}」开封，折算有效截止日 {eff_date.isoformat()}",
            "medicine_id": batch.medicine.id,
            "medicine_name": batch.medicine.name,
            "batch_id": batch.id,
            "detail_summary": f"批次 #{batch.id} · 开封后 {open_shelf_days} 天有效",
        }

    raise HTTPException(status_code=400, detail=f"不支持的操作类型：{action_type}")
